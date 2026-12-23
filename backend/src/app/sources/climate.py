"""Typical monthly weather for 1991 to 2020, from Open-Meteo's Historical Weather API
(https://open-meteo.com/en/docs/historical-weather-api), model ERA5-Seamless, which combines the
ERA5 and ERA5-Land reanalyses: the page advises these for long periods, not the default mix, which
includes a weather model that changes with its upgrades.

The averages follow the World Meteorological Organization's "Guidelines on the Calculation of
Climate Normals" (WMO-No. 1203, 2017, read 22 Dec 2026;
https://www.ncei.noaa.gov/data/normals-old/WMO/): a rainy day has 1 mm or more (table 1); a month
of one year counts with fewer than 11 days missing and fewer than 5 in a row (4.4.1); an average
needs the month in 24 of the 30 years (4.4.2); rainy days are averaged as a share of the days
observed, times the days in the month, February 28.25 (4.3). Temperatures and rainy days are
shown as whole numbers, half going away from zero, rounded once at the end. The WMO guide (4.7)
says that rounding ties away from zero is not appropriate, as it leans one way; Layover departs
from it by the owner's choice of 22 Dec 2026 (docs/decisions/README.md).

A value is Live when fetched and Cached when read from the store, which keeps a whole card for
ever and one with a gap for 30 days.
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from app.contract.common import GeoPoint, SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets.climate_chart import ClimateChart, ClimateMonth
from app.explore.cache import SourceCache
from app.sources import open_meteo
from app.sources.errors import SourceFailed
from app.sources.facts_point import NO_POSITION, facts_point

SOURCE = "Open-Meteo Historical"
FIRST_YEAR, LAST_YEAR = 1991, 2020
PERIOD = f"{FIRST_YEAR}-{LAST_YEAR}"
NOT_ENOUGH_YEARS = "Not enough years of weather data for this place"
# How long a card with a gap is kept, in the store and on a trip, before it is asked for again:
# one place and month then costs its calls at most once in this time, however many ask.
GAP_KEPT = timedelta(days=30)
MIN_YEARS = 24
RAINY_MM = Decimal(1)
_FEBRUARY_DAYS = Fraction(113, 4)  # 28.25
_VARIABLES = ("temperature_2m_max", "temperature_2m_min", "precipitation_sum")


@dataclass(frozen=True)
class DailyWeather:
    day: date
    high_c: Decimal | None
    low_c: Decimal | None
    precipitation_mm: Decimal | None


class ClimateAnswer(BaseModel):
    """What is stored for one place and month."""

    state: Literal["filled"] = "filled"  # every answer here is stored
    sources: list[SourceLabel]
    card: ClimateChart


def _kept_for(stored: dict[str, Any]) -> timedelta | None:
    return None if stored.get("card", {}).get("state") == "filled" else GAP_KEPT


def _either_side(month: int) -> tuple[int, int, int]:
    return (month - 2) % 12 + 1, month, month % 12 + 1


def windows(month: int) -> list[tuple[date, date]]:
    """The date ranges to ask for: `month` and the months either side in each year from 1991 to
    2020, as runs of whole months. A December or January trip crosses the new year, and each
    month still gets its own 30 years."""
    wanted = _either_side(month)
    months = [
        (year, m) for year in range(FIRST_YEAR, LAST_YEAR + 1) for m in range(1, 13) if m in wanted
    ]
    runs: list[tuple[date, date]] = []
    for year, m in months:
        first = date(year, m, 1)
        last = date(year, m, calendar.monthrange(year, m)[1])
        if runs and runs[-1][1] + timedelta(days=1) == first:
            runs[-1] = (runs[-1][0], last)
        else:
            runs.append((first, last))
    return runs


def month_is_complete(found: set[int], length: int) -> bool:
    """WMO-No. 1203, 4.4.1: not 11 or more days missing, nor 5 or more in a row."""
    in_a_row = longest = missing = 0
    for day in range(1, length + 1):
        in_a_row = 0 if day in found else in_a_row + 1
        missing += day not in found
        longest = max(longest, in_a_row)
    return missing < 11 and longest < 5


def _monthly_values(days: Sequence[DailyWeather], month: int, field: str) -> list[list[Decimal]]:
    """The observed values of `field` in `month`, one list for each year that counts."""
    years: dict[int, dict[int, Decimal]] = {}
    for entry in days:
        value: Decimal | None = getattr(entry, field)
        wanted = entry.day.month == month and FIRST_YEAR <= entry.day.year <= LAST_YEAR
        if wanted and value is not None:
            years.setdefault(entry.day.year, {})[entry.day.day] = value
    return [
        list(values.values())
        for year, values in years.items()
        if month_is_complete(set(values), calendar.monthrange(year, month)[1])
    ]


def whole(value: Fraction) -> Decimal:
    """`value` to the whole number, half going away from zero: the one rounding of an average."""
    exact = Decimal(value.numerator) / Decimal(value.denominator)
    # `+ 0` so a value just below zero is 0, not -0.
    return exact.quantize(Decimal(1), rounding=ROUND_HALF_UP) + 0


def _mean(values: Sequence[Fraction]) -> Fraction:
    return sum(values, Fraction()) / len(values)


def _temperature(days: Sequence[DailyWeather], month: int, field: str) -> float | None:
    years = _monthly_values(days, month, field)
    if len(years) < MIN_YEARS:
        return None
    return float(whole(_mean([_mean([Fraction(v) for v in year]) for year in years])))


def _rainy_days(days: Sequence[DailyWeather], month: int) -> int | None:
    years = _monthly_values(days, month, "precipitation_mm")
    if len(years) < MIN_YEARS:
        return None
    share = _mean([Fraction(sum(v >= RAINY_MM for v in year), len(year)) for year in years])
    length = _FEBRUARY_DAYS if month == 2 else Fraction(calendar.monthrange(2001, month)[1])
    return int(whole(share * length))


def monthly_averages(days: Sequence[DailyWeather], months: Sequence[int]) -> list[ClimateMonth]:
    """The averages for each of `months`, in that order. None: not enough years (never 0)."""
    return [
        ClimateMonth(
            month=month,
            high_c=_temperature(days, month, "high_c"),
            low_c=_temperature(days, month, "low_c"),
            rainy_days=_rainy_days(days, month),
        )
        for month in months
    ]


def query(position: GeoPoint, window: tuple[date, date]) -> dict[str, str]:
    """`timezone=auto`: each day is the place's own day."""
    return open_meteo.query(
        position,
        window,
        {"daily": ",".join(_VARIABLES), "models": "era5_seamless", "timezone": "auto"},
    )


async def daily_weather(
    position: GeoPoint, window: tuple[date, date], *, client: httpx.AsyncClient
) -> list[DailyWeather]:
    found, _ = await open_meteo.series(
        open_meteo.ARCHIVE_URL,
        query(position, window),
        block="daily",
        variables=_VARIABLES,
        client=client,
    )
    first = window[0]
    expected = [(first + timedelta(days=n)).isoformat() for n in range(open_meteo.days_in(window))]
    if found["time"] != expected:
        raise SourceFailed("open-meteo answered other days")
    return [
        DailyWeather(first + timedelta(days=n), *map(open_meteo.number, values))
        for n, values in enumerate(zip(*(found[name] for name in _VARIABLES), strict=True))
    ]


async def climate_card(
    place: TripPlace, month: int, *, client: httpx.AsyncClient, cache: SourceCache
) -> ClimateChart | None:
    """The card for a trip in `month`, stored once for the place and month. None: fetching it
    would pass one of Open-Meteo's limits."""
    position, measured_at = facts_point(place)
    if position is None:
        return ClimateChart(
            kind="climate_chart",
            state="not_known",
            place=place.name,
            highlight_month=month,
            missing=NO_POSITION,
            sources=[SourceLabel(status="unavailable", source=SOURCE)],
        )
    asked = windows(month)

    async def fetch() -> ClimateAnswer:
        parts = await open_meteo.every(
            asked, lambda window: daily_weather(position, window, client=client)
        )
        months = monthly_averages([day for part in parts for day in part], _either_side(month))
        complete = all(None not in (m.high_c, m.low_c, m.rainy_days) for m in months)
        empty = all((m.high_c, m.low_c, m.rainy_days) == (None, None, None) for m in months)
        card = ClimateChart(
            kind="climate_chart",
            state="filled" if complete else "not_known",
            place=place.name,
            highlight_month=month,
            averages_period=PERIOD,
            months=[] if empty else months,
            measured_at=measured_at,
            missing=None if complete else NOT_ENOUGH_YEARS,
            sources=[open_meteo.live_label(SOURCE, datetime.now(UTC))],
        )
        return ClimateAnswer(sources=card.sources, card=card)

    answer = await cache.through(
        open_meteo.CACHE_SOURCE,
        f"climate:{place.id}:{position.lat},{position.lon}:{month}",
        ClimateAnswer,
        fetch,
        cost=open_meteo.cost_of(asked),
        ttl=_kept_for,
        limits=open_meteo.LIMITS,
    )
    return None if answer is None else answer.card
