"""The Explore cache: 24 hours per source, labelled Cached with its age, and a daily cap on
uncached Overpass calls (issue #326, P6a).

Expected failure before `app.explore.cache` and its tables exist: the import fails.
Real PostgreSQL (never mocked); what a test stores is deleted when it ends.

Working: the cap and the time to live are the figures the plan set (24 hours; a day's cap of
`DAILY_CAP`, well inside Private.coffee's "free and unlimited access", docs/references/
data-sources.md, checked 14 Dec 2026). A test names the figures it uses, so a change shows here.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import NullPool, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.contract.common import SourceLabel
from app.contract.dining import DiningResult
from app.contract.explore import SightsResult
from app.explore.cache import DAILY_CAP, TTL, KeptFor, SourceCache, cacheable
from app.explore.models import SourceCacheRow, SourceCall, SourceCallDay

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


class WatchedCache(SourceCache):
    """`looked` is set once the request has read the store for the first time. Nothing is awaited
    between that and joining the fetch in flight, so whoever sees it set knows the request is in."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.looked = asyncio.Event()

    async def _stored(self, source: str, key: str, ttl: KeptFor) -> dict[str, Any] | None:
        try:
            return await super()._stored(source, key, ttl)
        finally:
            self.looked.set()


Sessions = async_sessionmaker[AsyncSession]


@pytest.fixture
async def sessions(database_url: str) -> AsyncIterator[Sessions]:
    """Every session has its own connection, as in the app: requests that run together must not
    share one, whose savepoints close in any order on a busy machine (#513). What the test stored
    is deleted at the end."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield maker
    finally:
        async with maker() as session, session.begin():
            for table in (SourceCacheRow, SourceCall, SourceCallDay):
                await session.execute(delete(table))
        await engine.dispose()


@pytest.fixture
def cache_for(sessions: Sessions, clock: Clock) -> Callable[..., WatchedCache]:
    def make(daily_cap: int = DAILY_CAP) -> WatchedCache:
        return WatchedCache(sessions, clock=clock, daily_cap=daily_cap)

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
    cache_for: Callable[..., WatchedCache], clock: Clock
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
    cache_for: Callable[..., WatchedCache], clock: Clock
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
    cache_for: Callable[..., WatchedCache],
) -> None:
    cache, fetch = cache_for(), Fetches(empty_dining())
    await whole(cache, "dining:york", fetch)
    await whole(cache, "dining:lisbon", fetch)
    await whole(cache, "dining:york", fetch, "wikivoyage")
    assert fetch.calls == 3


async def test_a_stored_answer_that_no_longer_validates_is_a_miss(
    cache_for: Callable[..., WatchedCache], sessions: Sessions
) -> None:
    """A row written by an older version of the contract (here: a made-up payload) is fetched
    again and replaced, never a 500."""
    async with sessions() as session, session.begin():
        session.add(
            SourceCacheRow(source="overpass", key="dining:york", payload={"old": 1}, fetched_at=T0)
        )
    cache, fetch = cache_for(), Fetches(empty_dining())
    result = await whole(cache, "dining:york", fetch)
    assert fetch.calls == 1
    assert result.state == "empty"
    again = await whole(cache, "dining:york", fetch)  # the replacement is read
    assert fetch.calls == 1
    assert again.sources[0].status == "cached"


async def test_a_failed_answer_is_not_kept(cache_for: Callable[..., WatchedCache]) -> None:
    """An error is never stored, so the next visit asks again instead of showing a 24-hour
    outage."""
    cache, fetch = cache_for(), Fetches(failed_dining())
    for _ in range(2):
        result = await whole(cache, "dining:york", fetch)
        assert result.state == "error"
    assert fetch.calls == 2


async def test_a_partial_answer_is_not_kept(cache_for: Callable[..., WatchedCache]) -> None:
    """A filled answer with an Unavailable label (the guide failed) is not stored either."""
    partial = SightsResult(place="York", state="empty", sights=[], sources=[OSM_LIVE])
    assert cacheable(partial)
    with_down = partial.model_copy(
        update={"sources": [OSM_LIVE, SourceLabel(status="unavailable", source="Wikivoyage")]}
    )
    assert not cacheable(with_down)
    assert not cacheable(failed_dining())


async def test_over_the_cap_is_unavailable(cache_for: Callable[..., WatchedCache]) -> None:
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
    cache_for: Callable[..., WatchedCache], clock: Clock
) -> None:
    cache, fetch = cache_for(daily_cap=1), Fetches(empty_dining())
    assert await cache.through("overpass", "a", DiningResult, fetch, capped=True) is not None
    assert await cache.through("overpass", "b", DiningResult, fetch, capped=True) is None
    clock.now = T0 + timedelta(days=1)
    assert await cache.through("overpass", "b", DiningResult, fetch, capped=True) is not None


async def test_a_failed_fetch_still_counts_against_the_cap(
    cache_for: Callable[..., WatchedCache],
) -> None:
    """A refused or timed-out call used the server too, so it is counted: the cap is on calls
    made, not on answers kept."""
    cache = cache_for(daily_cap=1)
    fetch = Fetches(failed_dining())
    assert await cache.through("overpass", "a", DiningResult, fetch, capped=True) is not None
    assert await cache.through("overpass", "b", DiningResult, fetch, capped=True) is None


class SlowFetch(Fetches):
    """A fetch that lasts until `release` is set, so other requests arrive while it is in flight.
    `started` is set when the first call begins."""

    def __init__(self, result: DiningResult) -> None:
        super().__init__(result)
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def __call__(self) -> DiningResult:
        self.calls += 1
        self.started.set()
        await self.release.wait()
        return self.result


# Only so that a broken test ends: nothing here waits for a set time.
GIVE_UP_S = 30


async def arrive(
    cache_for: Callable[..., WatchedCache], key: str, fetch: SlowFetch
) -> asyncio.Task[DiningResult | None]:
    """A request, with its own cache as each request builds one, that has looked in the store."""
    cache = cache_for()
    task = asyncio.ensure_future(cache.through("overpass", key, DiningResult, fetch, capped=True))
    await asyncio.wait_for(cache.looked.wait(), GIVE_UP_S)
    return task


async def burst(
    cache_for: Callable[..., WatchedCache], keys: list[str], fetches: dict[str, SlowFetch]
) -> list[DiningResult | None]:
    """One request per key in `keys`. Every fetch is in flight and every request has arrived
    before any fetch ends."""
    tasks = []
    for key in keys:
        tasks.append(await arrive(cache_for, key, fetches[key]))
        await asyncio.wait_for(fetches[key].started.wait(), GIVE_UP_S)
    for fetch in fetches.values():
        fetch.release.set()
    return await asyncio.wait_for(asyncio.gather(*tasks), GIVE_UP_S)


async def calls_today(sessions: Sessions) -> int:
    async with sessions() as session:
        total = await session.scalar(select(func.coalesce(func.sum(SourceCallDay.calls), 0)))
    return int(total or 0)


async def test_a_burst_for_one_place_makes_one_call_and_spends_one_unit(
    cache_for: Callable[..., WatchedCache], sessions: Sessions
) -> None:
    """Working: 6 requests for the same uncached place arrive while it is in flight. The first
    fetches (1 source call, 1 unit of the day's allowance); the other 5 wait for it and share its
    answer, so the source is called 1 time and the allowance is 1, not 6."""
    fetch = SlowFetch(empty_dining())
    results = await burst(cache_for, ["dining:York:Q1"] * 6, {"dining:York:Q1": fetch})
    assert fetch.calls == 1
    assert await calls_today(sessions) == 1
    assert all(r is not None and r.state == "empty" for r in results)


async def test_a_burst_behind_a_failed_fetch_shares_the_failure_without_spending_more(
    cache_for: Callable[..., WatchedCache], sessions: Sessions
) -> None:
    """Chosen: waiters behind a failed fetch get the same Unavailable answer and do not retry,
    so a burst on a failing server spends 1 unit, not one each. The error is not stored, so the
    next visit after the burst asks again."""
    fetch = SlowFetch(failed_dining())
    results = await burst(cache_for, ["dining:York:Q1"] * 4, {"dining:York:Q1": fetch})
    assert fetch.calls == 1
    assert await calls_today(sessions) == 1
    assert all(r is not None and r.state == "error" for r in results)
    later = await whole(cache_for(), "dining:York:Q1", fetch)
    assert fetch.calls == 2
    assert later.state == "error"


async def test_different_keys_still_run_together(
    cache_for: Callable[..., WatchedCache], sessions: Sessions
) -> None:
    """Both fetches are in flight before either ends (see `burst`)."""
    fetches = {
        "dining:York:Q1": SlowFetch(empty_dining()),
        "dining:Lisbon:Q2": SlowFetch(empty_dining()),
    }
    await burst(cache_for, list(fetches), fetches)
    assert [f.calls for f in fetches.values()] == [1, 1]
    assert await calls_today(sessions) == 2


async def test_the_registry_leaves_nothing_behind(
    cache_for: Callable[..., WatchedCache],
) -> None:
    """After a burst, a failed fetch and a fetch that raises, no key is left in flight."""
    from app.explore import cache as cache_module

    ok, bad = SlowFetch(empty_dining()), SlowFetch(failed_dining())
    await burst(cache_for, ["dining:York:Q1"] * 3, {"dining:York:Q1": ok})
    await burst(cache_for, ["dining:Bad:Q3"] * 3, {"dining:Bad:Q3": bad})

    async def explodes() -> DiningResult:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        await cache_for().through("overpass", "dining:Boom:Q4", DiningResult, explodes, capped=True)
    assert cache_module.in_flight() == 0


async def start_burst(
    cache_for: Callable[..., WatchedCache], fetch: SlowFetch, waiters: int
) -> tuple[asyncio.Task[DiningResult | None], list[asyncio.Task[DiningResult | None]]]:
    """A leader task in its fetch, then `waiters` tasks waiting on it."""
    leader = await arrive(cache_for, "dining:York:Q1", fetch)
    await asyncio.wait_for(fetch.started.wait(), GIVE_UP_S)
    return leader, [await arrive(cache_for, "dining:York:Q1", fetch) for _ in range(waiters)]


async def test_cancelling_one_waiter_does_not_hurt_the_others(
    cache_for: Callable[..., WatchedCache], sessions: Sessions
) -> None:
    """A request timeout or a client leaving cancels its own wait only. The leader and the
    other waiters still get the answer (asyncio.shield, no InvalidStateError), and the source
    was called once for one unit of the allowance."""
    from app.explore import cache as cache_module

    fetch = SlowFetch(empty_dining())
    leader, waiters = await start_burst(cache_for, fetch, 3)
    waiters[1].cancel()
    fetch.release.set()
    done = await asyncio.wait_for(
        asyncio.gather(leader, *waiters, return_exceptions=True), GIVE_UP_S
    )
    assert isinstance(done[2], asyncio.CancelledError)
    for answer in (done[0], done[1], done[3]):
        assert isinstance(answer, DiningResult)
        assert answer.state == "empty"
    assert fetch.calls == 1
    assert await calls_today(sessions) == 1
    assert cache_module.in_flight() == 0


async def test_cancelling_the_leader_does_not_leave_waiters_hanging(
    cache_for: Callable[..., WatchedCache],
) -> None:
    """Chosen: waiters behind a leader that was cancelled mid-fetch get None, the same
    "Unavailable" answer as an over-the-cap place, and do not retry. None of them waits for ever
    (the fetch here never ends), and nothing is left in flight. The cancelled leader's own
    CancelledError still reaches its caller."""
    from app.explore import cache as cache_module

    fetch = SlowFetch(empty_dining())
    leader, waiters = await start_burst(cache_for, fetch, 2)
    leader.cancel()
    answers = await asyncio.wait_for(asyncio.gather(*waiters), GIVE_UP_S)
    assert answers == [None, None]
    with pytest.raises(asyncio.CancelledError):
        await leader
    assert cache_module.in_flight() == 0
