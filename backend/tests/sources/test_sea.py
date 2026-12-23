"""The average sea temperature since late 2022 (`app.sources.sea`), written before the code.

Expected failure before the module exists: every test fails at import (ModuleNotFoundError).

Open-Meteo's Marine API has sea surface temperature from 23 November 2022 (seen on
https://marine-api.open-meteo.com/v1/marine for Lisbon, 22 Dec 2026; the step 3 design says "late
2022"). The average is the mean of the days of the travel month in every year it has ended, to the
whole degree, half going away from zero (the owner's choice, 22 Dec 2026). November starts in 2023,
as November 2022 has only 8 days. A day counts with all 24 of its hours, so a gap never weighs a
day by the hours that happen to be there; no published rule for hourly sea temperature was found.
A year counts by the World Meteorological Organization's rule for a month (WMO-No. 1203, 4.4.1:
fewer than 11 days missing and fewer than 5 in a row). One that does not is left out, and the
period says so; at least 3 years must count, or the figure is Not known (the owner's choice,
22 Dec 2026). The provider has no values from about 29 January to 11 February 2025.

When the grid cell the answer comes from is more than 15 km from the position asked for, the card
says how far, in whole kilometres (the owner's choice, 22 Dec 2026). The distance is the great
circle on a sphere of radius 6,371 km, where 1 degree of latitude is 111.195 km.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.place import TripPlace
from app.contract.widgets.sea_conditions import SeaConditions
from app.explore.cache import NoSeaHere, SourceCache
from app.sources.sea import far_km, sea_average, sea_card, sea_windows
from tests.facts.places import LISBON, ROME, TENERIFE
from tests.sources.open_meteo_fake import OpenMeteo

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 22)


@pytest.fixture
def cache(db_session: AsyncSession) -> SourceCache:
    return SourceCache(
        async_sessionmaker(
            bind=db_session.bind,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
    )


def test_sea_period_names_its_first_and_last_month() -> None:
    """Working: 16 degrees on a day in May 2023 and 18 on a day in May 2026 average 17. The June
    day is not May's. The period runs from the first month used to the last, and names 2024 and
    2025, which have no day.
    Source: the step 3 design, 6b ("with the period on the card", read 22 Dec 2026), and the
    owner's choice of 22 Dec 2026 (register).
    """
    days = [
        (date(2026, 5, 1), Decimal(18)),
        (date(2023, 5, 1), Decimal(16)),
        (date(2025, 6, 1), Decimal(30)),
    ]

    assert sea_average(days, 5) == (Decimal(17), "May 2023 to May 2026, without 2024 and 2025")


@pytest.mark.parametrize(
    ("years", "period"),
    [
        ([2023, 2024, 2025], "May 2023 to May 2025"),
        ([2023, 2024, 2026], "May 2023 to May 2026, without 2025"),
        ([2023, 2027, 2028], "May 2023 to May 2028, without 2024, 2025 and 2026"),
    ],
)
def test_sea_period_names_the_years_left_out(years: list[int], period: str) -> None:
    """Working: one day in May of each listed year; the years between the first and last that
    are not listed are named.
    Source: the owner's choice of 22 Dec 2026 (register).
    """
    found = sea_average([(date(year, 5, 1), Decimal(17)) for year in years], 5)

    assert found == (Decimal(17), period)


def test_a_period_of_one_month_names_it_once() -> None:
    """Working: one day in May 2026 at 18 degrees is an average of 18 over May 2026 alone.
    Source: the step 3 design, 6b (read 22 Dec 2026).
    """
    assert sea_average([(date(2026, 5, 1), Decimal(18))], 5) == (Decimal(18), "May 2026")


def test_no_day_of_the_month_is_no_average() -> None:
    """Working: nothing to average, so no figure (never 0).
    Source: decision 0011 rule 4.
    """
    assert sea_average([(date(2026, 6, 1), Decimal(18))], 5) is None


@pytest.mark.parametrize(
    ("value", "shown"),
    [("16.4", 16), ("16.5", 17), ("16.6", 17), ("-1.4", -1), ("-1.5", -2), ("-1.6", -2)],
)
def test_a_half_rounds_up(value: str, shown: int) -> None:
    """Working: one day, so the average is its value; to the whole degree, half away from zero.
    Source: the step 3 wave 1 plan's half up, as Python's `ROUND_HALF_UP` (read 22 Dec 2026).
    """
    found = sea_average([(date(2026, 5, 1), Decimal(value))], 5)

    assert found is not None
    assert found[0] == Decimal(shown)


@pytest.mark.parametrize(
    ("month", "today", "years"),
    [
        (12, TODAY, [2022, 2023, 2024, 2025]),
        (11, TODAY, [2023, 2024, 2025, 2026]),
        (5, TODAY, [2023, 2024, 2025, 2026]),
        (5, date(2026, 5, 31), [2023, 2024, 2025]),
        (5, date(2026, 6, 1), [2023, 2024, 2025, 2026]),
    ],
)
def test_part_of_the_current_month_is_left_out(month: int, today: date, years: list[int]) -> None:
    """Working: the data starts on 23 November 2022, so December is the only month that starts in
    2022; November 2022 is not whole. A month counts once it has ended: on 22 Dec 2026, December
    2026 has not; on 31 May 2026, May 2026 has not; on 1 June it has.
    Source: the step 3 wave 1 plan, task 5, and the module's docstring (read 22 Dec 2026).
    """
    found = sea_windows(month, today)

    assert [first.year for first, _ in found] == years
    assert all((first.month, first.day, last.month) == (month, 1, month) for first, last in found)
    assert all((date.fromordinal(last.toordinal() + 1).month != month) for _, last in found)


async def test_the_card_has_the_average_its_period_and_a_label(cache: SourceCache) -> None:
    """Working: every hour of May 2023 and 2024 is 16 degrees, of 2025 and 2026 18: each year has
    31 days, so the mean is (16 + 16 + 18 + 18) / 4 = 17.
    Source: the step 3 design, 6b (read 22 Dec 2026).
    """
    provider = OpenMeteo(sea=lambda day: 16.0 if day.year <= 2024 else 18.0)

    async with provider.client() as client:
        card = await sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    assert not isinstance(card, NoSeaHere)
    assert card is not None
    assert (card.state, card.sea_temp_c, card.month) == ("filled", 17.0, 5)
    assert card.averages_period == "May 2023 to May 2026"
    assert (card.place, card.measured_at) == ("Lisbon", None)
    [label] = card.sources
    assert (label.status, label.source) == ("live", "Open-Meteo Marine")
    assert str(label.source_url) == "https://open-meteo.com/"
    assert len(provider.requests) == 4


async def test_an_islands_sea_is_its_towns(cache: SourceCache) -> None:
    """Working: Tenerife's figure is for Santa Cruz de Tenerife (28.4667, -16.25), and says so.
    Source: the step 3 design, 6a.7 (read 22 Dec 2026).
    """
    provider = OpenMeteo()

    async with provider.client() as client:
        card = await sea_card(TENERIFE, 5, TODAY, client=client, cache=cache)

    assert not isinstance(card, NoSeaHere)
    assert card is not None
    assert card.measured_at == "Santa Cruz de Tenerife"
    assert provider.requests[0].url.params["latitude"] == "28.4667"
    assert provider.requests[0].url.params["longitude"] == "-16.25"


async def test_an_inland_place_asks_once(cache: SourceCache) -> None:
    """Working: every hour is null, so there is no sea; the second ask reads the stored answer.
    4 Mays have ended (2023 to 2026), so 4 requests in all.
    Source: the step 3 wave 1 plan, task 5 (read 22 Dec 2026).
    """
    provider = OpenMeteo(sea=lambda day: None)

    async with provider.client() as client:
        first = await sea_card(LISBON, 5, TODAY, client=client, cache=cache)
        again = await sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    assert isinstance(first, NoSeaHere)
    assert isinstance(again, NoSeaHere)
    assert len(provider.requests) == 4


def _february_gap(day: date) -> float | None:
    """The provider's 2025 gap: no value from 29 January to 11 February 2025."""
    if date(2025, 1, 29) <= day <= date(2025, 2, 11):
        return None
    return {2023: 14.0, 2024: 15.0, 2025: 30.0, 2026: 16.0}[day.year]


async def _card(
    cache: SourceCache, provider: OpenMeteo, month: int = 5
) -> SeaConditions | NoSeaHere | None:
    async with provider.client() as client:
        return await sea_card(LISBON, month, TODAY, client=client, cache=cache)


def _figures(card: SeaConditions | NoSeaHere | None) -> tuple[str, float | None, str | None]:
    assert isinstance(card, SeaConditions)
    return card.state, card.sea_temp_c, card.averages_period


async def test_february_leaves_out_2025_and_says_so(cache: SourceCache) -> None:
    """Working: February 2025 has no values from 1 to 11 February, 11 days in a row, so it is left
    out, although its other 17 days are 30 degrees. The rest: 2023 is 28 days of 14, 2024 (a
    leap year) 29 of 15, 2026 28 of 16: (392 + 435 + 448) / 85 = 1275 / 85 = 15. With 2025 in,
    it would be (1275 + 510) / 102 = 17.5, so 18.
    Source: the gap seen at 8 places on 22 Dec 2026 and recorded for Lisbon
    (tests/recorded/open_meteo/sea_lisbon_february_2025.json); WMO-No. 1203, 4.4.1.
    """
    card = await _card(cache, OpenMeteo(sea=_february_gap), month=2)

    assert _figures(card) == ("filled", 15.0, "February 2023 to February 2026, without 2025")


@pytest.mark.parametrize("days", [3, 4])
async def test_january_2025_still_counts(cache: SourceCache, days: int) -> None:
    """Working: January 2025 misses its last 3 or 4 days, fewer than 5 in a row, so it counts
    and the period leaves nothing out. 2025 is 17 like the others.
    Source: WMO-No. 1203, 4.4.1 (read 22 Dec 2026).
    """
    provider = OpenMeteo(sea=lambda day: None if day.year == 2025 and day.day > 31 - days else 17.0)

    card = await _card(cache, provider, month=1)

    assert _figures(card) == ("filled", 17.0, "January 2023 to January 2026")


@pytest.mark.parametrize(
    ("gone", "period"),
    [
        (2023, "May 2024 to May 2026"),
        (2024, "May 2023 to May 2026, without 2024"),
        (2026, "May 2023 to May 2025"),
    ],
)
async def test_one_year_with_no_values_is_left_out(
    cache: SourceCache, gone: int, period: str
) -> None:
    """Working: of May 2023 to 2026 one year is all null, which leaves exactly 3 full years. A
    left-out first or last year moves that end of the period.
    Source: the owner's choice of 22 Dec 2026 (register).
    """
    card = await _card(cache, OpenMeteo(sea=lambda day: None if day.year == gone else 17.0))

    assert _figures(card) == ("filled", 17.0, period)


@pytest.mark.parametrize("full", [[2023, 2024], [2026], []])
async def test_fewer_than_three_full_years_is_not_known(
    cache: SourceCache, full: list[int]
) -> None:
    """Working: only the listed years have every day; the others have only 1 May, so there is
    sea here but under 3 full years.
    Source: the owner's choice of 22 Dec 2026 (register).
    """
    provider = OpenMeteo(sea=lambda day: 17.0 if day.year in full or day.day == 1 else None)

    card = await _card(cache, provider)

    assert isinstance(card, SeaConditions)
    assert (card.state, card.sea_temp_c, card.averages_period) == ("not_known", None, None)
    assert card.missing == "Fewer than 3 years of sea data for this month"


@pytest.mark.parametrize(
    ("missing", "counts"),
    [
        (range(1, 21, 2), True),  # 10 days, none next to another
        (range(1, 23, 2), False),  # 11 days
        (range(10, 14), True),  # 4 in a row
        (range(10, 15), False),  # 5 in a row
        (range(2, 32), False),  # one day left
    ],
)
async def test_a_partly_filled_year_counts_only_when_it_is_whole_enough(
    cache: SourceCache, missing: range, counts: bool
) -> None:
    """Working: May 2024 has no values on the listed days; 2023, 2025 and 2026 are whole. With
    fewer than 11 days missing and fewer than 5 in a row the year counts; otherwise it is left
    out and the period says so. Every value is 17.
    Source: WMO-No. 1203, 4.4.1 (read 22 Dec 2026).
    """
    provider = OpenMeteo(sea=lambda day: None if day.year == 2024 and day.day in missing else 17.0)

    card = await _card(cache, provider)

    without = "" if counts else ", without 2024"
    assert _figures(card) == ("filled", 17.0, f"May 2023 to May 2026{without}")


async def test_a_day_without_all_24_hours_is_missing(cache: SourceCache) -> None:
    """Working: the last hour of 1 to 9 May is missing in each year, and the values on those days
    are 40. Those days are left out (9 missing in a row is 5 or more), so no year is full.
    Source: the module's docstring and WMO-No. 1203, 4.4.1 (read 22 Dec 2026).
    """
    provider = OpenMeteo(no_hour=lambda day, hour: day.day <= 9 and hour == 23)

    card = await _card(cache, provider)

    assert isinstance(card, SeaConditions)
    assert (card.state, card.sea_temp_c) == ("not_known", None)


async def test_a_day_without_all_24_hours_is_left_out_of_the_mean(cache: SourceCache) -> None:
    """Working: 1 May of each year lacks one hour and is 48 degrees; every other day is 16. With
    that day left out the mean is 16; counted, it would be (30 x 16 + 48) / 31 = 17.03, so 17.
    Source: the module's docstring (read 22 Dec 2026).
    """
    provider = OpenMeteo(
        sea=lambda day: 48.0 if day.day == 1 else 16.0,
        no_hour=lambda day, hour: day.day == 1 and hour == 0,
    )

    async with provider.client() as client:
        card = await sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    assert not isinstance(card, NoSeaHere)
    assert card is not None
    assert card.sea_temp_c == 16.0


@pytest.mark.parametrize(
    ("km", "shown"),
    [(0.0, None), (14.49, None), (15.0, None), (15.000001, 15), (15.5, 16), (21.9, 22)],
)
def test_how_far_is_said_only_over_15_km(km: float, shown: int | None) -> None:
    """Working: 15 km or less says nothing; over it, the whole kilometres, half away from zero:
    15.000001 is 15, 15.5 is 16, 21.9 is 22.
    Source: the owner's choice, 22 Dec 2026 (register).
    """
    assert far_km(km) == shown


@pytest.mark.parametrize(
    ("place", "grid", "shown"),
    [
        # Rome (41.8931, 12.4828): 0.184764 degrees south = 20.545 km; 0.024457 degrees west
        # x cos 41.8007 = 2.027 km; square root of (20.545 squared + 2.027 squared) = 20.64 km.
        (ROME, (41.708336, 12.4583435), 21),
        # Lisbon (38.708, -9.139): 0.000336 degrees = 0.037 km north; 0.069328 degrees west
        # x cos 38.7082 = 6.016 km.
        (LISBON, (38.708336, -9.208328), None),
        # Due north of Lisbon: 0.1348 degrees x 111.195 = 14.99 km, and 0.1350 is 15.01 km.
        (LISBON, (38.8428, -9.139), None),
        (LISBON, (38.8430, -9.139), 15),
    ],
)
async def test_the_card_says_how_far_the_sea_reading_is(
    cache: SourceCache, place: TripPlace, grid: tuple[float, float], shown: int | None
) -> None:
    """Working: beside each case; the grid positions for Rome and Lisbon are the ones Open-Meteo
    returned on 22 Dec 2026, the places' positions are Layover's place list's.
    Source: the module's docstring (read 22 Dec 2026).
    """
    async with OpenMeteo(grid=grid).client() as client:
        card = await sea_card(place, 5, TODAY, client=client, cache=cache)

    assert not isinstance(card, NoSeaHere)
    assert card is not None
    assert card.distance_km == shown
    assert str(grid[0]) not in card.model_dump_json()


async def test_a_stored_card_reads_as_cached(cache: SourceCache) -> None:
    """Working: the second ask sends nothing and its label says Cached, with the first capture
    time.
    Source: decision 0011 rule 2.
    """
    provider = OpenMeteo()

    async with provider.client() as client:
        first = await sea_card(LISBON, 5, TODAY, client=client, cache=cache)
        again = await sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    assert not isinstance(first, NoSeaHere)
    assert not isinstance(again, NoSeaHere)
    assert first is not None
    assert again is not None
    assert len(provider.requests) == 4
    assert [(s.status, s.captured_at) for s in again.sources] == [
        ("cached", first.sources[0].captured_at)
    ]


async def test_an_exact_half_from_the_hourly_values_goes_up(cache: SourceCache) -> None:
    """Working: Novembers 2023 to 2025 are 90 days. The first 45 have 23 hours at 16 and one at
    17, a daily mean of 16 + 1/24; the other 45 have one at 16 and 23 at 17, 16 + 23/24. The mean
    is 16 + (45 x 1 + 45 x 23) / (24 x 90) = 16 + 1,080 / 2,160 = 16.5 exactly, shown as 17.
    Rounding each daily mean first gives a little under 16.5, and 16.
    Source: the owner's choice of 22 Dec 2026 (half goes away from zero, register).
    """

    def hour_value(day: date, hour: int) -> float:
        first_45 = day.year == 2023 or (day.year == 2024 and day.day <= 15)
        if first_45:
            return 17.0 if hour == 0 else 16.0
        return 16.0 if hour == 0 else 17.0

    provider = OpenMeteo(sea_hour=hour_value)
    async with provider.client() as client:
        card = await sea_card(LISBON, 11, date(2026, 11, 5), client=client, cache=cache)

    assert isinstance(card, SeaConditions)
    assert card.sea_temp_c == 17
    assert card.averages_period == "November 2023 to November 2025"
