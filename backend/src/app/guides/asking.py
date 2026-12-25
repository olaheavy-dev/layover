"""The guide search the chat asks for (issue #438): the place's guide, searched with the
traveller's own words, within a time limit.

It gives more passages than the chat shows: a second model call picks the ones that answer
(app/agents/guides.py). Text search needs a shared word, so "for food" misses most of a guide's
Eat section: after its results come the first passages of the sections the question's words name,
by Wikivoyage's standard section headings
(https://en.wikivoyage.org/wiki/Wikivoyage:Article_templates/Sections).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable

import httpx
import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.place import TripPlace
from app.contract.widgets.passages import Passages
from app.facts import OUTSIDE_LIMIT_S
from app.guides.search import GuidePassage, search_guides, unavailable_card
from app.guides.vectors import GuideVectors
from app.sources.wikivoyage_see import WIKIVOYAGE

log = structlog.get_logger()

# The passages text search gives the picker (a few more may follow from named sections). The chat
# quotes at most three.
CANDIDATES = 8

# The guide section each of these words asks about.
_SECTIONS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (section, re.compile(rf"\b(?:{words})\b", re.IGNORECASE))
    for section, words in (
        (
            "Eat",
            r"food|eat|eating|restaurants?|cuisine|dish|dishes|vegetarians?|vegans?|snacks?"
            r"|pastry|pastries",
        ),
        ("Drink", r"drinks?|drinking|bars?|pubs?|nightlife|clubs?|clubbing|coffee|wine|beer"),
        ("See", r"see|sights?|sightseeing|museums?|galler(?:y|ies)|views?|monuments?"),
        ("Do", r"things to do|activit(?:y|ies)|beach(?:es)?|festivals?|hiking|swim|swimming"),
        ("Buy", r"buy|shops?|shopping|markets?|souvenirs?"),
        ("Sleep", r"sleep|hotels?|hostels?|places to stay|where to stay"),
        (
            "Get around",
            r"get(?:ting)? around|transport|trams?|metro|bus|buses|bikes?|cycling|taxis?",
        ),
        ("Get in", r"airports?"),
    )
)


# Health and entry are GOV.UK's alone: the picker is not offered a guide's words on them.
_HEALTH_SECTION = "stay healthy"
_HEALTH_HEADING = re.compile(r"\b(?:hospitals?|pharmac(?:y|ies))\b", re.IGNORECASE)
_ENTRY = re.compile(r"\b(?:visas?|entry requirements?|etias|schengen)\b", re.IGNORECASE)
# About entry in "Get in" only: elsewhere a passport is for a discount, and a customs house or an
# immigration museum is a sight.
_ARRIVAL = re.compile(
    r"\b(?:passports?|immigration|border (?:controls?|checks?)|customs)\b", re.IGNORECASE
)
_ARRIVAL_SECTION = "get in"


def _offered(passage: GuidePassage) -> bool:
    if _HEALTH_SECTION in (passage.section.casefold(), passage.heading.casefold()):
        return False
    # A heading that is only about them: "The pharmacy museum" is a sight.
    if _HEALTH_HEADING.fullmatch(passage.heading.strip()):
        return False
    words = f"{passage.heading} {passage.text}"
    if _ENTRY.search(words):
        return False
    return passage.section.casefold() != _ARRIVAL_SECTION or not _ARRIVAL.search(words)


def sections_asked(question: str) -> tuple[str, ...]:
    """The guide sections the question's words name."""
    return tuple(section for section, words in _SECTIONS if words.search(question))


# A place and the traveller's words, giving the `passages` card with the candidates.
GuideSearch = Callable[[TripPlace, str], Awaitable[Passages]]


def guide_search(
    client: Callable[[], httpx.AsyncClient],
    sessions: Callable[[], async_sessionmaker[AsyncSession]],
    *,
    vectors: GuideVectors | None = None,
    limit_s: float = OUTSIDE_LIMIT_S,
) -> GuideSearch:
    """`search_guides` for one process. A first question fetches the guide: past `limit_s` the
    answer goes on without it, and the card says Unavailable."""

    async def search(place: TripPlace, question: str) -> Passages:
        try:
            async with asyncio.timeout(limit_s):
                return await search_guides(
                    place,
                    question,
                    CANDIDATES,
                    client=client(),
                    sessions=sessions(),
                    vectors=vectors,
                    sections=sections_asked(question),
                    keep=_offered,
                    # Shorter than the whole search's, so a slow fetch still leaves its fallback.
                    fetch_limit_s=limit_s * 0.7,
                )
        except TimeoutError:
            log.warning("guide_search_too_slow", source=WIKIVOYAGE)
            return unavailable_card(place)

    return search
