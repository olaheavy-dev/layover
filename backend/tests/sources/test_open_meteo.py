"""Open-Meteo's limits, the cost of a request and the shared cache (`app.sources.open_meteo`,
`app.explore.cache`), written before the code.

Expected failure before the module exists: every test fails at import (ModuleNotFoundError).

The figures, from https://open-meteo.com/en/pricing and https://open-meteo.com/en/terms, read
22 Dec 2026: the free API allows "600 calls / min", "5.000 calls / hour", "10.000 calls / day"
and "300.000 calls / month"; a request for "more than 10 weather variables" or "more than 2 weeks
for a single location" counts as several, in fractions. Layover rounds each request up to a whole
call and stops at 90% of each limit (step 3 design, section 5).
"""

from __future__ import annotations

import asyncio
import calendar
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.contract.place import TripPlace
from app.contract.widgets.climate_chart import ClimateChart
from app.explore.cache import NoSeaHere, SourceCache
from app.explore.models import SourceCacheRow, SourceCall
from app.facts import FactContext
from app.facts.kinds import climate as climate_kind
from app.facts.kinds import sea as sea_kind
from app.facts.service import gather
from app.sources import climate, open_meteo, sea
from app.sources.errors import SourceFailed
from tests.facts.places import LISBON, NOWHERE, ROME, month
from tests.recorded_check import RECORDED_DIR, load_recording
from tests.sources.open_meteo_fake import OpenMeteo

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 22)
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def cache(db_session: AsyncSession, clock: Clock) -> SourceCache:
    sessionmaker = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    lock = asyncio.Lock()

    @asynccontextmanager
    async def one_at_a_time() -> AsyncIterator[AsyncSession]:
        """The test database is one connection, whose savepoints cannot overlap."""
        async with lock, sessionmaker() as session:
            yield session

    return SourceCache(one_at_a_time, clock=clock)  # type: ignore[arg-type]


async def spent(db_session: AsyncSession, calls: int, ago: timedelta) -> None:
    db_session.add(SourceCall(source="open_meteo", at=NOW - ago, cost=calls))
    await db_session.commit()


async def weather(provider: OpenMeteo, cache: SourceCache, travel: int = 5) -> ClimateChart | None:
    async with provider.client() as client:
        return await climate.climate_card(LISBON, travel, client=client, cache=cache)


@pytest.mark.parametrize(
    ("days", "calls"), [(1, 1), (14, 1), (15, 2), (30, 3), (31, 3), (91, 7), (92, 7)]
)
def test_a_92_day_request_costs_seven(days: int, calls: int) -> None:
    """Working: days / 14, rounded up: 14 is 1, 15 is 1.07 so 2, 31 is 2.21 so 3, 92 is 6.57 so
    7.
    Source: the module's docstring ("more than 2 weeks" counts in fractions), read 22 Dec 2026.
    """
    assert open_meteo.request_cost(days) == calls


@pytest.mark.parametrize(
    ("calls", "ago"),
    [
        (9_000, timedelta(hours=23)),
        (4_500, timedelta(minutes=59)),
        (540, timedelta(seconds=59)),
    ],
)
async def test_at_ninety_percent_of_a_limit_the_card_is_unavailable(
    db_session: AsyncSession, cache: SourceCache, calls: int, ago: timedelta
) -> None:
    """Working: 90% of 10,000 a day is 9,000, of 5,000 an hour 4,500, of 600 a minute 540. Each
    is already spent inside its window, so no request is sent.
    Source: the module's docstring, read 22 Dec 2026.
    """
    await spent(db_session, calls, ago)
    provider = OpenMeteo()

    async with provider.client() as client:
        ctx = FactContext(LISBON, month(2027, 5), client, cache, TODAY)
        card = await climate_kind.SOURCE.fetch(ctx)

    assert card is not None
    assert card.state == "error"
    assert card.sources[0].status == "unavailable"
    assert provider.requests == []


@pytest.mark.parametrize(
    ("calls", "ago", "sent"),
    [
        # A May weather card costs 210 (30 requests of 91 days, 7 each).
        (8_790, timedelta(hours=1, minutes=1), True),
        (8_791, timedelta(hours=1, minutes=1), False),
        (330, timedelta(seconds=30), True),
        (331, timedelta(seconds=30), False),
        (9_000, timedelta(days=1, seconds=1), True),
        (4_500, timedelta(hours=1, seconds=1), True),
        (540, timedelta(minutes=1, seconds=1), True),
    ],
)
async def test_a_card_is_fetched_only_when_all_of_its_calls_fit(
    db_session: AsyncSession, cache: SourceCache, calls: int, ago: timedelta, sent: bool
) -> None:
    """Working: May's weather is 30 requests of April to June (30 + 31 + 30 = 91 days), 7 calls
    each, 210. 8,790 + 210 = 9,000 fits the day; 8,791 does not. 330 + 210 = 540 fits the minute;
    331 does not. Calls older than a window do not count in it. All 30 requests or none, so the
    average is never of fewer years.
    Source: the module's docstring, read 22 Dec 2026.
    """
    await spent(db_session, calls, ago)
    provider = OpenMeteo()

    card = await weather(provider, cache)

    assert (card is not None) == sent
    assert len(provider.requests) == (30 if sent else 0)


async def test_two_places_at_once_cannot_both_take_the_last_calls(database_url: str) -> None:
    """Working: two connections ask for 1 card each with room for one: 330 spent, 210 each, and
    540 a minute. Exactly one is allowed.
    Source: the module's docstring, read 22 Dec 2026. The rows are committed, so the test removes
    them.
    """
    engine = create_async_engine(database_url, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    mine = SourceCall.source == "test_limits"
    try:
        cache = SourceCache(sessions)
        assert await cache._spend("test_limits", 330, open_meteo.LIMITS)

        allowed = await asyncio.gather(
            *(cache._spend("test_limits", 210, open_meteo.LIMITS) for _ in range(2))
        )

        assert sorted(allowed) == [False, True]
    finally:
        async with sessions() as session:
            await session.execute(delete(SourceCall).where(mine))
            await session.commit()
        await engine.dispose()


async def test_the_calls_of_a_card_are_counted_before_it_is_sent(
    db_session: AsyncSession, cache: SourceCache
) -> None:
    """Working: May's weather is 30 x 7 = 210 calls; its sea, 4 Mays of 31 days, 4 x 3 = 12.
    Source: the module's docstring, read 22 Dec 2026.
    """
    provider = OpenMeteo()

    async with provider.client() as client:
        await climate.climate_card(LISBON, 5, client=client, cache=cache)
        await sea.sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    costs = (await db_session.scalars(select(SourceCall.cost).order_by(SourceCall.id))).all()
    assert list(costs) == [210, 12]


async def test_a_winter_card_costs_211(db_session: AsyncSession, cache: SourceCache) -> None:
    """Working: January's card asks January and February 1991 (59 days, 5 calls), 29 winters of
    December to February (90 or 91 days, 7 each, 203) and December 2020 (31 days, 3): 211.
    Source: the module's docstring, read 22 Dec 2026.
    """
    provider = OpenMeteo()

    await weather(provider, cache, travel=1)

    assert (await db_session.scalars(select(SourceCall.cost))).all() == [211]
    assert len(provider.requests) == 31


async def test_over_the_limit_is_unavailable_never_inland(
    db_session: AsyncSession, cache: SourceCache
) -> None:
    """Working: with the day's 9,000 spent, the sea answers with an Unavailable card (None would
    mean "no sea here"), and nothing is stored as inland: the next day it asks and gets a figure.
    Source: decision 0011 rule 4.
    """
    await spent(db_session, 9_000, timedelta(hours=23))
    provider = OpenMeteo()

    async with provider.client() as client:
        ctx = FactContext(LISBON, month(2027, 5), client, cache, TODAY)
        card = await sea_kind.SOURCE.fetch(ctx)
        assert card is not None
        assert card.state == "error"
        assert provider.requests == []

        await spent(db_session, -9_000, timedelta(hours=23))
        card = await sea_kind.SOURCE.fetch(ctx)

    assert card is not None
    assert card.state == "filled"


async def test_a_place_with_no_sea_has_no_sea_card(cache: SourceCache) -> None:
    """Working: every hour is null, so the fact does not apply.
    Source: the step 3 design, 6b ("No card for an inland place").
    """
    async with OpenMeteo(sea=lambda day: None).client() as client:
        ctx = FactContext(LISBON, month(2027, 5), client, cache, TODAY)

        assert await sea_kind.SOURCE.fetch(ctx) is None


async def test_two_trips_asking_for_one_place_and_month_make_one_set_of_requests(
    db_session: AsyncSession, cache: SourceCache, clock: Clock
) -> None:
    """Working: two asks at once and one more a year later make May's 30 requests once. Weather
    is kept for ever; the later label says Cached, with the first capture time.
    Source: the step 3 design, 6b ("stored once per place and month and shared by every trip").
    """
    provider = OpenMeteo(delay=0.01)

    first, second = await asyncio.gather(weather(provider, cache), weather(provider, cache))
    clock.now = NOW + timedelta(days=365)
    later = await weather(provider, cache)

    assert first is not None
    assert second is not None
    assert later is not None
    assert len(provider.requests) == 30
    assert first.months == second.months == later.months
    [captured] = [s.captured_at for s in first.sources]
    assert [(s.status, s.captured_at) for s in later.sources] == [("cached", captured)]


async def test_the_sea_is_asked_again_after_90_days(cache: SourceCache, clock: Clock) -> None:
    """Working: 4 requests at first; at 89 days none; at 90 days May has still ended in 4 years
    (2023 to 2026), so 4 more.
    Source: the step 3 design, 6b ("After 90 days").
    """
    provider = OpenMeteo()

    async with provider.client() as client:
        counts = []
        for days in (0, 89, 90):
            clock.now = NOW + timedelta(days=days)
            await sea.sea_card(LISBON, 5, TODAY, client=client, cache=cache)
            counts.append(len(provider.requests))

    assert counts == [4, 4, 8]


async def test_at_most_five_requests_are_sent_at_once(cache: SourceCache) -> None:
    """Working: weather's 30 requests and the sea's 4, on one client, never more than 5 in the
    air.
    Source: the step 3 wave 1 plan, task 5.
    """
    provider = OpenMeteo(delay=0.001)

    async with provider.client() as client:
        await asyncio.gather(
            climate.climate_card(LISBON, 5, client=client, cache=cache),
            sea.sea_card(LISBON, 5, TODAY, client=client, cache=cache),
        )

    assert (len(provider.requests), provider.most_at_once) == (34, 5)


async def test_only_a_position_dates_and_variables_are_sent(cache: SourceCache) -> None:
    """Working: Lisbon is (38.708, -9.139); April to June 1991 is the first of May's windows. No
    name, ID or key.
    Source: the step 3 wave 1 plan's global constraints.
    """
    provider = OpenMeteo()

    async with provider.client() as client:
        await climate.climate_card(LISBON, 5, client=client, cache=cache)
        await sea.sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    asked = {str(r.url.copy_with(query=None)): dict(r.url.params) for r in provider.requests[::-1]}
    where = {"latitude": "38.708", "longitude": "-9.139"}
    assert asked[open_meteo.ARCHIVE_URL] == where | {
        "start_date": "1991-04-01",
        "end_date": "1991-06-30",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
        "models": "era5_seamless",
        "timezone": "auto",
    }
    assert asked[open_meteo.MARINE_URL] == where | {
        "start_date": "2023-05-01",
        "end_date": "2023-05-31",
        "hourly": "sea_surface_temperature",
        "cell_selection": "sea",
    }


@pytest.mark.parametrize("status", [400, 429, 500])
async def test_a_refused_request_fails_without_saying_where(
    cache: SourceCache, status: int
) -> None:
    """Working: a refusal is a failure, and its message holds no position or address.
    Source: the step 3 wave 1 plan's global constraints (no positions in any log).
    """
    with pytest.raises(SourceFailed) as error:
        await weather(OpenMeteo(status=status), cache)

    assert "38.708" not in str(error.value)
    assert "http" not in str(error.value)
    assert error.value.__cause__ is None
    assert error.value.__suppress_context__


@pytest.mark.parametrize("body", [{}, {"daily": {"time": []}}, "not json"])
async def test_an_answer_that_cannot_be_read_fails(cache: SourceCache, body: object) -> None:
    """Working: an answer with no days, or too few, is a failure, never a short average.
    Source: decision 0011 rule 4.
    """

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps(body) if body != "not json" else "<html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        with pytest.raises(SourceFailed):
            await climate.climate_card(LISBON, 5, client=client, cache=cache)


async def test_one_failed_request_stores_nothing_and_the_calls_stay_counted(
    db_session: AsyncSession, cache: SourceCache
) -> None:
    """Working: the 12th of May's 30 weather requests is refused. No card is kept, so the next
    ask sends requests again, and the 210 calls of the first stay counted: 420 after two.
    Source: the module's docstring, read 22 Dec 2026.
    """
    with pytest.raises(SourceFailed):
        await weather(OpenMeteo(fail_on=12), cache)

    assert (await db_session.scalars(select(SourceCacheRow))).all() == []
    assert (await db_session.scalars(select(SourceCall.cost))).all() == [210]

    again = OpenMeteo()
    assert await weather(again, cache) is not None
    assert len(again.requests) == 30
    assert (await db_session.scalars(select(SourceCall.cost))).all() == [210, 210]


async def test_one_failed_sea_request_stores_nothing(
    db_session: AsyncSession, cache: SourceCache
) -> None:
    """Working: the 2nd of May's 4 sea requests is refused. No answer is kept, so it is
    Unavailable, not a card of 3 years, and the 12 calls stay counted.
    Source: the module's docstring, read 22 Dec 2026.
    """
    async with OpenMeteo(fail_on=2).client() as client:
        with pytest.raises(SourceFailed):
            await sea.sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    assert (await db_session.scalars(select(SourceCacheRow))).all() == []
    assert (await db_session.scalars(select(SourceCall.cost))).all() == [12]


async def test_a_sea_card_with_too_few_years_is_asked_again_after_30_days(
    cache: SourceCache, clock: Clock
) -> None:
    """Working: only 2023 and 2024 have values: 4 requests, none at 29 days, 4 more at 30.
    Source: the module's docstring for the 30 days.
    """
    provider = OpenMeteo(sea=lambda day: 17.0 if day.year <= 2024 else None)
    counts = []
    async with provider.client() as client:
        for days in (0, 29, 30):
            clock.now = NOW + timedelta(days=days)
            await sea.sea_card(LISBON, 5, TODAY, client=client, cache=cache)
            counts.append(len(provider.requests))

    assert counts == [4, 4, 8]


async def test_the_recorded_february_2025_has_the_gap() -> None:
    """Working: the recording is February 2025 for Lisbon. Days 12 to 28 have all their hours,
    17 days; 1 to 10 have none and 11 starts at 06:00, so 11 days are missing and the month does
    not count.
    Source: tests/recorded/open_meteo/sea_lisbon_february_2025.json (captured from Open-Meteo,
    see the file's `captured_at`).
    """
    replay = httpx.MockTransport(_replay("sea_lisbon_february_2025"))
    async with httpx.AsyncClient(transport=replay) as http:
        days, _, any_value = await sea.daily_sea(
            LISBON_POSITION, (date(2025, 2, 1), date(2025, 2, 28)), client=http
        )

    assert any_value
    assert [day.day for day, _ in days] == list(range(12, 29))
    assert not climate.month_is_complete({day.day for day, _ in days}, 28)


def gappy(day: date) -> tuple[float | None, float | None, float | None]:
    """No high temperature in any May from 1991 to 1998, so 22 years of 30: too few."""
    return (None if day.month == 5 and day.year <= 1998 else 20.0), 10.0, 0.0


async def test_a_weather_card_with_a_gap_says_so_and_is_asked_again_after_30_days(
    cache: SourceCache, clock: Clock
) -> None:
    """Working: May's high is not known (22 years, under 24), April's and June's are 20. The card
    is kept 30 days, so no request at 29 days and 30 again at 30.
    Source: WMO-No. 1203, 4.4.2 (read 22 Dec 2026), and the module's docstring for the 30 days.
    """
    provider = OpenMeteo(weather=gappy)
    counts = []
    for days in (0, 29, 30):
        clock.now = NOW + timedelta(days=days)
        card = await weather(provider, cache)
        counts.append(len(provider.requests))

    assert card is not None
    assert (card.state, card.missing) == (
        "not_known",
        "Not enough years of weather data for this place",
    )
    assert [(m.month, m.high_c, m.low_c) for m in card.months] == [
        (4, 20.0, 10.0),
        (5, None, 10.0),
        (6, 20.0, 10.0),
    ]
    assert counts == [30, 30, 60]


@pytest.mark.parametrize("kind", [climate_kind, sea_kind], ids=["weather", "sea"])
async def test_a_place_with_no_position_is_not_known_and_asks_nothing(
    db_session: AsyncSession, cache: SourceCache, kind: Any
) -> None:
    """Working: no position, so there is nothing to ask and no call is counted.
    Source: the step 3 design, 6b.6.
    """
    provider = OpenMeteo()

    async with provider.client() as client:
        ctx = FactContext(NOWHERE, month(2027, 5), client, cache, TODAY)
        card = await kind.SOURCE.fetch(ctx)

    assert card is not None
    assert (card.state, card.missing) == ("not_known", "Layover has no position for this place")
    assert provider.requests == []
    assert (await db_session.scalars(select(SourceCall))).all() == []


def _replay(name: str) -> Callable[[httpx.Request], httpx.Response]:
    recording = load_recording("open_meteo", name)

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=recording.response)

    return answer


async def test_the_recorded_lisbon_weather_is_read() -> None:
    """Working: the recording is April to June 2020, 30 + 31 + 30 = 91 days, each with a high, a
    low and an amount of rain.
    Source: tests/recorded/open_meteo/climate_lisbon.json (captured from Open-Meteo, see the
    file's `captured_at`).
    """
    async with httpx.AsyncClient(transport=httpx.MockTransport(_replay("climate_lisbon"))) as http:
        days = await climate.daily_weather(
            LISBON_POSITION, (date(2020, 4, 1), date(2020, 6, 30)), client=http
        )

    assert len(days) == 91
    assert all(None not in (d.high_c, d.low_c, d.precipitation_mm) for d in days)


async def test_the_recorded_lisbon_sea_is_read() -> None:
    """Working: the recording is May 2026, 31 days of 24 hours, so 31 daily means.
    Source: tests/recorded/open_meteo/sea_lisbon.json (captured from Open-Meteo, see the file's
    `captured_at`).
    """
    async with httpx.AsyncClient(transport=httpx.MockTransport(_replay("sea_lisbon"))) as http:
        days, grid, _ = await sea.daily_sea(
            LISBON_POSITION, (date(2026, 5, 1), date(2026, 5, 31)), client=http
        )

    assert (grid.lat, grid.lon) == (38.708336, -9.208328)
    assert [day for day, _ in days] == [
        date(2026, 5, d) for d in range(1, calendar.monthrange(2026, 5)[1] + 1)
    ]


assert LISBON.position is not None
LISBON_POSITION = LISBON.position


async def _record(name: str, url: str, params: dict[str, str], docs: str) -> None:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, params=params)
    response.raise_for_status()
    recording = {
        "provider": "open_meteo",
        "captured_at": datetime.now(UTC).date().isoformat(),
        "source": docs,
        "request": {"method": "GET", "url": url, "parameters": params},
        "response": response.json(),
    }
    path = Path(RECORDED_DIR) / "open_meteo" / f"{name}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(recording, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


@pytest.mark.live
async def test_live_records_lisbon_weather() -> None:
    """Working: not a figure; it rewrites the recording.
    Source: https://open-meteo.com/en/docs/historical-weather-api
    """
    await _record(
        "climate_lisbon",
        open_meteo.ARCHIVE_URL,
        climate.query(LISBON_POSITION, (date(2020, 4, 1), date(2020, 6, 30))),
        "https://open-meteo.com/en/docs/historical-weather-api",
    )


@pytest.mark.live
async def test_live_records_lisbon_sea() -> None:
    """Working: not a figure; it rewrites the recording.
    Source: https://open-meteo.com/en/docs/marine-weather-api
    """
    await _record(
        "sea_lisbon",
        open_meteo.MARINE_URL,
        sea.query(LISBON_POSITION, (date(2026, 5, 1), date(2026, 5, 31))),
        "https://open-meteo.com/en/docs/marine-weather-api",
    )


@pytest.mark.live
async def test_live_records_lisbon_february_2025() -> None:
    """Working: not a figure; it rewrites the recording of the provider's gap.
    Source: https://open-meteo.com/en/docs/marine-weather-api
    """
    await _record(
        "sea_lisbon_february_2025",
        open_meteo.MARINE_URL,
        sea.query(LISBON_POSITION, (date(2025, 2, 1), date(2025, 2, 28))),
        "https://open-meteo.com/en/docs/marine-weather-api",
    )


def test_no_sea_is_an_answer_that_can_be_stored() -> None:
    """Working: "no sea here" is stored like any answer, so it must count as a whole answer.
    Source: the step 3 wave 1 plan, task 5.
    """
    assert sea.SeaAnswer(state="empty", sources=[], found=NoSeaHere()).model_dump(mode="json")


class Uncached:
    """A cache that keeps nothing and allows every call, so the queue alone decides the time."""

    async def through(self, *args: Any, **kwargs: Any) -> Any:
        return await args[3]()


Arrived = tuple[float, str]  # seconds after the start, and the card's state


async def cards_on_a_fake_clock(
    monkeypatch: pytest.MonkeyPatch, *places: TripPlace
) -> tuple[list[dict[str, Arrived]], int]:
    """Gather the weather and sea cards for every place at once, each request taking 3 seconds
    of a clock the test moves on a second at a time, so no real time passes. The weather source
    is listed first, so its requests are queued first. December 2027 asked on 5 Jan 2027: 31
    weather requests and 5 sea (Decembers 2022 to 2026) for each place."""
    loop = asyncio.get_running_loop()
    now = 1_000.0
    monkeypatch.setattr(loop, "time", lambda: now)
    provider = OpenMeteo(delay=3)
    found: list[dict[str, Arrived]] = [{} for _ in places]

    async with provider.client() as client:

        async def trip(index: int, place: TripPlace) -> None:
            ctx = FactContext(place, month(2027, 12), client, Uncached(), date(2027, 1, 5))  # type: ignore[arg-type]
            async for kind, card in gather(ctx, [climate_kind.SOURCE, sea_kind.SOURCE]):
                assert card is not None
                found[index][kind] = (now - 1_000.0, card.state)

        trips = [asyncio.create_task(trip(i, place)) for i, place in enumerate(places)]
        while not all(task.done() for task in trips):
            for _ in range(200):  # let everything due at this second happen
                await asyncio.sleep(0)
            now += 1
        await asyncio.gather(*trips)
    return found, provider.most_at_once


async def test_the_sea_goes_ahead_of_the_weathers_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Working: 5 weather requests are sent at 0 s. The 5 freed at 3 s go to the sea, which is
    done at 6 s, inside its 15. The other 26 weather requests take 6 rounds from 6 s: done at
    24 s, inside 50.
    Source: the sources' own limits (`app.facts.kinds`) and 5 requests at once (design, 5).
    """
    found, most_at_once = await cards_on_a_fake_clock(monkeypatch, LISBON)

    assert found == [{"sea_conditions": (6, "filled"), "climate_chart": (24, "filled")}]
    assert most_at_once == 5


async def test_two_trips_at_once_fit_their_time_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Working: 5 weather requests of the first trip are sent at 0 s, its sea at 3 s (done at
    6 s) and the second's at 6 s (done at 9 s). 26 + 31 = 57 weather requests are left, 12
    rounds from 9 s: the first trip's 26 end in the 6th, at 27 s, the last in the 12th, at 45 s.
    Source: the sources' own limits (`app.facts.kinds`) and 5 requests at once (design, 5).
    """
    found, most_at_once = await cards_on_a_fake_clock(monkeypatch, LISBON, ROME)

    assert found == [
        {"sea_conditions": (6, "filled"), "climate_chart": (27, "filled")},
        {"sea_conditions": (9, "filled"), "climate_chart": (45, "filled")},
    ]
    assert most_at_once == 5


async def test_a_card_cancelled_while_queued_keeps_its_calls_counted(
    db_session: AsyncSession, cache: SourceCache
) -> None:
    """Working: 5 requests are held, so May's weather card waits and is cancelled with none of
    its 30 requests sent. Its 210 calls stay counted, as all of a card's calls are counted before
    any is sent. The 5 places are free again afterwards.
    Source: `app.explore.cache`'s docstring, read 23 Dec 2026.
    """
    release = asyncio.Event()
    sent: list[httpx.Request] = []
    arrived = asyncio.Semaphore(0)  # one for each request that reaches the provider

    async def five_arrive() -> None:
        for _ in range(5):
            await arrived.acquire()

    async def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        arrived.release()
        await release.wait()
        return httpx.Response(200, json={"daily": {"time": []}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:

        def request() -> asyncio.Task[Any]:
            return asyncio.create_task(
                open_meteo.series(
                    open_meteo.ARCHIVE_URL, {}, block="daily", variables=(), client=client
                )
            )

        held = [request() for _ in range(5)]
        await five_arrive()
        card = asyncio.create_task(climate.climate_card(LISBON, 5, client=client, cache=cache))
        # Cancelled only once all 30 wait their turn, however slowly the database counts them.
        async with asyncio.timeout(10):
            while len(open_meteo._QUEUES[client]._waiting) < 30:
                assert not card.done()
                await asyncio.sleep(0.005)
        card.cancel()
        with pytest.raises(asyncio.CancelledError):
            await card
        assert len(sent) == 5
        release.set()
        await asyncio.gather(*held)

        release.clear()
        again = [request() for _ in range(5)]
        async with asyncio.timeout(1):
            await five_arrive()
        release.set()
        await asyncio.gather(*again)

    costs = (await db_session.scalars(select(SourceCall.cost))).all()
    assert list(costs) == [210]


async def test_a_place_given_to_a_wait_just_cancelled_is_passed_on() -> None:
    """Working: one place, held. A wait is queued, the place is freed to it, and it is cancelled
    before it runs. The next request still gets the place.
    Source: `app.sources.open_meteo.Queue`'s docstring.
    """
    queue = open_meteo.Queue(1)
    release = asyncio.Event()

    async def hold() -> None:
        async with queue.place(first=False):
            await release.wait()

    holder = asyncio.create_task(hold())
    await asyncio.sleep(0)
    waiter = asyncio.create_task(hold())
    await asyncio.sleep(0)
    release.set()
    await asyncio.sleep(0)  # the holder leaves; the waiter has its place but has not run
    waiter.cancel()
    await asyncio.gather(holder, waiter, return_exceptions=True)
    assert waiter.cancelled()

    async with asyncio.timeout(1), queue.place(first=False):
        pass
