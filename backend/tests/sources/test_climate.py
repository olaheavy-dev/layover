"""Typical weather for 1991 to 2020 (`app.sources.climate`), written before the code.

Expected failure before the module exists: every test fails at import (ModuleNotFoundError).

The rules, from the World Meteorological Organization's "Guidelines on the Calculation of Climate
Normals", 2017 edition, WMO-No. 1203
(https://www.ncei.noaa.gov/data/normals-old/WMO/, read 22 Dec 2026):

- a rainy day has 1 mm or more (table 1, "Number of days with precipitation >= 1 mm");
- a month of one year counts only with fewer than 11 days missing and fewer than 5 missing in a
  row (4.4.1);
- an average needs the month in at least 80% of the years, 24 of 30 (4.4.2);
- days with rain are averaged as a share of the days observed, then multiplied by the days in the
  month, February by 28.25 (4.3.1 and 4.3.2).

Rounding is to the whole number, half going away from zero (`ROUND_HALF_UP`), as the step 3 wave 1
plan says ("test_a_half_rounds_up").
"""

from __future__ import annotations

import calendar
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.sources.climate import DailyWeather, monthly_averages, windows

YEARS = range(1991, 2021)
Values = tuple[str | None, str | None, str | None]


def number(text: str | None) -> Decimal | None:
    return None if text is None else Decimal(text)


def months_of(
    month: int, values: Callable[[int, int], Values], years: range = YEARS
) -> list[DailyWeather]:
    """Every day of `month` in each of `years`; `values(year, day)` gives high, low and rain."""
    found = []
    for year in years:
        for day in range(1, calendar.monthrange(year, month)[1] + 1):
            high, low, rain = values(year, day)
            found.append(DailyWeather(date(year, month, day), *map(number, (high, low, rain))))
    return found


def one(days: list[DailyWeather], month: int = 5) -> tuple[float | None, float | None, int | None]:
    [found] = monthly_averages(days, [month])
    assert found.month == month
    return found.high_c, found.low_c, found.rainy_days


def test_a_hand_worked_month_gives_its_high_low_and_rainy_days() -> None:
    """Working: every May has 31 days. Days 1 to 10 are 20 and 12 degrees, days 11 to 31 are 23
    and 15. High: (10 x 20 + 21 x 23) / 31 = 683 / 31 = 22.03, so 22. Low: (10 x 12 + 21 x 15) /
    31 = 435 / 31 = 14.03, so 14. Rain: days 1 to 5 have exactly 1.0 mm (rainy), days 6 to 10
    have 0.9 mm (not), the rest none: 5 of 31 days, x 31 = 5. All 30 years are the same.
    Source: WMO-No. 1203, as in the module's docstring (read 22 Dec 2026).
    """

    def values(year: int, day: int) -> Values:
        high, low = ("20", "12") if day <= 10 else ("23", "15")
        return high, low, "1.0" if day <= 5 else "0.9" if day <= 10 else "0"

    assert one(months_of(5, values)) == (22.0, 14.0, 5)


@pytest.mark.parametrize("month", range(1, 13))
def test_the_windows_hold_each_month_once_for_each_year_from_1991_to_2020(month: int) -> None:
    """Working: the travel month and the months either side, each 30 times (1991 to 2020), no day
    asked twice and none outside those years.
    Source: the step 3 design, 6b ("averages for 1991 to 2020, for the travel month and the
    months either side", read 22 Dec 2026).
    """
    asked = [
        first + timedelta(days=n)
        for first, last in windows(month)
        for n in range((last - first).days + 1)
    ]
    wanted = {(month - 2) % 12 + 1, month, month % 12 + 1}

    assert len(asked) == len(set(asked))
    assert {(day.year, day.month) for day in asked} == {(y, m) for y in YEARS for m in wanted}
    assert len(asked) == sum(calendar.monthrange(y, m)[1] for y in YEARS for m in wanted)


def test_january_averages_december_1991_to_2020_too() -> None:
    """A January trip shows December, January and February, each from its own 30 years.

    Working: each day's high is its year - 1990, so 1 for 1991 up to 30 for 2020. Each month's
    average over exactly those years is (1 + 30) / 2 = 15.5, which rounds up to 16. A December
    taken from 1990 to 2019 would give 14.5, so 15; a January from 1992 to 2021, 17.
    Source: the step 3 wave 1 plan, "Review Focus" 4 (read 22 Dec 2026).
    """
    days = [
        DailyWeather(day, Decimal(day.year - 1990), Decimal(0), Decimal(0))
        for first, last in windows(1)
        for day in (first + timedelta(days=n) for n in range((last - first).days + 1))
    ]

    found = monthly_averages(days, [12, 1, 2])

    assert [(m.month, m.high_c) for m in found] == [(12, 16.0), (1, 16.0), (2, 16.0)]


def test_a_missing_day_is_left_out_never_zero() -> None:
    """Working: each May, day 7 has no values and the 30 others are 20 and 10 degrees with 2 mm.
    Left out, the averages are 20 and 10, and rain fell on 30 of 30 observed days, x 31 = 31.
    Counted as zero they would be 600 / 31 = 19.35, 9.68 and 30 days.
    Source: WMO-No. 1203, 4.3.1 (d), and decision 0011 rule 4 (read 22 Dec 2026).
    """

    def values(year: int, day: int) -> Values:
        return (None, None, None) if day == 7 else ("20", "10", "2")

    assert one(months_of(5, values)) == (20.0, 10.0, 31)


@pytest.mark.parametrize(("years", "expected"), [(23, (None, None, None)), (24, (20.0, 10.0, 0))])
def test_a_month_with_too_few_years_is_not_known(
    years: int, expected: tuple[float | None, float | None, int | None]
) -> None:
    """Working: 80% of 30 years is 24, so 23 Mays give nothing and 24 give the average.
    Source: WMO-No. 1203, 4.4.2 (read 22 Dec 2026).
    """
    days = months_of(5, lambda year, day: ("20", "10", "0"), range(1991, 1991 + years))

    assert one(days) == expected


@pytest.mark.parametrize(
    ("missing", "counts"),
    [
        (range(1, 21, 2), True),  # 10 days, none next to another
        (range(1, 23, 2), False),  # 11 days
        (range(10, 14), True),  # 4 in a row
        (range(10, 15), False),  # 5 in a row
    ],
)
def test_a_year_missing_too_many_days_of_the_month_does_not_count(
    missing: range, counts: bool
) -> None:
    """Working: 23 whole Mays, and one more with the listed days missing. If that one counts
    there are 24 years, which is enough; if not there are 23, which is not.
    Source: WMO-No. 1203, 4.4.1 (11 or more days, or 5 or more in a row) and 4.4.2 (read 22 Dec
    2026).
    """

    def values(year: int, day: int) -> Values:
        return (None, None, None) if year == 2014 and day in missing else ("20", "10", "0")

    days = months_of(5, values, range(1991, 2015))

    assert one(days) == ((20.0, 10.0, 0) if counts else (None, None, None))


def test_a_day_that_was_not_sent_counts_as_missing() -> None:
    """Working: 23 whole Mays and one with only its first 3 days sent, so 28 days of it are
    missing and it does not count: 23 years, too few.
    Source: WMO-No. 1203, 4.4.1 and 4.4.2 (read 22 Dec 2026).
    """
    days = months_of(5, lambda year, day: ("20", "10", "0"), range(1991, 2014))
    days += [
        DailyWeather(date(2014, 5, d), Decimal(20), Decimal(10), Decimal(0)) for d in (1, 2, 3)
    ]

    assert one(days) == (None, None, None)


@pytest.mark.parametrize(
    ("value", "shown"),
    [("22.4", 22), ("22.5", 23), ("22.6", 23), ("-2.4", -2), ("-2.5", -3), ("-2.6", -3)],
)
def test_a_half_rounds_up(value: str, shown: int) -> None:
    """Working: every day of every May has the value, so the average is the value. To the whole
    degree with a half going away from zero: 22.4 to 22, 22.5 to 23, 22.6 to 23, -2.4 to -2,
    -2.5 to -3, -2.6 to -3.
    Source: the step 3 wave 1 plan's half up, as Python's `ROUND_HALF_UP`
    (https://docs.python.org/3/library/decimal.html#rounding-modes, read 22 Dec 2026).
    """
    days = months_of(5, lambda year, day: (value, value, "0"))

    assert one(days) == (shown, shown, 0)


def test_a_value_just_below_zero_is_shown_as_zero_not_minus_zero() -> None:
    """Working: -0.4 rounds to 0, written "0.0" and never "-0.0".
    Source: as `test_a_half_rounds_up` (read 22 Dec 2026).
    """
    high, _, _ = one(months_of(5, lambda year, day: ("-0.4", "-0.4", "0")))

    assert str(high) == "0.0"


def test_half_a_rainy_day_rounds_up() -> None:
    """Working: 15 Mays with 4 rainy days and 15 with 5: the shares average 4.5 / 31, x 31 = 4.5,
    which rounds up to 5.
    Source: WMO-No. 1203, 4.3.2 (c), read 22 Dec 2026.
    """

    def values(year: int, day: int) -> Values:
        return "20", "10", "3" if day <= (4 if year <= 2005 else 5) else "0"

    assert one(months_of(5, values))[2] == 5


def test_rainy_days_in_february_are_of_28_25_days() -> None:
    """Working: it rains every day of every February, a share of 1, x 28.25 = 28.25, so 28.
    (By 29 days it would be 29.)
    Source: WMO-No. 1203, 4.3.2 (c), "February values should be multiplied by 28.25 days" (read
    22 Dec 2026).
    """
    days = months_of(2, lambda year, day: ("10", "5", "4"))

    assert one(days, 2)[2] == 28
