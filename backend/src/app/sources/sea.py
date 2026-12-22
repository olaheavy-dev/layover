"""The average sea surface temperature of a month since late 2022, from Open-Meteo's Marine API
(https://open-meteo.com/en/docs/marine-weather-api). It is never called a climate average, and its
card names the months it used.

The series has values from 23 November 2022 (seen for Lisbon on 22 Dec 2026). The average is the
mean of the daily means of the travel month in every year it has ended, to the whole degree, half
going away from zero (the step 3 plan's half up). The hourly variable is asked for, as the
documentation lists no daily one.

`cell_selection=sea` takes a grid cell on the sea near the position. A position whose answer has
no value at all has no sea here (no card). Open-Meteo says the figures' accuracy at coasts is
limited, and a town some way inland may still get the sea nearby.

A value is Live when fetched and Cached when read from the store, which keeps it for 90 days.
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

import httpx
from pydantic import BaseModel

from app.contract.common import GeoPoint, SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets.sea_conditions import SeaConditions
from app.explore.cache import NoSeaHere, SourceCache
from app.sources import open_meteo
from app.sources.errors import SourceFailed
from app.sources.facts_point import NO_POSITION, facts_point

SOURCE = "Open-Meteo Marine"
KEPT_FOR = timedelta(days=90)
_VARIABLE = "sea_surface_temperature"
# The first year with each month in the series: November and December from 2022, the rest 2023.
_FIRST_YEAR, _FIRST_MONTH = 2022, 11


class SeaAnswer(BaseModel):
    """What is stored for one place and month: a card, or that there is no sea."""

    state: Literal["filled", "empty"]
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


def _month_name(day: date) -> str:
    return f"{calendar.month_name[day.month]} {day.year}"


def sea_average(days: Sequence[tuple[date, Decimal]], month: int) -> tuple[Decimal, str] | None:
    """The mean of the days in `month` and the months they cover, or None with no day."""
    used = [(day, value) for day, value in days if day.month == month]
    if not used:
        return None
    mean = sum((value for _, value in used), Decimal()) / len(used)
    first, last = (_month_name(pick(day for day, _ in used)) for pick in (min, max))
    period = first if first == last else f"{first} to {last}"
    # `+ 0` so a value just below zero is 0, not -0.
    return mean.quantize(Decimal(1), rounding=ROUND_HALF_UP) + 0, period


def query(position: GeoPoint, window: tuple[date, date]) -> dict[str, str]:
    return open_meteo.query(position, window, {"hourly": _VARIABLE, "cell_selection": "sea"})


async def daily_sea(
    position: GeoPoint, window: tuple[date, date], *, client: httpx.AsyncClient
) -> list[tuple[date, Decimal]]:
    """Each day's mean of the hours that have a value; a day with none is left out."""
    found = await open_meteo.series(
        open_meteo.MARINE_URL,
        query(position, window),
        block="hourly",
        variables=(_VARIABLE,),
        client=client,
    )
    first = window[0]
    expected = [
        f"{(first + timedelta(days=n)).isoformat()}T{hour:02d}:00"
        for n in range(open_meteo.days_in(window))
        for hour in range(24)
    ]
    if found["time"] != expected:
        raise SourceFailed("open-meteo answered other hours")
    hours: dict[date, list[Decimal]] = {}
    for index, raw in enumerate(found[_VARIABLE]):
        value = open_meteo.number(raw)
        if value is not None:
            hours.setdefault(first + timedelta(days=index // 24), []).append(value)
    return [(day, sum(values, Decimal()) / len(values)) for day, values in hours.items()]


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
        with_values = [bool(part) for part in parts]
        if not any(with_values):
            return SeaAnswer(state="empty", sources=[], found=NoSeaHere())
        # Empty years before the series starts are named by the period; one after it is a gap.
        if not all(with_values[with_values.index(True) :]):
            raise SourceFailed("open-meteo has no values for one of the years")
        average = sea_average([day for part in parts for day in part], month)
        if average is None:
            raise SourceFailed("open-meteo answered other months")
        label = open_meteo.live_label(SOURCE, datetime.now(UTC))
        card = SeaConditions(
            kind="sea_conditions",
            state="filled",
            place=place.name,
            month=month,
            sea_temp_c=float(average[0]),
            averages_period=average[1],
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
        ttl=KEPT_FOR,
        limits=open_meteo.LIMITS,
    )
    return None if answer is None else answer.found
