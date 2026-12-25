"""Searching one place's stored guide by text, with PostgreSQL's text search
(https://www.postgresql.org/docs/current/textsearch-controls.html). The question is matched in the
database only: it is never logged or sent anywhere.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal
from urllib.parse import urlencode

import httpx
import structlog
from sqlalchemy import ColumnClause, Text, cast, func, literal_column, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.common import SourceLabel
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets.passages import Passage, Passages
from app.guides.models import Guide, GuidePassageRow
from app.guides.store import DATABASE_ERRORS, ensure_guide
from app.sources.errors import SourceFailed
from app.sources.place_intro import LICENCE, SAFE
from app.sources.wikivoyage_see import WIKIVOYAGE

log = structlog.get_logger()

INDEX_URL = "https://en.wikivoyage.org/w/index.php"
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
# Far longer than a question, and short enough for PostgreSQL to read as one.
MAX_QUESTION = 1000
# `SAFE` as PostgreSQL writes a word's edge.
_SAFE_WORDS = SAFE.pattern.replace("\\b", "\\y")
_ENGLISH: ColumnClause[str] = literal_column("'english'::regconfig")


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
    # PostgreSQL text holds no NUL, and a lone surrogate is not UTF-8.
    asked = question[:MAX_QUESTION].replace("\x00", " ").encode("utf-8", "replace").decode()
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
        select(GuidePassageRow, Guide)
        .join(Guide, Guide.place_id == GuidePassageRow.place_id)
        .where(GuidePassageRow.place_id == place_id, GuidePassageRow.search.op("@@")(any_word))
        .order_by(
            GuidePassageRow.search.op("@@")(as_written).desc(),
            func.ts_rank_cd(GuidePassageRow.search, any_word).desc(),
            GuidePassageRow.position,
        )
        .limit(limit)
    )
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
        missing=f"a travel guide to {place.name}" if state == "not_known" else None,
        sources=[label],
    )


async def search_guides(
    place: TripPlace,
    question: str,
    limit: int = 3,
    *,
    client: httpx.AsyncClient,
    sessions: async_sessionmaker[AsyncSession],
) -> Passages:
    """The card that quotes the place's guide for a question: filled, empty when nothing is found,
    Not known when the place has no guide, or Unavailable.

    A passage whose own words say "safe" (or one of the words like it) is not quoted: Layover
    never says that of a place. Its heading may (owner, 25 Dec 2026)."""
    started = datetime.now(UTC)
    unavailable = SourceLabel(status="unavailable", source=WIKIVOYAGE)
    try:
        if not await ensure_guide(place, client=client, sessions=sessions):
            return _card(place, "not_known", unavailable)
        quoted = await search_text(
            place.id, question, limit, sessions=sessions, without=place.name, quotable=True
        )
        async with sessions() as session:
            guide = await session.get_one(Guide, place.id)
    except SourceFailed:
        return _card(place, "error", unavailable)
    except DATABASE_ERRORS as error:
        log.error("guide_not_read", source=WIKIVOYAGE, error=type(error).__name__)
        return _card(place, "error", unavailable)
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
        )
        for p in quoted
    ]
    return _card(place, "filled" if passages else "empty", label, passages)
