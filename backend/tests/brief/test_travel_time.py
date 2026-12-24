"""The brief's "when" read as a month and a day, by tested code and never a model (spec 6b.4).

"Today" is 22 Dec 2026 throughout, unless a test says otherwise. The rules applied:
- a month with no year means the next one, and the month of today means this year;
- a day with no year that is already past means next year;
- with no days, the day is the 15th (the middle of the month) and `dates_set` is false.
Source for every case: issue #429's plan, step 4, and docs/superpowers/specs/
2026-12-22-build-step-3-place-and-facts-design.md, section 6b.4.
"""

import time
from datetime import date
from itertools import product

import pytest

from app.brief.travel_time import (
    MonthPassed,
    TravelTime,
    YearNotClear,
    month_asked,
    month_key,
    passed_key,
    travel_time,
)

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


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("from the 12th to the 17th of May", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("Sat 12 to Sat 19 June", days(date(2027, 6, 12), date(2027, 6, 19))),
        ("Saturday 12 June to Saturday 19 June", days(date(2027, 6, 12), date(2027, 6, 19))),
        ("Friday 14 to Monday 17 May", days(date(2027, 5, 14), date(2027, 5, 17))),
        ("12 May to the 17th", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("June 12 through 17", days(date(2027, 6, 12), date(2027, 6, 17))),
        ("between 12 May and 4 June", days(date(2027, 5, 12), date(2027, 6, 4))),
        ("May 12 to 17, 2028", days(date(2028, 5, 12), date(2028, 5, 17))),
        ("3 December next year", days(date(2027, 12, 3))),
    ],
)
def test_dates_written_in_ordinary_phrases(when: str, expected: TravelTime) -> None:
    """Working: weekday names, "the" and "of" do not separate a day from its month; "to" and
    "through" join two days, as "and" does after "between". All are after 22 Dec 2026, so 2027
    unless a year is written.

    Source: pre-push review of #429, finding 1; issue #429's month rules.
    """
    assert travel_time(when, TODAY) == expected


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("12 and 17 May", middle(2027, 5)),
        ("5, 6 or 7 June", middle(2027, 6)),
        ("June 12 or 19", middle(2027, 6)),
        ("May, June or July", middle(2027, 5)),
        ("December next year", middle(2027, 12)),
        ("June 4 travellers", middle(2027, 6)),
        ("June 30 euros", middle(2027, 6)),
        ("June 4 of us", middle(2027, 6)),
        ("June budget 2050", middle(2027, 6)),
        ("May, not June", middle(2027, 5)),
        ("not August, maybe September", middle(2027, 9)),
    ],
)
def test_unclear_days_and_loose_numbers_leave_the_month(when: str, expected: TravelTime) -> None:
    """Working: days are written but it is not clear which, or the number counts people or money,
    so only the month is kept (day 15, dates not set). A year counts only directly beside the month
    or date, so "budget 2050" is not one. "December next year" is December of 2026 + 1.

    Source: pre-push review of #429, finding 1; decision 0011 rule 1.
    """
    assert travel_time(when, TODAY) == expected


@pytest.mark.parametrize(
    "when",
    [
        "anytime except August",
        "not August",
        "avoid August",
        "anytime but not July or August",
        "12 may work better",
        "may I bring a dog?",
    ],
)
def test_a_month_ruled_out_or_a_verb_gives_none(when: str) -> None:
    """Working: the only months written are ruled out, or "may" is the verb (a pronoun or a verb
    follows it).

    Source: pre-push review of #429, findings 1 and 4.
    """
    assert travel_time(when, TODAY) is None


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("May half term", middle(2027, 5)),
        ("May, 4 nights", middle(2027, 5)),
        ("around May", middle(2027, 5)),
        ("about May", middle(2027, 5)),
        ("during May", middle(2027, 5)),
        ("for May", middle(2027, 5)),
        ("maybe May", middle(2027, 5)),
        ("May bank holiday", middle(2027, 5)),
        ("May next year", middle(2027, 5)),
        ("March, 5 nights", middle(2027, 3)),
        ("between March and May", middle(2027, 3)),
        ("March or May", middle(2027, 3)),
        ("May '27", middle(2027, 5)),
        ("June \u201928", middle(2028, 6)),
    ],
)
def test_may_and_march_in_normal_answers(when: str, expected: TravelTime) -> None:
    """Working: each is a month, not a verb. From December 2026, "May" and "May next year" are both
    May 2027; "'27" is 2027.

    Source: pre-push review of #429, finding 4.
    """
    assert travel_time(when, TODAY) == expected


@pytest.mark.parametrize(
    "when",
    [
        "jan " * 50,
        "jan " * 1000,
        "may or " * 600,
        "1 to " * 800,
    ],
)
def test_long_or_repeated_text_is_quick(when: str) -> None:
    """Working: the text is read in passes over neighbouring words, and text over 200 characters
    is not read at all; a well under one second limit leaves room for a slow machine.

    Source: pre-push review of #429, finding 2.
    """
    started = time.perf_counter()
    found = travel_time(when, TODAY)
    assert time.perf_counter() - started < 0.5
    if len(when) > 200:
        assert found is None


@pytest.mark.parametrize(
    "when",
    ["12 & 13 May", "12 + 13 May", "10/11 June", "Sat 5/Sun 6 June"],
)
def test_days_written_as_a_list_leave_the_month(when: str) -> None:
    """Working: two days joined by "&", "+" or "/" are a list, not a stay, so only the month is
    kept (day 15, dates not set). May and June 2027 are the next ones after 22 Dec 2026.

    Source: re-review of #429, finding 1.
    """
    month = 5 if "May" in when else 6
    assert travel_time(when, TODAY) == middle(2027, month)


@pytest.mark.parametrize(
    "when",
    ["Sat, 5 June to Sat, 12 June", "5th of June through to 12th of June"],
)
def test_a_stay_with_commas_or_through_to(when: str) -> None:
    """Working: the weekday and its comma do not part a day from its month, and "through to" is
    "to": 5 to 12 June 2027.

    Source: re-review of #429, finding 1.
    """
    assert travel_time(when, TODAY) == days(date(2027, 6, 5), date(2027, 6, 12))


@pytest.mark.parametrize(
    "when",
    [
        "any month but August",
        "outside August",
        "can't travel in August",
        "can\u2019t travel in August",
        "cannot do August",
        "don't want August",
        "do not want to go in August",
    ],
)
def test_more_ways_to_rule_a_month_out(when: str) -> None:
    """Working: August is the only month written and it is ruled out, so there is no month.

    Source: re-review of #429, finding 1; decision 0011 rule 1.
    """
    assert travel_time(when, TODAY) is None


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("we can't do June, so July", middle(2027, 7)),
        ("next year, March", middle(2027, 3)),
        ("sometime warm but June", middle(2027, 6)),
    ],
)
def test_the_month_that_is_left_is_read(when: str, expected: TravelTime) -> None:
    """Working: June is ruled out and July is not; "next year" before a comma is 2027; "but" alone
    rules nothing out.

    Source: re-review of #429, finding 1.
    """
    assert travel_time(when, TODAY) == expected


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("next December 23", days(date(2027, 12, 23))),
        ("23 next December", days(date(2027, 12, 23))),
        ("next 23 December", days(date(2027, 12, 23))),
        ("next December 23 to 28", days(date(2027, 12, 23), date(2027, 12, 28))),
        ("next December 28 to January 3", days(date(2027, 12, 28), date(2028, 1, 3))),
        ("next December 3", days(date(2027, 12, 3))),
        ("December 23", days(date(2026, 12, 23))),
        ("this December 23", days(date(2026, 12, 23))),
        ("23 to 28 December", days(date(2026, 12, 23), date(2026, 12, 28))),
        ("next May 12", days(date(2027, 5, 12))),
        ("12 to 17 next May", days(date(2027, 5, 12), date(2027, 5, 17))),
        ("December 23 next year", days(date(2027, 12, 23))),
        ("23 to 28 December next year", days(date(2027, 12, 23), date(2027, 12, 28))),
        ("next mid December", middle(2027, 12)),
        ("next mid-December", middle(2027, 12)),
    ],
)
def test_next_and_next_year_mean_the_same_with_days(when: str, expected: TravelTime) -> None:
    """Working: today is 22 Dec 2026. "next" with December, the month of today, is December 2027,
    with days as without; May is not the month of today, so "next May" is the coming one, 2027.
    "next year" is 2027. A stay from 28 December into January ends in 2028.

    Source: Codex review of PR #441; issue #429's month rules.
    """
    assert travel_time(when, TODAY) == expected


@pytest.mark.parametrize(
    "when",
    [
        "this December 3",
        "not 12 August",
        "not August 12",
        "except 12 to 17 August",
        "not this December",
        "not next December 23",
        "not this coming May",
    ],
)
def test_a_past_or_ruled_out_date_gives_none(when: str) -> None:
    """Working: 3 December of this year is before 22 Dec 2026, and a date in the past is not moved
    a year when the traveller says "this". The others are ruled out.

    Source: Codex review of PR #441; decision 0011 rule 1.
    """
    assert travel_time(when, TODAY) is None


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("May or June next year", middle(2028, 5)),
        ("12 May or 3 June next year", days(date(2028, 5, 12))),
        ("12 May or 3 June 2029", days(date(2029, 5, 12))),
    ],
)
def test_a_year_after_a_list_counts_with_and_without_days(when: str, expected: TravelTime) -> None:
    """Working: today here is 10 Jan 2027, so "next year" is 2028; the year after the last month of
    a list is the first month's too.

    Source: Codex review of PR #441; issue #429's month rules.
    """
    assert travel_time(when, date(2027, 1, 10)) == expected


@pytest.mark.parametrize(
    ("today", "when", "expected"),
    [
        (TODAY, "December or January 2027", middle(2026, 12)),
        (TODAY, "Dec to Jan 2027", middle(2026, 12)),
        (TODAY, "December or January next year", middle(2026, 12)),
        (date(2027, 1, 5), "December or January next year", middle(2027, 12)),
        (
            date(2027, 1, 5),
            "28 December to 4 January next year",
            days(date(2027, 12, 28), date(2028, 1, 4)),
        ),
        (TODAY, "May or June 2028", middle(2028, 5)),
        (TODAY, "November, December or January 2028", middle(2027, 11)),
        (TODAY, "June to May 2028", middle(2027, 6)),
        (TODAY, "June or May 2028", middle(2028, 6)),
    ],
)
def test_a_year_after_a_list_across_new_year(today: date, when: str, expected: TravelTime) -> None:
    """Working: a year or "next year" (today's year + 1) written after January belongs to January,
    so the December or November before it is one year earlier. "June to May 2028" runs from June
    2027. "June or May 2028" is two choices named out of order, not a run into the next year (May
    is eleven months after June), so both are 2028 and June, the first, is read.

    Source: review of #429's 072d663; issue #429's month rules.
    """
    assert travel_time(when, today) == expected


@pytest.mark.parametrize(
    ("today", "when", "expected"),
    [
        (TODAY, "late May or early June 2028", middle(2028, 5)),
        (TODAY, "May to mid June 2028", middle(2028, 5)),
        (TODAY, "end of May or start of June 2028", middle(2028, 5)),
        (TODAY, "May, or June 2028", middle(2028, 5)),
        (TODAY, "May or perhaps even June 2028", middle(2028, 5)),
        (TODAY, "late December to early January 2028", middle(2027, 12)),
        (TODAY, "May 2027 or June 2028", middle(2027, 5)),
        (TODAY, "May, not August 2028", middle(2027, 5)),
        (TODAY, "June or mid-May 2028", middle(2028, 6)),
        (date(2027, 1, 5), "late May or early June next year", middle(2028, 5)),
        (date(2027, 1, 5), "late May or early June this year", middle(2027, 5)),
    ],
)
def test_a_year_counts_whatever_words_stand_between_months(
    today: date, when: str, expected: TravelTime
) -> None:
    """Working: a year written directly beside a later month is the first month's too, whatever
    words stand between; with two years the first month keeps its own. A December before a January
    of 2028 is in 2027. A ruled-out month brings no year. The hyphen of "mid-May" is not a range.

    Source: review of #429's 80caf2d; issue #429's month rules.
    """
    assert travel_time(when, today) == expected


@pytest.mark.parametrize(
    ("today", "when", "expected"),
    [
        (date(2027, 1, 5), "May this year or June", middle(2027, 5)),
        (date(2027, 1, 5), "May this year", middle(2027, 5)),
        (date(2027, 1, 5), "12 May this year", days(date(2027, 5, 12))),
        (date(2027, 1, 5), "sometime May this year", middle(2027, 5)),
        (date(2027, 1, 5), "March this year or April", middle(2027, 3)),
        (date(2027, 5, 31), "April or May this year", None),
        (TODAY, "may this work?", None),
        (TODAY, "What may I need this year?", None),
        (date(2027, 1, 5), "June, or if not September next year", middle(2028, 6)),
        (TODAY, "not September", None),
    ],
)
def test_this_year_makes_may_a_month_and_if_not_rules_nothing_out(
    today: date, when: str, expected: TravelTime | None
) -> None:
    """Working: "May this year" is the month, not "may this". From 5 Jan 2027 it is May 2027; on
    31 May 2027, April of this year is past. "if not September" offers September, so "next year"
    (2028) is June's too.

    Source: sweep of #429's 895f70b; issue #429's month rules.
    """
    assert travel_time(when, today) == expected


_SWEPT_MONTHS = {
    "January": 1,
    "March": 3,
    "May": 5,
    "June": 6,
    "September": 9,
    "November": 11,
    "December": 12,
}
# The text between the two months, and whether it makes a range. The rules name neither "perhaps
# even" nor "if not": words like these must not lose the year.
_SWEPT_JOINS = {
    " or ": False,
    " to ": True,
    " - ": True,
    ", or ": False,
    " or if not ": False,
    " or perhaps even ": False,
}
_SWEPT_YEARS = ("2028", "next year")
_SWEPT_PARTS = ("", "early ", "mid ", "late ")


def _first_of_two(first: int, second: int, is_range: bool) -> TravelTime:
    """The rule: the year after the second month is 2028 ("next year" from 2027). The first month
    has it too, unless the pair runs into the new year: the second is earlier in the calendar, and
    the two are a range or at most six months apart going forward."""
    runs_over = second < first and (is_range or (second - first) % 12 <= 6)
    return middle(2028 - int(runs_over), first)


def test_a_sweep_of_two_months_and_a_year() -> None:
    """Working: see `_first_of_two`; today is 5 Jan 2027.

    Source: issue #429's month rules; sweep of #429's 895f70b.
    """
    today = date(2027, 1, 5)
    pairs = [(a, b) for a in _SWEPT_MONTHS for b in _SWEPT_MONTHS if a != b]
    cases = list(product(pairs, _SWEPT_JOINS, _SWEPT_YEARS))
    assert len(cases) == 504  # 42 pairs x 6 joins x 2 ways to say the year
    wrong = []
    for index, ((first, second), join, year) in enumerate(cases):
        part = _SWEPT_PARTS[index % 4]
        other = _SWEPT_PARTS[index // 4 % 4]
        when = f"{part}{first}{join}{other}{second} {year}"
        expected = _first_of_two(_SWEPT_MONTHS[first], _SWEPT_MONTHS[second], _SWEPT_JOINS[join])
        if travel_time(when, today) != expected:
            wrong.append(when)
    assert wrong == []


@pytest.mark.parametrize(
    ("today", "when", "passed"),
    [
        (TODAY, "November 2026", "2026-11"),
        (TODAY, "12 May 2026", "2026-05"),
        (TODAY, "12 to 17 May 2026", "2026-05"),
        # The stay is named by the month it starts in.
        (TODAY, "28 October 2026 to 3 November 2026", "2026-10"),
        (TODAY, "January this year", "2026-01"),
        (date(2027, 1, 2), "December 2026", "2026-12"),
        # The month of today has not passed, a day of it that has included.
        (TODAY, "December 2026", None),
        # A day, not a month: the key is the last day of the stay.
        (TODAY, "12 December 2026", "2026-12-12"),
        (TODAY, "28 November to 3 December 2026", "2026-12-03"),
        # With no year, a month is the next one.
        (TODAY, "May", None),
        (date(2027, 1, 2), "December", None),
        (TODAY, "May 2027", None),
        # No month to name.
        (TODAY, "around Easter", None),
        (TODAY, "2025", None),
        (TODAY, "", None),
        (TODAY, None, None),
    ],
)
def test_the_key_of_a_past_date(today: date, when: str | None, passed: str | None) -> None:
    """Working: TODAY is 22 December 2026, so a month of 2026 before December is over, and
    December 2026 is over on 2 January 2027. The stay from 28 November to 3 December ends in the
    month of today.

    Source: the owner's answer of 24 December 2026 (register, "Say it has passed").
    """
    assert passed_key(when, today) == passed
    if passed is not None:
        assert travel_time(when, today) is None


def _asked(
    question: str, month: int | None, trip: TravelTime | None = None
) -> TravelTime | str | None:
    try:
        return month_asked(question, month, TODAY, trip)
    except MonthPassed:
        return "passed"
    except YearNotClear:
        return "unclear"


@pytest.mark.parametrize(
    ("question", "month", "expected"),
    [
        # "Last" directly before the month is plainly past.
        ("What were the holidays last May?", 5, "passed"),
        ("What were the holidays last May?", None, "passed"),
        ("Was it hot last October?", 10, "passed"),
        ("Last May we went. Was it warm?", None, "passed"),
        ("Last May was wet, what about May 2027?", 5, middle(2027, 5)),
        ("Is it warm last May?", 5, "passed"),
        # The month is also named without "last": that one may be the question's.
        ("It rained last May. Is May warm?", 5, middle(2027, 5)),
        ("We went last May and loved it. How warm is May?", 5, middle(2027, 5)),
        ("Last May was lovely. What's May like?", 5, middle(2027, 5)),
        ("Last May was wet. Will May be better?", 5, middle(2027, 5)),
        ("Is May warm? It rained last May.", 5, middle(2027, 5)),
        # Here "last" is not about a past month.
        ("Holidays in the last week of May?", 5, middle(2027, 5)),
        ("Holidays in the last days of October?", 10, middle(2027, 10)),
        ("At last May is coming, any holidays?", 5, middle(2027, 5)),
        ("Is the last May bank holiday busy?", 5, middle(2027, 5)),
        # A past year cut off by a comma may not be the month's.
        ("We loved it last year, October this time?", 10, "unclear"),
        ("Unlike last year, October suits us. Is it warm?", 10, "unclear"),
        ("We went in 2019, October this time?", 10, "unclear"),
        ("We go in 2027, October. Is it warm?", 10, middle(2027, 10)),
        ("Was it warm last year in May?", 5, "passed"),
        ("Was it warm in May last year?", 5, "passed"),
        # With no month asked for, a past first month does not hide a later one.
        ("We went in May 2019. Weather in October 2027?", None, middle(2027, 10)),
        ("We went in May 2019. Weather in October 2027?", 5, "passed"),
        ("Last May was wet. Is October warm?", None, middle(2027, 10)),
        ("We went in May 2019. Is October warm?", None, "passed"),
        ("Porto in May 2019, or October?", None, "passed"),
    ],
)
def test_the_month_a_question_asks_about(
    question: str, month: int | None, expected: TravelTime | str
) -> None:
    """Working: TODAY is 22 December 2026, so the next May and October are in 2027, and May 2019,
    May 2025 and "last May" are over.

    Source: the owner's rule of 24 December 2026 (register): a year is never guessed.
    """
    assert _asked(question, month) == expected


@pytest.mark.parametrize(
    ("question", "trip", "expected"),
    [
        # "Last May" here is not read as a month, so the question is about the trip.
        ("Last May it rained. Will it rain on our trip?", middle(2027, 9), None),
        ("Last May we went. Was it warm?", None, "passed"),
        # A "last" month that is read as one is still past, trip or no trip.
        ("Was it hot last October?", middle(2027, 9), "passed"),
    ],
)
def test_a_last_month_beside_a_trip(
    question: str, trip: TravelTime | None, expected: str | None
) -> None:
    """Working: with no month from the model, None means the trip's month is used (September
    2027 here); "passed" means Layover says it looks ahead.

    Source: the owner's rule of 24 December 2026 (register): a year is never guessed.
    """
    assert _asked(question, None, trip) == expected


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("last year it was May, this year June", middle(2027, 6)),
        ("May last year but June this year", middle(2027, 6)),
        ("we may this year go to Spain", None),
        ("Can we do it May this year?", middle(2027, 5)),
        ("this coming May", middle(2027, 5)),
    ],
)
def test_this_year_after_may_belongs_to_the_right_word(
    when: str, expected: TravelTime | None
) -> None:
    """Working: today is 5 Jan 2027, so "this year" is 2027. "May" of "last year" is over, and
    "this year" is June's. After "we", "may this year go" is the verb. "this coming May" is May
    2027.

    Source: issue #442, its table and first comment.
    """
    assert travel_time(when, date(2027, 1, 5)) == expected


@pytest.mark.parametrize(
    ("question", "month", "trip", "expected"),
    [
        ("Holidays next December?", 12, None, middle(2027, 12)),
        ("Holidays in May or next December?", 12, None, middle(2027, 12)),
        ("Holidays in May or next December?", 5, None, middle(2027, 5)),
        ("Holidays in May or this December?", 12, None, middle(2026, 12)),
        ("Holidays on 3 May or next December 23?", 12, None, days(date(2027, 12, 23))),
        # 3 December 2026 is over, and "this" does not move it a year.
        ("Holidays in May or this December 3?", 12, None, "passed"),
        ("Is it warm this coming May?", 5, middle(2028, 5), middle(2027, 5)),
        ("Is it warm this coming May?", None, middle(2028, 5), middle(2027, 5)),
        ("This coming May I want to go. Is it warm?", 5, middle(2028, 5), middle(2027, 5)),
    ],
)
def test_next_and_coming_say_which_month_is_meant(
    question: str, month: int | None, trip: TravelTime | None, expected: TravelTime | str
) -> None:
    """Working: today is 22 Dec 2026. "next December" is December 2027 whether or not another
    month comes first; "this December" is December 2026; "this coming May" is May 2027, the next
    one to come, even with a trip in May 2028.

    Source: issues #442 and #463.
    """
    assert _asked(question, month, trip) == expected


@pytest.mark.parametrize(
    ("question", "month", "expected"),
    [
        ("What were the holidays last October?", 10, "passed"),
        ("Was it warm last mid May?", 5, "passed"),
        ("Was it warm last mid-May?", None, "passed"),
        ("Was it busy last early June?", 6, "passed"),
        ("The last May we were there it rained. Any holidays?", 5, "passed"),
        ("Is the last May bank holiday busy?", None, middle(2027, 5)),
        ("Is the last early May bank holiday busy?", 5, middle(2027, 5)),
        ("Is the last May weekend busy?", 5, middle(2027, 5)),
        # "last" as a verb.
        ("Does the season last May to October?", 5, middle(2027, 5)),
        ("Will the rains last October to December?", None, middle(2027, 10)),
        ("Where did you go last May to June?", 5, "passed"),
        ("At long last October is here. Any holidays?", 10, middle(2027, 10)),
        # "Is May" names the month.
        ("It rained last October. Is May warm?", None, middle(2027, 5)),
        ("It rained last October. Is May warm?", 5, middle(2027, 5)),
        # The verb "may" is not a second naming of the month.
        ("Was it hot last May? I may go again.", 5, "passed"),
        ("Was it hot last May? I may go again.", None, "passed"),
        ("Was it hot last May? May I ask again?", 5, "passed"),
    ],
)
def test_more_ways_to_say_a_past_month_or_not(
    question: str, month: int | None, expected: TravelTime | str
) -> None:
    """Working: today is 22 Dec 2026, so "last" May, June and October are over, and the next May
    and October are in 2027.

    Source: issues #442 and #463, with their comments; the owner's answer on "The last May bank
    holiday" (the coming May).
    """
    assert _asked(question, month) == expected


@pytest.mark.parametrize(
    "text", ["last mid may " * 500, "i may this year go " * 300, "last may to june " * 2000]
)
def test_a_long_question_is_quick(text: str) -> None:
    """Working: a question has no length limit here, so it must still be read well under a
    second.

    Source: pre-push review of #429, finding 2.
    """
    started = time.perf_counter()
    _asked(text, None)
    assert time.perf_counter() - started < 0.5


@pytest.mark.parametrize(
    ("question", "month", "expected"),
    [
        # "do", "can" or "will" earlier in the sentence does not make "last" a verb.
        ("Can you tell me what the holidays were last October to December?", 10, "passed"),
        ("Can you tell me what the weather was like last May to June?", 5, "passed"),
        ("Do you have the holidays for last October to December", 10, "passed"),
        ("Will it be as warm as last May to June?", 5, "passed"),
        ("Do ferries run like last May to June?", 5, "passed"),
        ("Does the ferry run last May to June?", 5, "passed"),
        ("Do you have weather for last May to June?", 5, "passed"),
        ("Will you check the weather last May to June?", 5, "passed"),
        ("What did it do last May to June?", 5, "passed"),
        # "does", a short subject, "last".
        ("Will the snow last March to April?", 3, middle(2027, 3)),
        ("Does the season last mid-May to mid-October?", 5, middle(2027, 5)),
        ("Does the season last mid-May to mid-October?", None, middle(2027, 5)),
        ("Does the season last late May to early October?", 5, middle(2027, 5)),
        ("Does the snow last late November to mid March?", None, middle(2027, 11)),
        ("Will the warm weather last late September?", 9, middle(2027, 9)),
        ("Was it warm last mid-May to mid-June?", 5, "passed"),
        # "The last May" is past only when a pronoun follows.
        ("Is the last May half term busy?", 5, middle(2027, 5)),
        ("Is the last September ferry running?", 9, middle(2027, 9)),
        ("Is the last June Saturday a holiday?", 6, middle(2027, 6)),
        ("Is the last May long weekend busy?", 5, middle(2027, 5)),
        ("Are the last October days warm?", 10, middle(2027, 10)),
        ("Is the last-May bank holiday busy?", 5, middle(2027, 5)),
        ("The last October we could get flights", 10, "passed"),
        # "Is May" names the month at the start of a clause or in a question.
        ("How warm is May?", None, middle(2027, 5)),
        ("It rained last October. How warm is May?", None, middle(2027, 5)),
        # "It" after "do" or "repeat" is the thing done, so "May" and "March" are months.
        ("We want to do it May next year we think", 5, middle(2027, 5)),
        ("We want to repeat it March next year like before", 3, middle(2027, 3)),
        ("It was hot last May. Is it May that is best?", 5, middle(2027, 5)),
    ],
)
def test_the_new_rules_keep_to_their_own_shapes(
    question: str, month: int | None, expected: TravelTime | str
) -> None:
    """Working: today is 22 Dec 2026, so "last" May, June and October are over, and the next
    March, May, June, September, October and November are in 2027.

    Source: review round 1 of the #442 and #463 change; the readings of `origin/main` at 51e61fc.
    """
    assert _asked(question, month) == expected


@pytest.mark.parametrize(
    ("today", "when", "expected"),
    [
        # "coming" is not part of the month after people.
        (TODAY, "Some friends coming may need a cot", None),
        (TODAY, "My mum is coming may I add her?", None),
        (TODAY, "The people coming may want a pool", None),
        (TODAY, "How about coming May?", middle(2027, 5)),
        (TODAY, "In the coming May", middle(2027, 5)),
        # At the start, "coming" is about May only when nothing follows it: else "may" is the verb.
        (TODAY, "Coming May?", middle(2027, 5)),
        (TODAY, "Coming May, is it warm?", middle(2027, 5)),
        (TODAY, "Coming may not be possible until June", middle(2027, 6)),
        (TODAY, "Coming may depend on work, so June", middle(2027, 6)),
        (TODAY, "Coming may be easier in June", middle(2027, 6)),
        # "Is it May" asks about the month, whoever comes after it.
        (TODAY, "Is it May next year we are going?", middle(2027, 5)),
        (TODAY, "Is it May 2028 we are going?", middle(2028, 5)),
        (TODAY, "Is it May we are going?", middle(2027, 5)),
        (TODAY, "So is it May next year we are going?", middle(2027, 5)),
        (TODAY, "Isn't it May next year we are going?", middle(2027, 5)),
        (TODAY, "Going with the kids, is it May next year they are off?", middle(2027, 5)),
        (TODAY, "It may next year be cheaper, so June", middle(2027, 6)),
        (TODAY, "Whatever it is it may rain in June", middle(2027, 6)),
        (TODAY, "What time is it, may I ask?", None),
        # "coming" rules a month out only in "not this coming May".
        (TODAY, "Grandma isn't coming in June", middle(2027, 6)),
        (TODAY, "The kids are not coming this June", middle(2027, 6)),
        (TODAY, "Grandma isn't coming June", middle(2027, 6)),
        # "is" before May or March inside a sentence does not name a month.
        (TODAY, "My wife's name is May and we want somewhere warm", None),
        (TODAY, "Our budget is march madness", None),
        # A month of last year is dropped only when "last year" is its own.
        (
            date(2027, 1, 5),
            "We booked last year for June and my passport expires in October this year",
            middle(2027, 6),
        ),
        (
            TODAY,
            "We moved our trip from last year to June, my passport expires in October next year",
            middle(2027, 6),
        ),
        (
            TODAY,
            "Rebooked from last year for May 12, passport runs out October next year",
            days(date(2027, 5, 12)),
        ),
        (date(2027, 1, 5), "Like last year June, returning in July this year", middle(2027, 7)),
        (
            date(2027, 1, 5),
            "We loved it last year so 28 May, home by 3 June this year",
            days(date(2027, 5, 28)),
        ),
    ],
)
def test_the_brief_keeps_its_reading(today: date, when: str, expected: TravelTime | None) -> None:
    """Working: from 22 Dec 2026 and 5 Jan 2027 alike, the next May, June and July are in 2027. A
    verb "may" or "march" names no month.

    Source: review round 1 of the #442 and #463 change; the readings of `origin/main` at 51e61fc.
    """
    assert travel_time(when, today) == expected


@pytest.mark.parametrize(
    ("today", "question", "month", "expected"),
    [
        (TODAY, "Shops open this December 1 or December 28?", 12, days(date(2026, 12, 28))),
        (
            date(2027, 1, 5),
            "Is it open this January 2 or this January 8?",
            1,
            days(date(2027, 1, 8)),
        ),
        (
            date(2027, 1, 5),
            "Is it busy this January 2? What about later in January?",
            1,
            middle(2027, 1),
        ),
    ],
)
def test_a_past_day_does_not_hide_a_later_one(
    today: date, question: str, month: int, expected: TravelTime
) -> None:
    """Working: 1 December 2026 is before 22 December 2026 and the 28th is not; 2 January 2027 is
    before 5 January 2027, and the 8th and January itself are not.

    Source: re-review of the #442 and #463 change, N1.
    """
    assert month_asked(question, month, today) == expected


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        ("Last year May to June, this year July", middle(2027, 7)),
        ("Last year in May and June it rained. September this year?", middle(2027, 9)),
        ("Last year May or June, this year July", middle(2027, 7)),
        # A joined month with its own "this year" stays.
        ("May last year and June this year", middle(2027, 6)),
    ],
)
def test_months_joined_to_one_of_last_year_go_with_it(when: str, expected: TravelTime) -> None:
    """Working: today is 5 Jan 2027, so "this year" is 2027.

    Source: re-review of the #442 and #463 change, N2.
    """
    assert travel_time(when, date(2027, 1, 5)) == expected


@pytest.mark.parametrize(
    "when",
    [
        "Can we move it may next year we have time",
        "We can take it May next year we think",
        "Can we have it may next year we have time",
        "We want it May next year we think",
        "Is it May next year that the festival is on?",
    ],
)
def test_it_as_an_object_leaves_may_a_month(when: str) -> None:
    """Working: today is 22 Dec 2026, so May "next year" is May 2027.

    Source: re-review of the #442 and #463 change, N4; the reading of `origin/main` at 51e61fc.
    """
    assert travel_time(when, TODAY) == middle(2027, 5)
    assert _asked(when, 5) == middle(2027, 5)
