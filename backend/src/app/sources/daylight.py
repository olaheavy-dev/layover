"""Sunrise, sunset and day length, calculated with `astral` (offline; no call is made).

The definition is the US Naval Observatory's: the sun's centre 50 arcminutes below the horizon
(https://aa.usno.navy.mil/faq/RST_defs). This module asks `astral` for the sun's height through
the place's local day and finds where it crosses that line.

It does not use `astral.sun.sunrise` and `sunset` (3.2, last released in November 2022): against
the Observatory's tables they miss some days near the Arctic summer, are many minutes out near
the polar night, and on Python 3.14 cannot say whether the sun stays up or down.
https://sffjunkie.github.io/astral/
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from typing import Literal
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import elevation

from app.brief.travel_time import TravelTime
from app.contract.common import GeoPoint, SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets.daylight import Daylight
from app.sources.facts_point import NO_POSITION, facts_point
from app.sources.releases import release_label
from app.sources.time_difference import NO_ZONE, zone_at

SOURCE = "astral (Python library)"
HORIZON_DEGREES = -50 / 60
# How often the sun's height is looked at. A sunrise and sunset closer together than this are
# found by looking for the sun's highest or lowest point between the looks (`_crossings`).
_STEP = timedelta(minutes=4)
_EXACT = timedelta(seconds=1)


@dataclass(frozen=True)
class _SunDay:
    sun: Literal["rises", "always_up", "always_down"]
    sunrise: datetime | None = None
    sunset: datetime | None = None


def nearest_minute(moment: datetime) -> datetime:
    """To the nearest minute, half a minute going up: the register line of 22 Dec 2026 in
    docs/decisions/README.md. (`moment` is in UTC or has no clock change within half a minute.)"""
    return (moment + timedelta(seconds=30)).replace(second=0, microsecond=0)


def shown_minute(moment: datetime, zone: ZoneInfo) -> datetime:
    """`moment` to the nearest minute, but never on another local day: 23:59:30 or later is shown
    as 23:59 (the register line of 24 Dec 2026)."""
    rounded = nearest_minute(moment)
    if rounded.astimezone(zone).date() != moment.astimezone(zone).date():
        rounded -= timedelta(minutes=1)
    return rounded


def _crossing(up: Callable[[datetime], bool], before: datetime, after: datetime) -> datetime:
    """The moment between two looks where the sun crosses the line, to the second."""
    was_up = up(before)
    while after - before > _EXACT:
        middle = before + (after - before) / 2
        if up(middle) == was_up:
            before = middle
        else:
            after = middle
    return after


def _turn(height: Callable[[datetime], float], before: datetime, after: datetime) -> datetime:
    """The moment between two looks where `height` is at its lowest, to the second."""
    while after - before > _EXACT:
        third = (after - before) / 3
        if height(before + third) < height(after - third):
            after -= third
        else:
            before += third
    return before


def _crossings(
    height: Callable[[datetime], float], start: datetime, end: datetime
) -> tuple[list[datetime], list[datetime]]:
    """The sunrises and sunsets from `start` up to `end`, in order; `height` is above zero while
    the sun is up.

    The sun's height is looked at every few minutes. A night or day shorter than that falls
    between two looks, so wherever three looks on one side of the line turn back before reaching
    it, the turning point is found and looked at too.
    """

    moments = [start - _STEP]
    while moments[-1] < end:
        moments.append(moments[-1] + _STEP)
    heights = [height(moment) for moment in moments]
    looks = dict(zip(moments, heights, strict=True))
    for i in range(1, len(moments) - 1):
        # The distance from the line, on the side the sun is.
        side = 1 if heights[i] > 0 else -1
        near = [side * value for value in heights[i - 1 : i + 2]]
        if min(near) == near[1] and near[1] < near[0]:

            def nearness(at: datetime, side: int = side) -> float:
                return side * height(at)

            turn = _turn(nearness, moments[i - 1], moments[i + 1])
            looks[turn] = height(turn)
    rises: list[datetime] = []
    sets: list[datetime] = []
    for before, after in pairwise(sorted(looks)):
        rising = looks[after] > 0
        if (looks[before] > 0) != rising:
            at = _crossing(lambda moment: height(moment) > 0, before, after)
            if at >= start:
                (rises if rising else sets).append(at)
    return rises, sets


def _sun_day(position: GeoPoint, zone: ZoneInfo, day: date) -> _SunDay:
    """The sunrise on the local `day` and the sunset that follows it, which may be just after
    midnight. A day with no sunrise has the day's sunset, if there is one."""
    observer = Observer(latitude=position.lat, longitude=position.lon)

    def height(moment: datetime) -> float:
        return elevation(observer, moment, with_refraction=False) - HORIZON_DEGREES

    def midnight(local_day: date) -> datetime:
        return datetime.combine(local_day, time(), zone).astimezone(UTC)

    start, end = midnight(day), midnight(day + timedelta(days=1))
    rises, sets = _crossings(height, start, end + timedelta(days=1))
    rise = next((at for at in rises if at < end), None)
    if rise is None:
        sets_today = next((at for at in sets if at < end), None)
        if sets_today is None:
            return _SunDay("always_up" if height(start) > 0 else "always_down")
        return _SunDay("rises", None, sets_today)
    last = max(end, rise + timedelta(days=1))  # a day the clocks go back is 25 hours long
    following_set = next((at for at in sets if rise < at <= last), None)
    return _SunDay("rises", rise, following_set)


def label() -> SourceLabel:
    return release_label("astral", SOURCE)


def daylight(place: TripPlace, when: TravelTime) -> Daylight:
    """The card for `when.day` in the place's own time."""
    position, measured_at = facts_point(place)
    zone_name = zone_at(position) if position else None
    if position is None or zone_name is None:
        return Daylight(
            kind="daylight",
            state="not_known",
            place=place.name,
            day=when.day,
            dates_set=when.dates_set,
            measured_at=measured_at,
            missing=NO_ZONE if position else NO_POSITION,
            sources=[SourceLabel(status="unavailable", source=SOURCE)],
        )
    zone = ZoneInfo(zone_name)
    found = _sun_day(position, zone, when.day)
    rise = shown_minute(found.sunrise, zone) if found.sunrise else None
    sets = shown_minute(found.sunset, zone) if found.sunset else None
    only: Literal["sunrise", "sunset"] | None = None
    if found.sun == "rises" and not (rise and sets):
        only = "sunrise" if rise else "sunset"
    return Daylight(
        kind="daylight",
        state="filled",
        place=place.name,
        day=when.day,
        dates_set=when.dates_set,
        sun=found.sun,
        sunrise=rise.astimezone(zone).time() if rise else None,
        sunset=sets.astimezone(zone).time() if sets else None,
        only=only,
        day_length_minutes=int((sets - rise).total_seconds()) // 60 if rise and sets else None,
        measured_at=measured_at,
        sources=[label()],
    )
