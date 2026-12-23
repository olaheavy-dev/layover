"""The average sea surface temperature of a month since late 2022, from Open-Meteo's Marine API
(https://open-meteo.com/en/docs/marine-weather-api). It is never called a climate average, and its
card names the months it used.

The series has values from 23 November 2022 (seen for Lisbon on 22 Dec 2026), so November starts
in 2023. The average is the mean of the daily means of the travel month in every year it has ended,
to the whole degree, half going away from zero (the owner's choice of 22 Dec 2026). The hourly
variable is asked for, as the documentation lists no daily one. A day counts with all 24 of its
hours (no published rule for hourly sea temperature was found), and a year by the World
Meteorological Organization's rule for a month (`app.sources.climate.month_is_complete`).

A year that does not count is left out, and the period names it ("February 2023 to February 2026,
without 2025"): the provider has no values from about 29 January to 11 February 2025. With fewer
than 3 years that count, the card is Not known (both are the owner's choice of 22 Dec 2026), and
is asked for again after 30 days. A request that fails is different: it gives no card at all.

`cell_selection=sea` takes a grid cell on the sea near the position. A position whose answer has
no value at all has no sea here (no card). Open-Meteo says the figures' accuracy at coasts is
limited, and a town some way inland may still get the sea nearby: when the cell is more than 15 km
from the position, the card says how far (the owner's choice of 22 Dec 2026). No position is put
on the card.

A value is Live when fetched and Cached when read from the store, which keeps a figure for 90
days and a Not known card for 30.
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError

from app.contract.common import GeoPoint, SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets.sea_conditions import SeaConditions
from app.explore.cache import NoSeaHere, SourceCache
from app.sources import open_meteo
from app.sources.climate import GAP_KEPT, month_is_complete, whole
from app.sources.errors import SourceFailed
from app.sources.facts_point import NO_POSITION, facts_point
from app.sources.osm_dining import distance_metres

SOURCE = "Open-Meteo Marine"
KEPT_FOR = timedelta(days=90)
_VARIABLE = "sea_surface_temperature"
# The first year with the whole of each month in the series: December from 2022, the rest 2023.
_FIRST_YEAR, _FIRST_MONTH = 2022, 12
_FAR_KM = 15
_HOURS = 24
MIN_YEARS = 3
NOT_ENOUGH_YEARS = f"Fewer than {MIN_YEARS} years of sea data for this month"


class SeaAnswer(BaseModel):
    """What is stored for one place and month: a card, or that there is no sea."""

    state: Literal["filled", "empty"]  # "filled" holds a card, a Not known one too
    sources: list[SourceLabel]
    found: SeaConditions | NoSeaHere


def sea_windows(month: int, today: date) -> list[tuple[date, date]]:
    """`month` in every year of the series in which it has ended before `today`."""
    first = _FIRST_YEAR if month >= _FIRST_MONTH else _FIRST_YEAR + 1
    months = [
        (date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1]))
        for year in range(first, today.year + 1)
    ]
    return [window for window in months if window[1] < today]


def _kept_for(stored: dict[str, Any]) -> timedelta:
    return GAP_KEPT if stored.get("found", {}).get("state") == "not_known" else KEPT_FOR


def _month_name(day: date) -> str:
    return f"{calendar.month_name[day.month]} {day.year}"


def _and(years: Sequence[int]) -> str:
    """ "2025", "2024 and 2025" or "2024, 2025 and 2026"."""
    words = [str(year) for year in years]
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def sea_average(
    days: Sequence[tuple[date, Decimal | Fraction]], month: int
) -> tuple[Decimal, str] | None:
    """The mean of the days in `month` and the months they cover, naming any year between the
    first and last that has no day; None with no day."""
    used = [(day, value) for day, value in days if day.month == month]
    if not used:
        return None
    # Exact fractions until the one rounding, so an exact half stays a half.
    mean = sum((Fraction(value) for _, value in used), Fraction()) / len(used)
    first, last = (_month_name(pick(day for day, _ in used)) for pick in (min, max))
    period = first if first == last else f"{first} to {last}"
    years = {day.year for day, _ in used}
    if left_out := [year for year in range(min(years), max(years)) if year not in years]:
        period += f", without {_and(left_out)}"
    return whole(mean), period


def far_km(km: float) -> int | None:
    """The whole kilometres to say on the card, or None when the sea is 15 km away or less."""
    if km <= _FAR_KM:
        return None
    return int(Decimal(km).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def query(position: GeoPoint, window: tuple[date, date]) -> dict[str, str]:
    return open_meteo.query(position, window, {"hourly": _VARIABLE, "cell_selection": "sea"})


async def daily_sea(
    position: GeoPoint, window: tuple[date, date], *, client: httpx.AsyncClient
) -> tuple[list[tuple[date, Fraction]], GeoPoint, bool]:
    """The mean of each day that has all 24 hours, the grid cell the answer is from, and whether
    any hour at all has a value."""
    found, answer = await open_meteo.series(
        open_meteo.MARINE_URL,
        query(position, window),
        block="hourly",
        variables=(_VARIABLE,),
        client=client,
        first=True,
    )
    first = window[0]
    expected = [
        f"{(first + timedelta(days=n)).isoformat()}T{hour:02d}:00"
        for n in range(open_meteo.days_in(window))
        for hour in range(_HOURS)
    ]
    if found["time"] != expected:
        raise SourceFailed("open-meteo answered other hours")
    try:
        grid = GeoPoint(lat=float(answer["latitude"]), lon=float(answer["longitude"]))
    except (KeyError, TypeError, ValueError, ValidationError):
        raise SourceFailed("open-meteo answered with no grid position") from None
    hours: dict[date, list[Decimal]] = {}
    for index, raw in enumerate(found[_VARIABLE]):
        value = open_meteo.number(raw)
        if value is not None:
            hours.setdefault(first + timedelta(days=index // _HOURS), []).append(value)
    days = [
        (day, sum(map(Fraction, values), Fraction()) / len(values))
        for day, values in hours.items()
        if len(values) == _HOURS
    ]
    return days, grid, bool(hours)


async def sea_card(
    place: TripPlace,
    month: int,
    today: date,
    *,
    client: httpx.AsyncClient,
    cache: SourceCache,
) -> SeaConditions | NoSeaHere | None:
    """The card for a trip in `month`, or that the place has no sea, stored once for the place
    and month. None: fetching it would pass one of Open-Meteo's limits."""
    position, measured_at = facts_point(place)
    if position is None:
        return SeaConditions(
            kind="sea_conditions",
            state="not_known",
            place=place.name,
            month=month,
            missing=NO_POSITION,
            sources=[SourceLabel(status="unavailable", source=SOURCE)],
        )
    asked = sea_windows(month, today)

    async def fetch() -> SeaAnswer:
        parts = await open_meteo.every(
            asked, lambda window: daily_sea(position, window, client=client)
        )
        if not any(any_value for _, _, any_value in parts):
            return SeaAnswer(state="empty", sources=[], found=NoSeaHere())
        full = [
            days
            for (_, last), (days, _, _) in zip(asked, parts, strict=True)
            if month_is_complete({day.day for day, _ in days}, last.day)
        ]
        label = open_meteo.live_label(SOURCE, datetime.now(UTC))
        average = sea_average([day for days in full for day in days], month)
        if len(full) < MIN_YEARS or average is None:
            gap = SeaConditions(
                kind="sea_conditions",
                state="not_known",
                place=place.name,
                month=month,
                missing=NOT_ENOUGH_YEARS,
                measured_at=measured_at,
                sources=[label],
            )
            return SeaAnswer(state="filled", sources=[label], found=gap)
        metres = max(distance_metres(position, grid) for _, grid, _ in parts)
        card = SeaConditions(
            kind="sea_conditions",
            state="filled",
            place=place.name,
            month=month,
            sea_temp_c=float(average[0]),
            averages_period=average[1],
            distance_km=far_km(metres / 1000),
            measured_at=measured_at,
            sources=[label],
        )
        return SeaAnswer(state="filled", sources=[label], found=card)

    answer = await cache.through(
        open_meteo.CACHE_SOURCE,
        f"sea:{place.id}:{position.lat},{position.lon}:{month}",
        SeaAnswer,
        fetch,
        cost=open_meteo.cost_of(asked),
        ttl=_kept_for,
        limits=open_meteo.LIMITS,
    )
    return None if answer is None else answer.found
