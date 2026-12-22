"""The average sea temperature since late 2022 (`app.sources.sea`), written before the code.

Expected failure before the module exists: every test fails at import (ModuleNotFoundError).

Open-Meteo's Marine API has sea surface temperature from 23 November 2022 (seen on
https://marine-api.open-meteo.com/v1/marine for Lisbon, 22 Dec 2026; the step 3 design says "late
2022"). The average is the mean of the days of the travel month in every year it has ended, to the
whole degree, half going away from zero (the wave 1 plan's half up).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.explore.cache import NoSeaHere, SourceCache
from app.sources.errors import SourceFailed
from app.sources.sea import sea_average, sea_card, sea_windows
from tests.facts.places import LISBON, TENERIFE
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
    day is not May's. The period runs from the first month used to the last.
    Source: the step 3 design, 6b ("with the period on the card", read 22 Dec 2026).
    """
    days = [
        (date(2026, 5, 1), Decimal(18)),
        (date(2023, 5, 1), Decimal(16)),
        (date(2025, 6, 1), Decimal(30)),
    ]

    assert sea_average(days, 5) == (Decimal(17), "May 2023 to May 2026")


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
        (11, TODAY, [2022, 2023, 2024, 2025, 2026]),
        (5, TODAY, [2023, 2024, 2025, 2026]),
        (5, date(2026, 5, 31), [2023, 2024, 2025]),
        (5, date(2026, 6, 1), [2023, 2024, 2025, 2026]),
    ],
)
def test_part_of_the_current_month_is_left_out(month: int, today: date, years: list[int]) -> None:
    """Working: the data starts in November 2022, so November and December start in 2022 and the
    other months in 2023. A month counts once it has ended: on 22 Dec 2026, December 2026 has
    not; on 31 May 2026, May 2026 has not; on 1 June it has.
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


@pytest.mark.parametrize(
    "sea",
    [
        lambda day: None if day.year == 2024 else 17.0,
        lambda day: None if day.year == 2026 else 17.0,
    ],
)
async def test_a_year_with_no_values_among_others_is_a_failure(
    cache: SourceCache, sea: Callable[[date], float | None]
) -> None:
    """Working: 2024 (or 2026, the latest) comes back all null while other years do not. An
    average of the rest would be of fewer years, so nothing is shown.
    Source: decision 0011 rule 4.
    """
    async with OpenMeteo(sea=sea).client() as client:
        with pytest.raises(SourceFailed):
            await sea_card(LISBON, 5, TODAY, client=client, cache=cache)


async def test_years_before_the_series_starts_are_no_failure(cache: SourceCache) -> None:
    """Working: null in 2023 and values from 2024 on: the average is of 2024 to 2026, and the
    period says so. (The provider's series may start later than it did when this was written.)
    Source: decision 0011 rule 4: the card names the months it used.
    """
    provider = OpenMeteo(sea=lambda day: None if day.year == 2023 else 17.0)

    async with provider.client() as client:
        card = await sea_card(LISBON, 5, TODAY, client=client, cache=cache)

    assert not isinstance(card, NoSeaHere)
    assert card is not None
    assert card.averages_period == "May 2024 to May 2026"
