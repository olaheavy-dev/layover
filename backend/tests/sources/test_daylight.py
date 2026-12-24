"""Sunrise, sunset and day length (`app.sources.daylight`), written before the code.

Expected failure before the module exists: every test fails at import (ModuleNotFoundError).

Every expected time is the US Naval Observatory's (Astronomical Applications Department), read on
22 Dec 2026 from its "Complete Sun and Moon Data for One Day" service:
https://aa.usno.navy.mil/api/rstt/oneday?date=DATE&coords=LAT,LON&tz=HOURS
Its definition of sunrise and sunset (the sun's centre 50 arcminutes below the horizon) is at
https://aa.usno.navy.mil/faq/RST_defs, read the same day. A time may differ by up to 2 minutes
(step 3 wave 1 plan, task 3).
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, time, timedelta
from importlib.metadata import version
from itertools import pairwise
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from astral import Observer
from astral.sun import elevation

from app.brief.travel_time import TravelTime
from app.contract.common import GeoPoint
from app.contract.place import TripPlace
from app.contract.widgets.daylight import Daylight
from app.sources.daylight import _SunDay, daylight, nearest_minute, shown_minute
from tests.facts.places import (
    AUCKLAND,
    LISBON,
    NOWHERE,
    REYKJAVIK,
    TENERIFE,
    TROMSO,
    URUMQI,
    VARDO,
    WINNIPEG,
    days,
    month,
)

RELEASES = Path(__file__).resolve().parents[2] / "src" / "app" / "data" / "daylight_releases.json"


def close(found: time | None, hour: int, minute: int) -> bool:
    assert found is not None
    assert found.second == 0
    return abs((found.hour * 60 + found.minute) - (hour * 60 + minute)) <= 2


def _heights(place: TripPlace, day: date) -> list[bool]:
    """Whether the sun is above the line at each second of the local `day` in Oslo's time."""
    assert place.position is not None
    observer = Observer(latitude=place.position.lat, longitude=place.position.lon)
    start = datetime.combine(day, time(), ZoneInfo("Europe/Oslo")).astimezone(UTC)
    return [
        elevation(observer, start + timedelta(seconds=second), with_refraction=False) > -50 / 60
        for second in range(24 * 60 * 60)
    ]


@pytest.mark.parametrize(
    ("place", "when", "rise", "sets", "length"),
    [
        (LISBON, month(2027, 5), (6, 25), (20, 42), 857),
        (LISBON, month(2027, 1), (7, 53), (17, 39), 586),
        (TROMSO, month(2027, 3), (6, 8), (17, 41), 693),
        (TROMSO, month(2027, 1), (11, 35), (12, 13), 38),
    ],
)
def test_daylight_on_a_published_day_matches_the_table(
    place: TripPlace, when: TravelTime, rise: tuple[int, int], sets: tuple[int, int], length: int
) -> None:
    """The 15th of the month, in the place's local time.

    Working: Lisbon (38.708, -9.139), 15 May 2027, tz=1: Rise 06:25, Set 20:42; 20:42 - 06:25 =
    14 h 17 min = 857 minutes. 15 Jan 2027, tz=0: 07:53 and 17:39; 9 h 46 min = 586. Tromsø
    (69.6517, 18.9556), 15 Mar 2027, tz=1: 06:08 and 17:41; 11 h 33 min = 693. 15 Jan 2027, tz=1:
    11:35 and 12:13; 38 minutes. Two minutes' tolerance on each time allows 4 on the length.
    Source: US Naval Observatory, as in the module's docstring, read 22 Dec 2026.
    """
    card = daylight(place, when)

    assert (card.state, card.sun) == ("filled", "rises")
    assert (card.day, card.dates_set) == (when.day, False)
    assert close(card.sunrise, *rise)
    assert close(card.sunset, *sets)
    assert card.day_length_minutes is not None
    assert abs(card.day_length_minutes - length) <= 4


def test_a_day_crossing_midnight_utc_uses_the_local_day() -> None:
    """Auckland's 15 May starts while it is still 14 May in UTC.

    Working: Auckland (-36.8492, 174.7653), 15 May 2027, tz=12: Rise 07:12, Set 17:23. 07:12 NZST
    is 19:12 UTC on 14 May. 17:23 - 07:12 = 10 h 11 min = 611 minutes.
    Source: US Naval Observatory, read 22 Dec 2026.
    """
    card = daylight(AUCKLAND, month(2027, 5))

    assert card.day == date(2027, 5, 15)
    assert close(card.sunrise, 7, 12)
    assert close(card.sunset, 17, 23)
    assert card.day_length_minutes is not None
    assert abs(card.day_length_minutes - 611) <= 4


def test_a_sunset_after_midnight_is_the_one_that_follows_the_sunrise() -> None:
    """Reykjavík on 21 June: the sun sets just after midnight.

    Working: (64.1475, -21.935), tz=0. 21 June 2027: Set 00:04 (the evening before), Rise 02:55.
    22 June 2027: Set 00:04. The sunset after the 21st's sunrise is the one at 00:04 on the 22nd:
    from 02:55 to 24:00 is 21 h 5 min, plus 4 min = 21 h 9 min = 1269 minutes.
    Source: US Naval Observatory, both dates, read 22 Dec 2026.
    """
    card = daylight(REYKJAVIK, days(date(2027, 6, 21)))

    assert card.dates_set is True
    assert close(card.sunrise, 2, 55)
    assert close(card.sunset, 0, 4)
    assert card.day_length_minutes is not None
    assert abs(card.day_length_minutes - 1269) <= 4


def test_tromso_in_june_is_always_up() -> None:
    """The midnight sun: no times.

    Working: 15 June 2027, tz=2: "Object continuously above the Horizon".
    Source: US Naval Observatory, read 22 Dec 2026.
    """
    card = daylight(TROMSO, month(2027, 6))

    assert (card.state, card.sun) == ("filled", "always_up")
    assert (card.sunrise, card.sunset, card.day_length_minutes) == (None, None, None)


def test_tromso_in_december_is_always_down() -> None:
    """The polar night: no times.

    Working: 15 December 2027, tz=1: "Object continuously below the Horizon".
    Source: US Naval Observatory, read 22 Dec 2026.
    """
    card = daylight(TROMSO, month(2027, 12))

    assert (card.state, card.sun) == ("filled", "always_down")
    assert (card.sunrise, card.sunset, card.day_length_minutes) == (None, None, None)


def test_a_day_with_a_sunrise_and_no_sunset_has_only_a_sunrise() -> None:
    """The first day the sun stays up after rising has no later sunset and no day length, and the
    card says the sunrise is the only one of the two.

    Working: Tromsø, 18 May 2027, tz=2: Set 00:19 (the evening before), Rise 01:01, and no
    later set. The 19th is "continuously above the Horizon". So the sunrise is 01:01 and nothing
    follows it.
    Source: US Naval Observatory, 18 and 19 May 2027, read 24 Dec 2026.
    """
    card = daylight(TROMSO, days(date(2027, 5, 18)))

    assert (card.state, card.sun) == ("filled", "rises")
    assert close(card.sunrise, 1, 1)
    assert (card.sunset, card.day_length_minutes) == (None, None)
    assert card.only == "sunrise"
    # What "does not set after that on this day" says: no sunset from the sunrise to midnight.
    after_the_sunrise = _heights(TROMSO, date(2027, 5, 18))[1 * 60 * 60 + 5 * 60 :]
    assert all(after_the_sunrise)


def test_a_day_with_a_sunset_and_no_sunrise_has_only_a_sunset() -> None:
    """The first day the sun sets again after the midnight sun has no sunrise: it is already up
    at midnight.

    Working: Vardø (70.3706, 31.1107), tz=2. 28 July 2027: "continuously above the Horizon".
    29 July: Set 23:31 and no rise. 30 July: Rise 00:34. So on the 29th the sun only sets.
    Source: US Naval Observatory, all three dates, read 24 Dec 2026.
    """
    card = daylight(VARDO, days(date(2027, 7, 29)))

    assert (card.state, card.sun, card.only) == ("filled", "rises", "sunset")
    assert close(card.sunset, 23, 31)
    assert (card.sunrise, card.day_length_minutes) == (None, None)
    # What "already up at midnight" says.
    assert _heights(VARDO, date(2027, 7, 29))[0]


# Days on which a rise or a set is so close to another that a look every 4 minutes misses both.
# Each was found by moving the latitude until the sun only just crosses the line.
@pytest.mark.parametrize(
    ("lat", "lon", "day", "events", "shown"),
    [
        (
            69.5112,
            29.5125,
            date(2027, 5, 18),
            [("rise", "00:32:57"), ("set", "23:56:43"), ("rise", "23:59:17")],
            (time(0, 33), time(23, 57)),
        ),
        (
            69.40692,
            31.2417,
            date(2027, 7, 25),
            [("set", "00:00:43"), ("rise", "00:03:17"), ("set", "23:27:27")],
            (time(0, 3), time(23, 27)),
        ),
        (
            69.89628,
            12.2042,
            date(2027, 11, 26),
            [("rise", "11:56:41"), ("set", "11:59:19")],
            (time(11, 57), time(11, 59)),
        ),
    ],
    ids=["short-night-before-midnight", "short-night-after-midnight", "short-day-at-noon"],
)
def test_a_rise_and_set_minutes_apart_are_both_found(
    monkeypatch: pytest.MonkeyPatch,
    lat: float,
    lon: float,
    day: date,
    events: list[tuple[str, str]],
    shown: tuple[time, time],
) -> None:
    """A night or day of under 3 minutes is not missed, so the card never says the sun stays up
    after a sunrise, or was up with no sunrise, when it did not.

    Working: `events` are every crossing of the line on the local day, in Oslo time, from the
    sun's height looked at every second (checked again below). The card shows the day's sunrise
    and the sunset that follows it, to the nearest minute, half a minute going up.
    Source: the definition in the module's docstring, with astral's sun height; the US Naval
    Observatory's tables are to the minute and do not settle a crossing this shallow.
    """
    place = LISBON.model_copy(update={"position": GeoPoint(lat=lat, lon=lon)})
    looked = _heights(place, day)
    crossings = [
        ("rise" if up else "set", second)
        for second, (was, up) in enumerate(pairwise(looked), start=1)
        if was != up
    ]
    assert [name for name, _ in crossings] == [name for name, _ in events]
    for (_, second), (_, at) in zip(crossings, events, strict=True):
        clock = time.fromisoformat(at)
        assert abs(second - (clock.hour * 3600 + clock.minute * 60 + clock.second)) <= 1

    # Some of these points are at sea, where the zone map gives no zone.
    monkeypatch.setattr("app.sources.daylight.zone_at", lambda position: "Europe/Oslo")
    card = daylight(place, days(day))

    assert (card.sun, card.only) == ("rises", None)
    assert (card.sunrise, card.sunset) == shown


@pytest.mark.parametrize(
    ("place", "when"),
    [
        (TROMSO, month(2027, 3)),
        (TROMSO, month(2027, 6)),
        (TROMSO, month(2027, 12)),
        (NOWHERE, month(2027, 5)),
    ],
    ids=["ordinary-day", "midnight-sun", "polar-night", "no-position"],
)
def test_only_a_day_with_one_of_the_two_is_marked(place: TripPlace, when: TravelTime) -> None:
    """A day with both, a day `sun` already describes and an unknown day name neither.

    Working: 15 Mar 2027 has both times; 15 June and 15 December are `always_up` and
    `always_down`; with no position nothing is known.
    Source: US Naval Observatory, read 22 Dec 2026; decision 0011 rule 4.
    """
    assert daylight(place, when).only is None


@pytest.mark.parametrize(
    ("moment", "shown"),
    [
        (datetime(2027, 5, 15, 6, 24, 29, 999_999, tzinfo=UTC), "15 06:24"),
        (datetime(2027, 5, 15, 6, 24, 30, tzinfo=UTC), "15 06:25"),
        (datetime(2027, 5, 15, 6, 24, 30, 1, tzinfo=UTC), "15 06:25"),
        (datetime(2027, 5, 15, 23, 59, 30, tzinfo=UTC), "16 00:00"),
    ],
)
def test_nearest_minute_half_a_minute_rounds_up(moment: datetime, shown: str) -> None:
    """A time is shown to the nearest minute; exactly half a minute goes up.

    Working: 06:24:29.999999 is below the half, so 06:24. 06:24:30 is the half, so 06:25.
    06:24:30.000001 is above it, so 06:25. 23:59:30 goes up into the next day. A time of day has
    no negative case.
    Source: the register line of 22 Dec 2026 in docs/decisions/README.md, "Sunrise and sunset are
    shown to the nearest minute; half a minute goes up".
    """
    assert nearest_minute(moment).strftime("%d %H:%M") == shown


def _at(monkeypatch: pytest.MonkeyPatch, lat: float, lon: float, day: date) -> Daylight:
    """The card for a point that is not in the place list, on Oslo's clock."""
    monkeypatch.setattr("app.sources.daylight.zone_at", lambda position: "Europe/Oslo")
    place = LISBON.model_copy(update={"position": GeoPoint(lat=lat, lon=lon)})
    return daylight(place, days(day))


def test_a_sunset_in_the_days_last_half_minute_stays_on_its_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """To the nearest minute 23:59:58 would be 00:00, which reads as the start of the day.

    Working: Karasjok (69.4719, 25.5112), 24 July 2032, tz=2: Set 23:59 and no rise.
    Source: US Naval Observatory, read 24 Dec 2026; the register line of 24 Dec 2026, "a time is
    never rounded out of its own local day".
    """
    card = _at(monkeypatch, 69.4719, 25.5112, date(2032, 7, 24))

    assert (card.only, card.sunrise, card.sunset) == ("sunset", None, time(23, 59))


@pytest.mark.parametrize(
    ("moment", "shown"),
    [
        (datetime(2027, 7, 24, 23, 59, 29, tzinfo=UTC), "24 23:59"),
        (datetime(2027, 7, 24, 23, 59, 30, tzinfo=UTC), "24 23:59"),
        (datetime(2027, 7, 24, 23, 59, 59, 999_999, tzinfo=UTC), "24 23:59"),
        (datetime(2027, 7, 25, 0, 0, tzinfo=UTC), "25 00:00"),
        (datetime(2027, 7, 24, 12, 0, 30, tzinfo=UTC), "24 12:01"),
    ],
)
def test_a_time_is_never_rounded_out_of_its_day(moment: datetime, shown: str) -> None:
    """Working: the day's last minute is 23:59, so 23:59:30 and later show as that; a time just
    after midnight is on the new day, and earlier times round as usual.
    Source: the register lines of 22 and 24 Dec 2026.
    """
    assert shown_minute(moment, ZoneInfo("UTC")).strftime("%d %H:%M") == shown


@pytest.mark.parametrize(
    ("sunrise", "sunset", "shown", "length"),
    [
        (
            datetime(2027, 7, 24, 21, 59, 45, tzinfo=UTC),
            datetime(2027, 7, 25, 21, 0, tzinfo=UTC),
            (time(23, 59), time(23, 0)),
            23 * 60 + 1,
        ),
        (
            datetime(2027, 7, 24, 1, 0, tzinfo=UTC),
            datetime(2027, 7, 24, 21, 59, 45, tzinfo=UTC),
            (time(3, 0), time(23, 59)),
            20 * 60 + 59,
        ),
        (
            datetime(2027, 7, 24, 1, 0, tzinfo=UTC),
            datetime(2027, 7, 24, 22, 0, 10, tzinfo=UTC),
            (time(3, 0), time(0, 0)),
            21 * 60,
        ),
    ],
    ids=["late-sunrise", "sunset-before-midnight", "sunset-after-midnight"],
)
def test_the_times_shown_and_the_day_length_keep_to_each_times_own_day(
    monkeypatch: pytest.MonkeyPatch,
    sunrise: datetime,
    sunset: datetime,
    shown: tuple[time, time],
    length: int,
) -> None:
    """Oslo is 2 hours ahead on 24 July, so 21:59:45 UTC is 23:59:45 there.

    Working: the day length is from the two shown times. 23:59 to 23:00 the next day is 23 h 1
    min; 03:00 to 23:59 is 20 h 59 min; 03:00 to 00:00 the next day is 21 h.
    Source: the register lines of 22 and 24 Dec 2026.
    """
    found = _SunDay("rises", sunrise, sunset)
    monkeypatch.setattr("app.sources.daylight._sun_day", lambda *args: found)

    card = _at(monkeypatch, 69.4719, 25.5112, date(2027, 7, 24))

    assert (card.sunrise, card.sunset) == shown
    assert card.day_length_minutes == length


def test_a_day_of_under_a_minute_has_a_day_length_of_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sun rises and sets within one shown minute.

    Working: 69.8965639 N, 12.2042 E, 26 November 2027: rise 11:57:40, set 11:58:21. Both show as
    11:58, and 0 minutes lie between them.
    Source: the sun's height from astral looked at every second, as in the test above.
    """
    card = _at(monkeypatch, 69.8965639, 12.2042, date(2027, 11, 26))

    assert (card.sunrise, card.sunset, card.day_length_minutes) == (time(11, 58), time(11, 58), 0)


def test_an_island_is_timed_at_its_town_and_says_so() -> None:
    """Tenerife's times are for Santa Cruz de Tenerife, and the card names it.

    Working: the card's `measured_at` is the town in `trip_islands.json`; `place` stays the
    island.
    Source: step 3 design, section 6a.7.
    """
    card = daylight(TENERIFE, month(2027, 5))

    assert (card.place, card.measured_at) == ("Tenerife", "Santa Cruz de Tenerife")


def test_an_islands_times_are_the_towns_and_not_its_centres() -> None:
    """The town's position, not the island's, gives the times: exact to the minute.

    Working: 15 May 2027, tz=1. Santa Cruz de Tenerife (28.4667, -16.25): Rise 07:15, Set 20:48.
    The island's own position (28.2686, -16.6056) is further west: Rise 07:16, Set 20:49.
    Source: US Naval Observatory, both positions, read 22 Dec 2026.
    """
    card = daylight(TENERIFE, month(2027, 5))

    assert (card.sunrise, card.sunset) == (time(7, 15), time(20, 48))


@pytest.mark.parametrize(
    ("day", "rise", "sets", "length"),
    [
        (date(2027, 3, 27), (6, 30), (18, 55), 745),
        (date(2027, 3, 28), (7, 28), (19, 56), 748),
        (date(2027, 10, 31), (7, 2), (17, 38), 636),
    ],
    ids=["before-spring", "spring-change", "autumn-change"],
)
def test_daylight_on_a_clock_change_day_uses_the_new_clock(
    day: date, rise: tuple[int, int], sets: tuple[int, int], length: int
) -> None:
    """Lisbon's clocks change on the last Sunday of March and of October, before sunrise.

    Working: 28 March and 31 October 2027 are those Sundays. 27 March, tz=0: 06:30 and 18:55,
    12 h 25 min = 745. 28 March, tz=1: 07:28 and 19:56, 12 h 28 min = 748. 31 October, tz=0:
    07:02 and 17:38, 10 h 36 min = 636. A wrong clock would be 60 minutes out.
    Source: US Naval Observatory, all three dates, read 22 Dec 2026.
    """
    card = daylight(LISBON, days(day))

    assert close(card.sunrise, *rise)
    assert close(card.sunset, *sets)
    assert card.day_length_minutes is not None
    assert abs(card.day_length_minutes - length) <= 4


@pytest.mark.parametrize(
    ("when", "rise", "sets", "length"),
    [
        (month(2027, 1), (9, 41), (18, 57), 556),
        (month(2027, 6), (6, 27), (21, 53), 926),
    ],
    ids=["january", "june"],
)
def test_urumqi_daylight_is_in_beijing_time(
    when: TravelTime, rise: tuple[int, int], sets: tuple[int, int], length: int
) -> None:
    """The times are UTC+8, as the time difference card's.

    Working: Ürümqi (43.8225, 87.6125), tz=8. 15 Jan 2027: Rise 09:41, Set 18:57, 9 h 16 min =
    556 minutes. 15 Jun 2027: 06:27 and 21:53, 15 h 26 min = 926. Xinjiang time (UTC+6) would be
    two hours earlier.
    Source: US Naval Observatory, both dates, read 22 Dec 2026; the register line of 22 Dec 2026.
    """
    card = daylight(URUMQI, when)

    assert close(card.sunrise, *rise)
    assert close(card.sunset, *sets)
    assert card.day_length_minutes is not None
    assert abs(card.day_length_minutes - length) <= 4


def test_winnipeg_daylight_keeps_its_new_clock_in_january() -> None:
    """Winnipeg stays on UTC-5 from November 2026.

    Working: (49.8956, -97.1386), 15 Jan 2027, tz=-5: Rise 09:21, Set 17:56, 8 h 35 min = 515.
    On the old rules (UTC-6) the sunrise would be 08:21.
    Source: US Naval Observatory, read 22 Dec 2026; IANA NEWS, release 2026e.
    """
    card = daylight(WINNIPEG, month(2027, 1))

    assert close(card.sunrise, 9, 21)
    assert close(card.sunset, 17, 56)
    assert card.day_length_minutes is not None
    assert abs(card.day_length_minutes - 515) <= 4


def test_a_place_with_no_position_is_not_known() -> None:
    """No position, no times.

    Working: with no position nothing can be calculated.
    Source: decision 0011 rule 4.
    """
    card = daylight(NOWHERE, month(2027, 5))

    assert card.state == "not_known"
    assert card.missing
    assert (card.sunrise, card.sunset, card.day_length_minutes) == (None, None, None)


def test_daylight_is_labelled_cached_with_the_library_release() -> None:
    """A calculated value is Cached, dated by the library's release.

    Working: astral 3.2 was uploaded to PyPI on 5 November 2022.
    Source: https://pypi.org/pypi/astral/3.2/json, read 22 Dec 2026.
    """
    label = daylight(LISBON, month(2027, 5)).sources[0]

    assert (label.status, label.source) == ("cached", "astral (Python library)")
    assert label.data_date == date(2022, 11, 5)
    assert str(label.source_url) == "https://pypi.org/project/astral/3.2/"


def test_the_release_record_matches_the_installed_packages() -> None:
    """A new version of either package must update `daylight_releases.json`.

    Working: the record's versions equal the installed ones.
    Source: the installed packages' metadata.
    """
    record = json.loads(RELEASES.read_text(encoding="utf-8"))

    for package in ("astral", "timezonefinder-data"):
        assert record[package]["version"] == version(package)
        assert date.fromisoformat(record[package]["released"]) < date.today() + timedelta(days=1)
