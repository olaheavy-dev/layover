"""The time zone at a position and the clock difference from the UK, both offline.

`timezonefinder` finds the zone (its map is © OpenStreetMap contributors, under the ODbL, built
by timezone-boundary-builder), and Python's `zoneinfo` gives the offsets from the IANA time zone
database: the copy on the server, whose release its `tzdata.zi` file names where there is one. The
offsets are read at midday on the day, so a clock change (always at night) is
counted. The map is loaded once per process (`warm`). Where Layover shows another zone than the
map's (Xinjiang), `data/zone_overrides.json` says which and why.
https://timezonefinder.readthedocs.io/en/latest/ , https://docs.python.org/3/library/zoneinfo.html
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import date, datetime, time
from functools import lru_cache
from pathlib import Path
from zoneinfo import TZPATH, ZoneInfo

from timezonefinder import TimezoneFinder

from app.brief.travel_time import TravelTime
from app.contract.common import GeoPoint, SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets.time_difference import TimeDifference
from app.sources.facts_point import NO_POSITION, facts_point
from app.sources.releases import release_label

UK_ZONE = "Europe/London"
SOURCE = "timezonefinder zone map, with clock rules from the server's IANA time zone data"
NO_ZONE = "No time zone for this place"


_OVERRIDES = Path(__file__).resolve().parent.parent / "data" / "zone_overrides.json"


@lru_cache(maxsize=1)
def _overrides() -> dict[str, str]:
    listed = json.loads(_OVERRIDES.read_text(encoding="utf-8"))["overrides"]
    return {entry["map_zone"]: entry["use_zone"] for entry in listed}


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    return TimezoneFinder()


def warm() -> None:
    """Load the zone map now, so no request waits for it."""
    _finder()


def zone_at(position: GeoPoint) -> str | None:
    """The IANA zone Layover shows for `position` on land; None at sea, where the map has only
    whole-hour zones."""
    zone = _finder().timezone_at_land(lng=position.lon, lat=position.lat)
    return None if zone is None else _overrides().get(zone, zone)


def tz_data_version(paths: Sequence[str] = TZPATH) -> str | None:
    """The release of the time zone data `zoneinfo` reads (for example "2026c"), or None where
    the folder does not say."""
    for folder in map(Path, paths):
        if (folder / UK_ZONE).is_file():  # `zoneinfo` takes a zone from the first folder with it
            try:
                with (folder / "tzdata.zi").open(encoding="utf-8") as data:
                    found = re.match(r"# version (\d{4}[a-z]+)", data.readline())
            except (OSError, UnicodeDecodeError):
                return None
            return found[1] if found else None
    return None


def source_name(version: str | None) -> str:
    return f"{SOURCE} {version}" if version else SOURCE


@lru_cache(maxsize=1)
def installed_source() -> str:
    return source_name(tz_data_version())


def label() -> SourceLabel:
    """Dated by the zone map's release; the clock rules have no date of their own here."""
    return release_label("timezonefinder-data", installed_source())


def is_uk(place: TripPlace) -> bool:
    """A place in the UK has no time difference card and no travel advice (6b)."""
    if place.country_code is None:
        return place.country == "United Kingdom"
    return place.country_code == "GB"


def _offset_minutes(zone: str, day: date) -> int:
    offset = datetime.combine(day, time(12), ZoneInfo(zone)).utcoffset()
    assert offset is not None  # noqa: S101 - a ZoneInfo time always has an offset
    return int(offset.total_seconds()) // 60


def time_difference(place: TripPlace, when: TravelTime) -> TimeDifference | None:
    """The difference on `when.day`, or None for a place in the UK."""
    if is_uk(place):
        return None
    position, measured_at = facts_point(place)
    zone = zone_at(position) if position else None
    if zone is None:
        return TimeDifference(
            kind="time_difference",
            state="not_known",
            place=place.name,
            on_date=when.day,
            dates_set=when.dates_set,
            measured_at=measured_at,
            missing=NO_ZONE if position else NO_POSITION,
            sources=[SourceLabel(status="unavailable", source=installed_source())],
        )
    uk, there = _offset_minutes(UK_ZONE, when.day), _offset_minutes(zone, when.day)
    return TimeDifference(
        kind="time_difference",
        state="filled",
        place=place.name,
        place_zone=zone,
        on_date=when.day,
        dates_set=when.dates_set,
        uk_offset_minutes=uk,
        place_offset_minutes=there,
        difference_minutes=there - uk,
        measured_at=measured_at,
        sources=[label()],
    )
