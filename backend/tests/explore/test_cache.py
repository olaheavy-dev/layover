"""The Explore cache: 24 hours per source, labelled Cached with its age, and a daily cap on
uncached Overpass calls (issue #326, P6a).

Expected failure before `app.explore.cache` and its tables exist: the import fails.
Real PostgreSQL, rolled back after each test (never mocked).

Working: the cap and the time to live are the figures the plan set (24 hours; a day's cap of
`DAILY_CAP`, well inside Private.coffee's "free and unlimited access", docs/references/
data-sources.md, checked 14 Dec 2026). A test names the figures it uses, so a change shows here.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.common import SourceLabel
from app.contract.dining import DiningResult
from app.contract.explore import SightsResult
from app.explore.cache import DAILY_CAP, TTL, SourceCache, cacheable

pytestmark = pytest.mark.anyio

T0 = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
OSM_LIVE = SourceLabel(
    status="live",
    source="OpenStreetMap",
    source_url="https://www.openstreetmap.org/copyright",
    captured_at=T0,
)
OSM_DOWN = SourceLabel(status="unavailable", source="OpenStreetMap")


def empty_dining() -> DiningResult:
    return DiningResult(place="York", state="empty", venues=[], sources=[OSM_LIVE])


def failed_dining() -> DiningResult:
    return DiningResult(place="York", state="error", venues=[], sources=[OSM_DOWN])


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def cache_for(db_session: AsyncSession, clock: Clock) -> Callable[..., SourceCache]:
    sessionmaker = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )

    def make(daily_cap: int = DAILY_CAP) -> SourceCache:
        return SourceCache(sessionmaker, clock=clock, daily_cap=daily_cap)

    return make


async def whole(
    cache: SourceCache,
    key: str,
    fetch: Callable[[], Awaitable[DiningResult]],
    source: str = "overpass",
) -> DiningResult:
    """An answer that must come (an uncapped source, or the cap not reached)."""
    result = await cache.through(source, key, DiningResult, fetch, capped=source == "overpass")
    assert result is not None
    return result


class Fetches:
    """A fetch that counts its calls and returns what it was given."""

    def __init__(self, result: DiningResult) -> None:
        self.result, self.calls = result, 0

    async def __call__(self) -> DiningResult:
        self.calls += 1
        return self.result


async def test_a_repeat_is_cached_with_its_age(
    cache_for: Callable[..., SourceCache], clock: Clock
) -> None:
    """Working: fetched at 09:00 and asked again at 09:00 + 3 h 10 min, the answer is the stored
    one (one fetch in all), its label is Cached, and its `captured_at` is still 09:00, so the
    page can say "3 hours old"."""
    cache, fetch = cache_for(), Fetches(empty_dining())
    first = await whole(cache, "dining:york", fetch)
    clock.now = T0 + timedelta(hours=3, minutes=10)
    again = await whole(cache, "dining:york", fetch)
    assert fetch.calls == 1
    assert first.sources[0].status == "live"
    assert again.sources[0].status == "cached"
    assert again.sources[0].captured_at == T0
    assert again.model_copy(update={"sources": first.sources}) == first


async def test_a_stale_entry_is_refetched(
    cache_for: Callable[..., SourceCache], clock: Clock
) -> None:
    """Working: the time to live is 24 hours. At 23 h 59 min the entry is used; at 24 h 1 min
    it is fetched again (2 fetches in all) and the new answer is live."""
    assert timedelta(hours=24) == TTL
    cache, fetch = cache_for(), Fetches(empty_dining())
    await whole(cache, "dining:york", fetch)
    clock.now = T0 + timedelta(hours=23, minutes=59)
    await whole(cache, "dining:york", fetch)
    assert fetch.calls == 1
    clock.now = T0 + timedelta(hours=24, minutes=1)
    fresh = await whole(cache, "dining:york", fetch)
    assert fetch.calls == 2
    assert fresh.sources[0].status == "live"


async def test_different_places_and_sources_have_their_own_entries(
    cache_for: Callable[..., SourceCache],
) -> None:
    cache, fetch = cache_for(), Fetches(empty_dining())
    await whole(cache, "dining:york", fetch)
    await whole(cache, "dining:lisbon", fetch)
    await whole(cache, "dining:york", fetch, "wikivoyage")
    assert fetch.calls == 3


async def test_a_stored_answer_that_no_longer_validates_is_a_miss(
    cache_for: Callable[..., SourceCache], db_session: AsyncSession
) -> None:
    """A row written by an older version of the contract (here: a made-up payload) is fetched
    again and replaced, never a 500."""
    from app.explore.models import SourceCacheRow

    db_session.add(
        SourceCacheRow(source="overpass", key="dining:york", payload={"old": 1}, fetched_at=T0)
    )
    await db_session.flush()
    cache, fetch = cache_for(), Fetches(empty_dining())
    result = await whole(cache, "dining:york", fetch)
    assert fetch.calls == 1
    assert result.state == "empty"
    again = await whole(cache, "dining:york", fetch)  # the replacement is read
    assert fetch.calls == 1
    assert again.sources[0].status == "cached"


async def test_a_failed_answer_is_not_kept(cache_for: Callable[..., SourceCache]) -> None:
    """An error is never stored, so the next visit asks again instead of showing a 24-hour
    outage."""
    cache, fetch = cache_for(), Fetches(failed_dining())
    for _ in range(2):
        result = await whole(cache, "dining:york", fetch)
        assert result.state == "error"
    assert fetch.calls == 2


async def test_a_partial_answer_is_not_kept(cache_for: Callable[..., SourceCache]) -> None:
    """A filled answer with an Unavailable label (the guide failed) is not stored either."""
    partial = SightsResult(place="York", state="empty", sights=[], sources=[OSM_LIVE])
    assert cacheable(partial)
    with_down = partial.model_copy(
        update={"sources": [OSM_LIVE, SourceLabel(status="unavailable", source="Wikivoyage")]}
    )
    assert not cacheable(with_down)
    assert not cacheable(failed_dining())


async def test_over_the_cap_is_unavailable(cache_for: Callable[..., SourceCache]) -> None:
    """Working: with a cap of 2, the first two uncached calls fetch and the third is refused
    (None: the caller shows the section as Unavailable, never as an empty list). A cached answer
    is still served over the cap, and `capped=False` calls (Wikivoyage) are not counted."""
    assert DAILY_CAP > 0
    cache = cache_for(daily_cap=2)
    fetch = Fetches(empty_dining())
    for name in ("a", "b"):
        assert await cache.through("overpass", name, DiningResult, fetch, capped=True) is not None
    assert await cache.through("overpass", "c", DiningResult, fetch, capped=True) is None
    assert fetch.calls == 2
    assert await cache.through("overpass", "a", DiningResult, fetch, capped=True) is not None
    assert fetch.calls == 2
    assert await cache.through("wikivoyage", "c", DiningResult, fetch, capped=False) is not None


async def test_the_cap_restarts_each_day(
    cache_for: Callable[..., SourceCache], clock: Clock
) -> None:
    cache, fetch = cache_for(daily_cap=1), Fetches(empty_dining())
    assert await cache.through("overpass", "a", DiningResult, fetch, capped=True) is not None
    assert await cache.through("overpass", "b", DiningResult, fetch, capped=True) is None
    clock.now = T0 + timedelta(days=1)
    assert await cache.through("overpass", "b", DiningResult, fetch, capped=True) is not None


async def test_a_failed_fetch_still_counts_against_the_cap(
    cache_for: Callable[..., SourceCache],
) -> None:
    """A refused or timed-out call used the server too, so it is counted: the cap is on calls
    made, not on answers kept."""
    cache = cache_for(daily_cap=1)
    fetch = Fetches(failed_dining())
    assert await cache.through("overpass", "a", DiningResult, fetch, capped=True) is not None
    assert await cache.through("overpass", "b", DiningResult, fetch, capped=True) is None
