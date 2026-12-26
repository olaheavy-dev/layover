"""Searching one place's stored guide by text, with PostgreSQL's text search
(https://www.postgresql.org/docs/current/textsearch-controls.html), and with `GUIDE_VECTORS` on by
meaning too (app/guides/vectors.py, pgvector's cosine distance,
https://github.com/pgvector/pgvector#distances). The question is matched here and in the database
only: it is never logged or sent anywhere.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal
from urllib.parse import urlencode

import httpx
import structlog
from sqlalchemy import ColumnClause, Select, Text, cast, func, literal_column, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.common import SourceLabel
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets.passages import Passage, Passages
from app.guides.models import EMBEDDING, Guide, GuidePassageRow
from app.guides.store import DATABASE_ERRORS, FETCH_LIMIT_S, ensure_guide
from app.guides.vectors import GuideVectors, join_ranks
from app.sources.errors import SourceFailed
from app.sources.place_intro import LICENCE, SAFE
from app.sources.wikivoyage_see import WIKIVOYAGE

log = structlog.get_logger()

INDEX_URL = "https://en.wikivoyage.org/w/index.php"
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
# Far longer than a question, and short enough for PostgreSQL to read as one.
MAX_QUESTION = 1000
# The most passages added from the sections a question names.
SECTION_LIMIT = 6
# `SAFE` as PostgreSQL writes a word's edge.
_SAFE_WORDS = SAFE.pattern.replace("\\b", "\\y")
# Words of crime or danger. A quoted passage with one, or from "Stay safe", gets GOV.UK's travel
# advice linked under it (owner, 25 Dec 2026). Wide on purpose: a passage caught by mistake only
# adds a link.
_CRIME_WORDS = re.compile(
    r"\b(?:crimes?|criminals?|thefts?|thief|thieves|steal(?:s|ing)?|stolen"
    r"|robb(?:ed|er|ers|ery|eries|ing)|mugg(?:ed|er|ers|ing|ings)|pick-?pocket(?:s|ed|ing)?"
    r"|scam(?:s|med|mer|mers|ming)?|con (?:artists?|men|man|tricks?)|fraud\w*|rip(?:ped)?[- ]offs?"
    r"|burgl\w*|violen(?:t|ce)|assault\w*|harass\w*|police|danger\w*|unsafe|safety"
    r"|beware|watch (?:out|your)|belongings|spik(?:ed|ing)|riots?|terroris\w*"
    r"|gangs?|dishonest|overcharg\w*|trick(?:s|ed|ing|sters?)?|rip(?:s|ped)? (?:you|them) off"
    r"|wom[ae]n travell?ers?)\b",
    re.IGNORECASE,
)
_SAFETY_SECTION = "stay safe"
_ENGLISH: ColumnClause[str] = literal_column("'english'::regconfig")


def is_safety_warning(section: str, heading: str, text: str) -> bool:
    """Whether a passage warns about crime or safety."""
    if _SAFETY_SECTION in (section.casefold(), heading.casefold()):
        return True
    return _CRIME_WORDS.search(f"{heading} {text}") is not None


def revision_url(title: str, revision: int) -> str:
    """The page as it was at that revision."""
    return f"{INDEX_URL}?{urlencode({'title': title.replace(' ', '_'), 'oldid': revision})}"


@dataclass(frozen=True)
class GuidePassage:
    id: int
    place_id: str
    section: str
    heading: str
    text: str
    url: str
    revision: int
    revised_on: date


async def search_text(
    place_id: str,
    question: str,
    limit: int = 8,
    *,
    sessions: async_sessionmaker[AsyncSession],
    without: str = "",
    quotable: bool = False,
) -> list[GuidePassage]:
    """The place's passages that hold any of the question's words, those that match it as a whole
    first, then the best ranked.

    `without` is a name left out of the question when other words remain: a place's own name is in
    much of its guide. `quotable` leaves out passages whose words say "safe"."""
    asked = _clean(question)
    rest = asked
    if without:
        name = rf"(?<!\w){re.escape(without)}(?:['\u2019]s)?(?!\w)"
        rest = re.sub(name, " ", asked, flags=re.IGNORECASE)
    every_word = func.coalesce(
        func.nullif(cast(func.plainto_tsquery(_ENGLISH, rest), Text), ""),
        cast(func.plainto_tsquery(_ENGLISH, asked), Text),
    )
    any_word = cast(func.replace(every_word, "&", "|"), TSQUERY)
    as_written = func.websearch_to_tsquery(_ENGLISH, rest)
    query = (
        _passages_of(place_id)
        .where(GuidePassageRow.search.op("@@")(any_word))
        .order_by(
            GuidePassageRow.search.op("@@")(as_written).desc(),
            func.ts_rank_cd(GuidePassageRow.search, any_word).desc(),
            GuidePassageRow.position,
        )
        .limit(limit)
    )
    return await _read(query, quotable, sessions)


async def section_passages(
    place_id: str,
    sections: Sequence[str],
    limit: int,
    *,
    sessions: async_sessionmaker[AsyncSession],
    quotable: bool = False,
) -> list[GuidePassage]:
    """The first passages of the guide's sections of those names, in the page's order."""
    query = (
        _passages_of(place_id)
        .where(func.lower(GuidePassageRow.section).in_([name.lower() for name in sections]))
        .order_by(GuidePassageRow.position)
        .limit(limit)
    )
    return await _read(query, quotable, sessions)


async def search_meaning(
    place_id: str,
    vector: list[float],
    limit: int = 8,
    *,
    sessions: async_sessionmaker[AsyncSession],
    at_least: float,
    quotable: bool = False,
) -> list[GuidePassage]:
    """The place's passages whose vector is nearest the question's, nearest first, and none with a
    cosine similarity under `at_least`. Every passage of the one place is compared, so no vector
    index is needed. A passage with no vector yet is not among them."""
    distance = EMBEDDING.cosine_distance(vector)
    query = (
        _passages_of(place_id)
        .where(distance <= 1 - at_least)
        .order_by(distance, GuidePassageRow.position)
        .limit(limit)
    )
    return await _read(query, quotable, sessions)


async def _has_vectors(place_id: str, sessions: async_sessionmaker[AsyncSession]) -> bool:
    made = select(GuidePassageRow.id).where(
        GuidePassageRow.place_id == place_id, EMBEDDING.is_not(None)
    )
    async with sessions() as session:
        return bool(await session.scalar(select(made.exists())))


async def _search(
    place: TripPlace,
    question: str,
    limit: int,
    *,
    sessions: async_sessionmaker[AsyncSession],
    vectors: GuideVectors | None,
) -> list[GuidePassage]:
    """What may be quoted for the question: by text, and with `vectors` by meaning too."""
    if vectors is None:
        return await search_text(
            place.id, question, limit, sessions=sessions, without=place.name, quotable=True
        )
    by_text = await search_text(
        place.id, question, sessions=sessions, without=place.name, quotable=True
    )
    by_meaning: list[GuidePassage] = []
    asked = _clean(question)
    # Each read has its own session, closed (and so rolled back) if it fails.
    try:
        # Meaning finds something for any text, so a question with no word in it is not asked. With
        # no vector to compare it with, the question does not wait for the model.
        if re.search(r"\w", asked) and await _has_vectors(place.id, sessions):
            vector = await vectors.question(asked)
            if vector is not None:
                by_meaning = await search_meaning(
                    place.id,
                    vector,
                    sessions=sessions,
                    at_least=vectors.min_similarity,
                    quotable=True,
                )
        vectors.fill_later(place.id, sessions)
    except SQLAlchemyError as error:
        # Text has answered. The error's type only: its message could quote the question's vector.
        log.error("guide_meaning_not_searched", error=type(error).__name__)
    found = {p.id: p for p in [*by_text, *by_meaning]}
    ranked = join_ranks([[p.id for p in by_text], [p.id for p in by_meaning]])
    return [found[i] for i in ranked[:limit]]


def _clean(question: str) -> str:
    # PostgreSQL text holds no NUL, and a lone surrogate is not UTF-8.
    return question[:MAX_QUESTION].replace("\x00", " ").encode("utf-8", "replace").decode()


def _passages_of(place_id: str) -> Select[GuidePassageRow, Guide]:
    return (
        select(GuidePassageRow, Guide)
        .join(Guide, Guide.place_id == GuidePassageRow.place_id)
        .where(GuidePassageRow.place_id == place_id)
    )


async def _read(
    query: Select[GuidePassageRow, Guide],
    quotable: bool,
    sessions: async_sessionmaker[AsyncSession],
) -> list[GuidePassage]:
    if quotable:
        query = query.where(GuidePassageRow.text.op("!~*")(_SAFE_WORDS))
    # One statement, so a passage and its guide's revision are read together.
    async with sessions() as session:
        rows = (await session.execute(query)).all()
    return [
        GuidePassage(
            id=row.id,
            place_id=row.place_id,
            section=row.section,
            heading=row.heading,
            text=row.text,
            url=revision_url(guide.title, guide.revision),
            revision=guide.revision,
            revised_on=guide.revised_on,
        )
        for row, guide in rows
    ]


def _card(
    place: TripPlace,
    state: Literal["filled", "empty", "error", "not_known"],
    label: SourceLabel,
    passages: list[Passage] | None = None,
) -> Passages:
    return Passages(
        kind="passages",
        state=state,
        place=place.name,
        about=PlaceRef(id=place.id, country=place.country),
        passages=passages or [],
        title=f"Travel guide: {place.name}",
        missing=f"a travel guide to {place.name}" if state == "not_known" else None,
        sources=[label],
    )


def unavailable_card(place: TripPlace) -> Passages:
    """The guide could not be read."""
    return _card(place, "error", SourceLabel(status="unavailable", source=WIKIVOYAGE))


async def search_guides(
    place: TripPlace,
    question: str,
    limit: int = 3,
    *,
    client: httpx.AsyncClient,
    sessions: async_sessionmaker[AsyncSession],
    vectors: GuideVectors | None = None,
    sections: Sequence[str] = (),
    keep: Callable[[GuidePassage], bool] = lambda passage: True,
    fetch_limit_s: float = FETCH_LIMIT_S,
) -> Passages:
    """The card that quotes the place's guide for a question: filled, empty when nothing is found,
    Not known when the place has no guide, or Unavailable.

    With `vectors` (`GUIDE_VECTORS` on) the passages are found by meaning too, and the two
    rankings joined. With `sections` (the chat's candidates for its picker) up to
    `SECTION_LIMIT` more passages follow them, from the start of the guide's sections of those
    names.

    A passage `keep` refuses is left out.

    A passage whose own words say "safe" (or one of the words like it) is not quoted: Layover
    never says that of a place. Its heading may (owner, 25 Dec 2026)."""
    started = datetime.now(UTC)
    unavailable = SourceLabel(status="unavailable", source=WIKIVOYAGE)
    try:
        if not await ensure_guide(
            place, client=client, sessions=sessions, fetch_limit_s=fetch_limit_s
        ):
            return _card(place, "not_known", unavailable)
        found_by_search = await _search(place, question, limit, sessions=sessions, vectors=vectors)
        quoted = [p for p in found_by_search if keep(p)]
        if sections:
            found = {p.id for p in found_by_search}
            # Enough rows that SECTION_LIMIT of them are new.
            more = await section_passages(
                place.id, sections, len(found) + SECTION_LIMIT, sessions=sessions, quotable=True
            )
            quoted += [p for p in more if p.id not in found and keep(p)][:SECTION_LIMIT]
        async with sessions() as session:
            guide = await session.get_one(Guide, place.id)
    except SourceFailed:
        return unavailable_card(place)
    except DATABASE_ERRORS as error:
        log.error("guide_not_read", source=WIKIVOYAGE, error=type(error).__name__)
        return unavailable_card(place)
    label = SourceLabel(
        status="live" if guide.fetched_at >= started else "cached",
        source=f"{WIKIVOYAGE}, {LICENCE}",
        source_url=quoted[0].url if quoted else revision_url(guide.title, guide.revision),
        captured_at=guide.fetched_at,
    )
    passages = [
        Passage(
            id=f"guide-{p.id}",
            licence=LICENCE,
            licence_url=LICENCE_URL,
            heading=p.heading,
            text=p.text,
            url=p.url,
            source_name=WIKIVOYAGE,
            updated_on=p.revised_on,
            crime_warning=is_safety_warning(p.section, p.heading, p.text),
        )
        for p in quoted
    ]
    return _card(place, "filled" if passages else "empty", label, passages)
