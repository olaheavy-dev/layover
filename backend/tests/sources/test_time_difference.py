"""The time difference from the UK (`app.sources.time_difference`), written before the code.

Expected failure before the module exists: every test fails at import (ModuleNotFoundError).

Sources, all read on 22 Dec 2026:
- UK: clocks go forward 1 hour on the last Sunday in March and back on the last Sunday in October,
  GMT otherwise (https://www.gov.uk/when-do-the-clocks-change).
- US: daylight saving time starts on the second Sunday of March
  (https://www.nist.gov/pml/time-and-frequency-division/popular-links/daylight-saving-time-dst).
  New York is on Eastern time, UTC-5, and UTC-4 in daylight saving time (same page).
- Portugal (mainland) and Nepal: the IANA time zone database, version 2026f
  (https://data.iana.org/time-zones/tzdb/europe: Europe/Lisbon is UTC+0 with the EU summer-time
  rules; https://data.iana.org/time-zones/tzdb/asia: Asia/Kathmandu is UTC+5:45).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date
from importlib import resources
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import tzdata  # type: ignore[import-untyped]  # it ships no types

from app.brief.travel_time import TravelTime
from app.contract.place import TripPlace
from app.sources.time_difference import installed_source, time_difference
from tests.facts.places import (
    HAVANA,
    INUVIK,
    KATHMANDU,
    LISBON,
    LONDON,
    NEW_YORK,
    NOWHERE,
    TENERIFE,
    URUMQI,
    WINNIPEG,
    days,
    month,
)

OVERRIDES = Path(__file__).resolve().parents[2] / "src" / "app" / "data" / "zone_overrides.json"


def test_lisbon_is_on_uk_time() -> None:
    """Lisbon and London keep the same clock.

    Working: 15 May 2027 is in summer time in both: UTC+1 = +60 minutes each. 60 - 60 = 0.
    Source: GOV.UK and the IANA `europe` file, as in the module's docstring.
    """
    card = time_difference(LISBON, month(2027, 5))

    assert card is not None
    assert (card.state, card.place_zone) == ("filled", "Europe/Lisbon")
    assert (card.on_date, card.dates_set) == (date(2027, 5, 15), False)
    assert (card.uk_offset_minutes, card.place_offset_minutes) == (60, 60)
    assert card.difference_minutes == 0


@pytest.mark.parametrize(
    ("on", "uk", "there", "difference"),
    [(date(2027, 3, 20), 0, -240, -240), (date(2027, 5, 15), 60, -240, -300)],
)
def test_new_york_difference_follows_both_countries_clock_changes(
    on: date, uk: int, there: int, difference: int
) -> None:
    """In late March the US has changed its clocks and the UK has not.

    Working: 1 March 2027 is a Monday, so the second Sunday of March is the 14th and the last is
    the 28th. On 20 March New York is UTC-4 (-240) and the UK is on GMT (0): -240 - 0 = -240.
    On 15 May the UK is UTC+1 (60): -240 - 60 = -300.
    Source: NIST and GOV.UK, as in the module's docstring.
    """
    card = time_difference(NEW_YORK, days(on))

    assert card is not None
    assert (card.uk_offset_minutes, card.place_offset_minutes) == (uk, there)
    assert card.difference_minutes == difference
    assert card.dates_set is True


def test_kathmandu_in_january_is_five_and_three_quarter_hours_ahead() -> None:
    """An offset that is not a whole hour.

    Working: Nepal is UTC+5:45 = 5 x 60 + 45 = 345 minutes; the UK is on GMT in January (0).
    345 - 0 = 345.
    Source: the IANA `asia` file and GOV.UK, as in the module's docstring.
    """
    card = time_difference(KATHMANDU, month(2027, 1))

    assert card is not None
    assert (card.place_zone, card.difference_minutes) == ("Asia/Kathmandu", 345)


@pytest.mark.parametrize(
    ("when", "uk", "difference"),
    [(month(2027, 1), 0, 480), (month(2027, 6), 60, 420)],
    ids=["january", "june"],
)
def test_urumqi_is_shown_on_beijing_time(when: TravelTime, uk: int, difference: int) -> None:
    """The zone map says Asia/Urumqi (UTC+6); Layover shows Beijing time (UTC+8).

    Working: Beijing time is +480 minutes all year. January: 480 - 0 = 480. June, UK summer
    time: 480 - 60 = 420.
    Source: the register line of 22 Dec 2026 in docs/decisions/README.md; the IANA `asia` file
    (https://data.iana.org/time-zones/tzdb/asia, read 22 Dec 2026): Asia/Shanghai is 8:00 and
    Asia/Urumqi 6:00.
    """
    card = time_difference(URUMQI, when)

    assert card is not None
    assert card.place_zone == "Asia/Shanghai"
    assert (card.uk_offset_minutes, card.place_offset_minutes) == (uk, 480)
    assert card.difference_minutes == difference


def test_every_replaced_zone_says_why_and_where_from() -> None:
    """The list of replaced zones is reviewed data, not a bare constant.

    Working: each entry names two real zones, a reason, its source and the day it was read.
    Source: decision 0011 rule 1.
    """
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8"))["overrides"]

    assert [(o["map_zone"], o["use_zone"]) for o in overrides] == [("Asia/Urumqi", "Asia/Shanghai")]
    for entry in overrides:
        assert ZoneInfo(entry["map_zone"]).key != ZoneInfo(entry["use_zone"]).key
        assert entry["reason"]
        assert entry["source"].startswith("https://")
        assert date.fromisoformat(entry["read"])


def test_a_uk_place_has_no_time_difference() -> None:
    """No card for a place in the UK.

    Working: London is in the UK, so there is nothing to compare.
    Source: step 3 design, section 6b, "Places in the UK".
    """
    assert time_difference(LONDON, month(2027, 5)) is None


def test_an_island_uses_its_towns_zone() -> None:
    """Tenerife's zone is the one at Santa Cruz de Tenerife.

    Working: the Canary Islands are on Atlantic/Canary, UTC+1 in summer, as the UK: 60 - 60 = 0.
    Source: https://data.iana.org/time-zones/tzdb/europe (Atlantic/Canary, WE%sT, EU rules).
    """
    card = time_difference(TENERIFE, month(2027, 5))

    assert card is not None
    assert (card.place_zone, card.difference_minutes) == ("Atlantic/Canary", 0)
    assert card.measured_at == "Santa Cruz de Tenerife"


def test_a_place_with_no_position_is_not_known() -> None:
    """No position, no zone.

    Working: a zone is found from a position, and there is none.
    Source: decision 0011 rule 4.
    """
    card = time_difference(NOWHERE, month(2027, 5))

    assert card is not None
    assert card.state == "not_known"
    assert card.difference_minutes is None


def test_time_difference_is_labelled_cached_with_the_zone_map_release() -> None:
    """Cached, dated by the release of the time zone data.

    Working: timezonefinder-data 4.2026.6 was uploaded on 1 November 2026.
    Source: https://pypi.org/pypi/timezonefinder-data/json, read 22 Dec 2026.
    """
    card = time_difference(LISBON, month(2027, 5))

    assert card is not None
    label = card.sources[0]
    assert (label.status, label.data_date) == ("cached", date(2026, 11, 1))
    assert label.source == installed_source()


def test_the_source_name_gives_the_release_of_the_clock_rules() -> None:
    """The label's date is the zone map's, so the name says which clock rules were used.

    Working: tzdata 2026.6 carries IANA release 2026f.
    Source: https://pypi.org/project/tzdata/2026.6/ and the package's `IANA_VERSION`.
    """
    assert tzdata.IANA_VERSION == "2026f"
    assert version("tzdata") == "2026.6"
    assert installed_source() == (
        "timezonefinder zone map, with clock rules from IANA time zone data 2026f"
    )


@pytest.mark.parametrize(
    ("place", "difference"),
    [(WINNIPEG, -300), (HAVANA, -240), (INUVIK, -360)],
    ids=["winnipeg", "havana", "inuvik"],
)
def test_the_clock_changes_of_2026_are_counted(place: TripPlace, difference: int) -> None:
    """Three places that stopped changing their clocks in 2026.

    Working: the UK is on GMT (0) on 15 January 2027. Winnipeg stays on UTC-5 (release 2026e):
    -300. Havana stays on UTC-4 through 7 November 2027 (2026f): -240. Inuvik stays on UTC-6
    (2026d): -360. With release 2026c each would be 60 minutes lower.
    Source: https://data.iana.org/time-zones/tzdb/NEWS, releases 2026d, 2026e and 2026f, read
    22 Dec 2026.
    """
    card = time_difference(place, days(date(2027, 1, 15)))

    assert card is not None
    assert card.difference_minutes == difference


_UNDER_ANOTHER_FOLDER = """
import sys, zoneinfo
from datetime import datetime

def offset():
    when = datetime(2027, 1, 15, 12, tzinfo=zoneinfo.ZoneInfo("America/Winnipeg"))
    return int(when.utcoffset().total_seconds()) // 60

before = offset()
import app
print(before, offset(), len(zoneinfo.TZPATH))
"""


def test_the_rules_come_from_the_package_whatever_the_shell_sets(tmp_path: Path) -> None:
    """A folder of zone files named by the shell is not read, even one already read from.

    Working: the folder's "America/Winnipeg" is a copy of UTC, so 0 before the app is imported.
    After it, the package's rules give UTC-5 = -300 minutes, and the search path is empty.
    Source: https://docs.python.org/3/library/zoneinfo.html#data-sources; release 2026e.
    """
    (tmp_path / "America").mkdir()
    utc = resources.files("tzdata.zoneinfo").joinpath("UTC").read_bytes()
    (tmp_path / "America" / "Winnipeg").write_bytes(utc)

    run = subprocess.run(  # noqa: S603 - this interpreter and a fixed script
        [sys.executable, "-c", _UNDER_ANOTHER_FOLDER],
        env={**os.environ, "PYTHONTZPATH": str(tmp_path)},
        capture_output=True,
        text=True,
        check=True,
    )

    assert run.stdout.split() == ["0", "-300", "0"]
