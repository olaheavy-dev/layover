"""The brief's "when" read as a month and a day, by tested code and never a model (spec 6b.4).

"Today" is 22 Dec 2026 throughout, unless a test says otherwise. The rules applied:
- a month with no year means the next one, and the month of today means this year;
- a day with no year that is already past means next year;
- with no days, the day is the 15th (the middle of the month) and `dates_set` is false.
Source for every case: issue #429's plan, step 4, and docs/superpowers/specs/
2026-12-22-build-step-3-place-and-facts-design.md, section 6b.4.
"""

from datetime import date

import pytest

from app.brief.travel_time import TravelTime, month_key, travel_time

TODAY = date(2026, 12, 22)


def middle(year: int, month: int) -> TravelTime:
    return TravelTime(
        year=year, month=month, day=date(year, month, 15), last_day=None, dates_set=False
    )


def days(first: date, last: date | None = None) -> TravelTime:
    return TravelTime(year=first.year, month=first.month, day=first, last_day=last, dates_set=True)


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("May 2027", middle(2027, 5)),
        ("mid May", middle(2027, 5)),
        ("mid-May", middle(2027, 5)),
        ("early May", middle(2027, 5)),
        ("late March", middle(2027, 3)),
        ("in may", middle(2027, 5)),
        ("may", middle(2027, 5)),
        ("March", middle(2027, 3)),
        ("next May", middle(2027, 5)),
        ("May or June", middle(2027, 5)),
        ("May to June", middle(2027, 5)),
        ("Sept", middle(2027, 9)),
        ("sometime in the middle of October", middle(2027, 10)),
        ("2 weeks in May", middle(2027, 5)),
        ("June, 4 nights", middle(2027, 6)),
        ("June 2028", middle(2028, 6)),
    ],
)
def test_a_month_gives_its_middle(when: str, expected: TravelTime) -> None:
    """Working: today is December 2026, so May, March, September and October next come in 2027;
    a year the traveller gives is used as it is. No days are given, so the day is the 15th.

    Source: issue #429, the month rules; today is 22 Dec 2026.
    """
    assert travel_time(when, TODAY) == expected


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("12 to 17 May", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("12-17 May", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("12th to 17th of May", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("May 12 to 17", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("between 12 and 17 May", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("28 May to 4 June", days(date(2027, 5, 28), date(2027, 6, 4))),
        ("from 28 May until 4 June 2027", days(date(2027, 5, 28), date(2027, 6, 4))),
        ("28 December to 4 January", days(date(2026, 12, 28), date(2027, 1, 4))),
        ("28 December to 4 January 2028", days(date(2027, 12, 28), date(2028, 1, 4))),
        ("3 December", days(date(2027, 12, 3))),
        ("23 December", days(date(2026, 12, 23))),
        ("22 December", days(date(2026, 12, 22))),
        ("1 March", days(date(2027, 3, 1))),
        ("March 1st, 2028", days(date(2028, 3, 1))),
        ("May 12", days(date(2027, 5, 12))),
    ],
)
def test_days_are_read_as_dates(when: str, expected: TravelTime) -> None:
    """Working: 3 Dec 2026 is before 22 Dec 2026, so "3 December" is 3 Dec 2027; 22 and 23 Dec are
    not past, so they stay in 2026. A stay from December into January ends the year after it
    starts, and a year written after the end belongs to the end.

    Source: issue #429, the month rules; today is 22 Dec 2026.
    """
    assert travel_time(when, TODAY) == expected


def test_the_month_of_today_means_this_year() -> None:
    """Working: today is in December 2026, so "December" is December 2026 (day 15, though it is
    past: a month equal to the current one means this year). "next December" is December 2027.

    Source: issue #429, the month rules; today is 22 Dec 2026.
    """
    assert travel_time("December", TODAY) == middle(2026, 12)
    assert travel_time("next December", TODAY) == middle(2027, 12)


@pytest.mark.parametrize(
    "when",
    [
        None,
        "",
        "sometime warm",
        "next summer",
        "What may I need?",
        "What may I need in Lisbon?",
        "We march around cities",
        "we may or may not go",
        "May 2025",
        "5 nights",
    ],
)
def test_words_with_no_month_give_none(when: str | None) -> None:
    """Working: no month is written ("may" and "march" are verbs here), or the month and year given
    are already past, so nothing is read and nothing is guessed.

    Source: issue #429, the month rules; decision 0011 rule 1 (no invented facts).
    """
    assert travel_time(when, TODAY) is None


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("31 June", middle(2027, 6)),
        ("29 February 2027", middle(2027, 2)),
        ("12 May to 31 June", middle(2027, 5)),
        ("17 to 12 May", middle(2027, 5)),
    ],
)
def test_dates_that_cannot_be_leave_only_the_month(when: str, expected: TravelTime) -> None:
    """Working: June has 30 days and February 2027 has 28, and a stay cannot end before it starts,
    so only the month is kept: day 15, dates not set.

    Source: the Gregorian calendar; issue #429, "31 June" gives June, day 15.
    """
    assert travel_time(when, TODAY) == expected


@pytest.mark.parametrize(
    ("when", "key"),
    [
        ("May 2027", "2027-05"),
        ("12 to 17 May", "2027-05-12/2027-05-17"),
        ("3 December", "2027-12-03"),
        ("sometime warm", None),
    ],
)
def test_month_key_writes_the_travel_time_as_text(when: str, key: str | None) -> None:
    """Working: a month alone is "YYYY-MM"; dates are ISO days, joined by "/" when there are two.

    Source: issue #429, `month_key` ("2027-05", or "2027-05-12/2027-05-17" with dates).
    """
    assert month_key(travel_time(when, TODAY)) == key
