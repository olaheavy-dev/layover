"""Explore: what is in one place for one date range (issue #326, P6a).

Dining and sights each go through the cache (`app.explore.cache`) and the Overpass calls run one
after the other, and one at a time per server process across requests (the Overpass row in
docs/references/data-sources.md). A
source that fails, or is over the day's cap, leaves the others as they are: its section is the
error state with an Unavailable label, never an empty list (decision 0011, rule 4). A place with
no map position makes no outside call at all. Events are not offered yet (P6c).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import httpx

from app.contract.common import SourceLabel
from app.contract.dining import OSM_SOURCE, DiningResult
from app.contract.explore import NO_POSITION_REASON, ExploreResult, SightsResult
from app.explore import cache as cache_module
from app.explore.cache import SourceCache
from app.explore.places import Entry
from app.sources import dining, sights

DEFAULT_DAYS = 30  # no dates given: today to today + 30 days (owner, Q5, 14 Dec 2026)
WINDOW_DAYS = 366  # dates may be at most this far ahead of today
WINDOW_MESSAGE = "Choose dates from yesterday to a year ahead."
MAX_DAYS = 31  # the longest range allowed, `to` minus `from`
OVERPASS = "overpass"


def today() -> date:
    # The UTC date, not the UK one: for an hour after midnight in British summer time it is
    # still yesterday here. The daily cap also restarts at 00:00 UTC.
    return datetime.now(UTC).date()


def date_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """The range to use. With no `from` it starts today; with no `to` it ends 30 days after
    `from` (never past the window). Raises ValueError (with a traveller-safe message) when a date
    is outside the window (yesterday to today + 366 days), or the range is backwards or too long.
    "Today" is the UTC date, so for a few hours each night it differs from a UK clock."""
    first = today() - timedelta(days=1)
    last = today() + timedelta(days=WINDOW_DAYS)
    for given in (date_from, date_to):
        if given is not None and not first <= given <= last:
            raise ValueError(WINDOW_MESSAGE)
    start = date_from or today()
    end = date_to or min(start + timedelta(days=DEFAULT_DAYS), last)
    if end < start:
        raise ValueError("The end date is before the start date.")
    if (end - start).days > MAX_DAYS:
        raise ValueError(f"Choose a range of at most {MAX_DAYS} days.")
    return start, end


def _unavailable_dining(place: str) -> DiningResult:
    down = SourceLabel(status="unavailable", source=OSM_SOURCE)
    return DiningResult(place=place, state="error", venues=[], sources=[down])


def _unavailable_sights(place: str) -> SightsResult:
    down = SourceLabel(status="unavailable", source=OSM_SOURCE)
    return SightsResult(place=place, state="error", sights=[], sources=[down])


async def explore(
    entry: Entry,
    date_from: date,
    date_to: date,
    *,
    client: httpx.AsyncClient,
    cache: SourceCache,
) -> ExploreResult:
    place = entry.place
    if place.position is None:
        return ExploreResult(
            place=place,
            date_from=date_from,
            date_to=date_to,
            dining=_unavailable_dining(place.name),
            sights=_unavailable_sights(place.name),
            events=None,
            unavailable_reason=NO_POSITION_REASON,
        )
    position = place.position
    # The cache key is the country and the QID, not the slug: a slug can change when the place
    # list is refreshed, a QID within its country does not.
    ident = f"{place.country}:{place.qid}"

    async def fetch_dining() -> DiningResult:
        return await dining.dining_for(place.name, position, entry.country_qid or "", client=client)

    async def fetch_sights() -> SightsResult:
        return await sights.sights_for(place.name, position, place.qid, place.name, client=client)

    # In series here, and one at a time per server process across requests (the slot in
    # osm_dining.overpass_slot): Private.coffee asks for no more than ten at a time.
    dining_result = await cache.through(
        OVERPASS, f"dining:{ident}", DiningResult, fetch_dining, capped=True
    )
    sights_result = await cache.through(
        OVERPASS, f"sights:{ident}", SightsResult, fetch_sights, capped=True
    )
    return ExploreResult(
        place=place,
        date_from=date_from,
        date_to=date_to,
        dining=dining_result or _unavailable_dining(place.name),
        sights=sights_result or _unavailable_sights(place.name),
        events=None,
        unavailable_reason=None,
    )


def new_cache(sessionmaker: object) -> SourceCache:
    """A cache on this process's sessions, with today's cap (read when called, so tests can
    change it)."""
    return SourceCache(sessionmaker, daily_cap=cache_module.DAILY_CAP)  # type: ignore[arg-type]
