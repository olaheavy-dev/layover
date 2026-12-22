"""The brief's "when" as a month and a day, read by tested code and never a model (spec 6b.4).

The traveller's words are read for a month name and, beside it, days and a year. Words that give no
month ("sometime warm") give None: nothing is guessed (decision 0011, rule 1).

- A month with no year means the next one; the month of today means this year. "next" with the
  month of today means a year from now.
- A day with no year that is already past means next year.
- With no days, the day is the 15th, the middle of the month, and `dates_set` is False.
- "may" and "march" are months only when written as one: after in, of, mid, early, late, this,
  next, until or to, beside a day or a year, joined to another month, or on their own.
- Dates that cannot be ("31 June", "17 to 12 May") keep only the month.
- A month or date in a past year gives None.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MONTHS: dict[str, int] = {
    name: number
    for number, names in enumerate(
        (
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sept", "sep"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ),
        start=1,
    )
    for name in names
}
# The two month names that are also everyday verbs.
_ALSO_VERBS = frozenset({"may", "march"})
_BEFORE_A_MONTH = frozenset({"in", "of", "mid", "early", "late", "this", "next", "until", "to"})
_RANGE = frozenset({"to", "until", "till", "-", "\u2013", "\u2014"})
_JOINS_MONTHS = _RANGE | {"or", "and", "/"}
# A number before one of these counts nights or people, not a day of the month.
_UNITS = frozenset(
    {
        "night",
        "nights",
        "week",
        "weeks",
        "day",
        "days",
        "adult",
        "adults",
        "people",
        "person",
        "child",
        "children",
        "kids",
        "am",
        "pm",
    }
)
_TOKEN = re.compile(r"£|\d+(?:st|nd|rd|th)?\b|\d+|[a-z]+|[^\sa-z0-9]")
_DAY = re.compile(r"(\d{1,2})(?:st|nd|rd|th)?")
_YEAR = re.compile(r"20\d\d")
MIDDLE_DAY = 15


@dataclass(frozen=True)
class TravelTime:
    year: int
    month: int
    day: date
    last_day: date | None
    dates_set: bool


@dataclass(frozen=True)
class _Mention:
    """One month name and the days written beside it. `start` and `end` are the token positions
    of the whole phrase."""

    at: int
    month: int
    first: int | None
    last: int | None
    start: int
    end: int


def month_key(when: TravelTime | None) -> str | None:
    """The travel time as text: "2027-05", or ISO days ("2027-05-12/2027-05-17") with dates."""
    if when is None:
        return None
    if not when.dates_set:
        return f"{when.year:04d}-{when.month:02d}"
    if when.last_day is None:
        return when.day.isoformat()
    return f"{when.day.isoformat()}/{when.last_day.isoformat()}"


def travel_time(when: str | None, today: date) -> TravelTime | None:
    """The first month written in `when`, with its days; None when there is none."""
    tokens = _TOKEN.findall((when or "").lower())
    mentions = _months_written(tokens)
    if not mentions:
        return None
    first = mentions[0]
    second = mentions[1] if len(mentions) > 1 else None
    if first.first is None:
        return _month_only(tokens, first, today)
    if first.last is not None:
        return _dates(tokens, first, first.first, first.last, first, today)
    if second is not None and second.first is not None and _is_range(tokens, first, second):
        return _dates(tokens, first, first.first, second.first, second, today)
    return _dates(tokens, first, first.first, None, first, today)


def _token(tokens: list[str], at: int) -> str:
    return tokens[at] if 0 <= at < len(tokens) else ""


def _day_at(tokens: list[str], at: int) -> int | None:
    found = _DAY.fullmatch(_token(tokens, at))
    if found is None or not 1 <= int(found[1]) <= 31:
        return None
    if _token(tokens, at - 1) == "£" or _token(tokens, at + 1) in _UNITS:
        return None
    return int(found[1])


def _mention(tokens: list[str], at: int) -> _Mention:
    """The days beside the month name at `at`: before it ("12 to 17 May") or after it
    ("May 12 to 17")."""
    month = MONTHS[tokens[at]]
    ranges = _RANGE | ({"and"} if "between" in tokens else set())
    before = at - 2 if _token(tokens, at - 1) == "of" else at - 1
    if (day := _day_at(tokens, before)) is not None:
        other = _day_at(tokens, before - 2)
        if (
            other is not None
            and _token(tokens, before - 1) in ranges
            and _token(tokens, before - 3) not in MONTHS
        ):
            return _Mention(at, month, other, day, before - 2, at + 1)
        return _Mention(at, month, day, None, before, at + 1)
    if (day := _day_at(tokens, at + 1)) is not None:
        other = _day_at(tokens, at + 3)
        if (
            other is not None
            and _token(tokens, at + 2) in ranges
            and _token(tokens, at + 4) not in MONTHS
        ):
            return _Mention(at, month, day, other, at, at + 4)
        return _Mention(at, month, day, None, at, at + 2)
    return _Mention(at, month, None, None, at, at + 1)


def _months_written(tokens: list[str]) -> list[_Mention]:
    found = [_mention(tokens, at) for at, token in enumerate(tokens) if token in MONTHS]
    counted = {m.at for m in found if _written_as_a_month(tokens, m)}
    # "May or June": joined to a month that counts, it counts too.
    for _ in found:
        for one in found:
            for two in found:
                between = tokens[one.at + 1 : two.at]
                joined = len(between) == 1 and between[0] in _JOINS_MONTHS
                if joined and (one.at in counted or two.at in counted):
                    counted |= {one.at, two.at}
    return [m for m in found if m.at in counted]


def _written_as_a_month(tokens: list[str], mention: _Mention) -> bool:
    name = tokens[mention.at]
    if name not in _ALSO_VERBS or mention.first is not None:
        return True
    before = mention.at - 2 if _token(tokens, mention.at - 1) == "-" else mention.at - 1
    if _token(tokens, before) in _BEFORE_A_MONTH:
        return True
    if any(_YEAR.fullmatch(_token(tokens, at)) for at in (mention.at - 1, mention.at + 1)):
        return True
    return [t for t in tokens if t.isalnum()] == [name]


def _is_range(tokens: list[str], first: _Mention, second: _Mention) -> bool:
    between = [
        t
        for t in tokens[first.end : second.start]
        if not _YEAR.fullmatch(t) and t not in (",", "the")
    ]
    return len(between) == 1 and between[0] in _RANGE


def _year_in(tokens: list[str], start: int, end: int) -> int | None:
    return next((int(t) for t in tokens[start:end] if _YEAR.fullmatch(t)), None)


def _year_of(tokens: list[str], mention: _Mention) -> int | None:
    """The year written after the month, else the one before it."""
    after = _year_in(tokens, mention.at + 1, len(tokens))
    if after is not None:
        return after
    return _year_in(tokens[::-1], len(tokens) - mention.at, len(tokens))


def _next_year_of(month: int, today: date) -> int:
    return today.year if month >= today.month else today.year + 1


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _month_only(tokens: list[str], mention: _Mention, today: date) -> TravelTime | None:
    month = mention.month
    year = _year_of(tokens, mention)
    if year is None:
        year = _next_year_of(month, today)
        if _token(tokens, mention.at - 1) == "next" and (year, month) == (today.year, today.month):
            year += 1
    elif (year, month) < (today.year, today.month):
        return None
    return TravelTime(
        year=year, month=month, day=date(year, month, MIDDLE_DAY), last_day=None, dates_set=False
    )


def _dates(
    tokens: list[str],
    start: _Mention,
    start_day: int,
    last: int | None,
    end: _Mention,
    today: date,
) -> TravelTime | None:
    crosses_new_year = end.month < start.month
    year = _year_of(tokens, start)
    # A year written only after a stay into January belongs to its end.
    if crosses_new_year and _year_in(tokens, start.at + 1, end.at) is None and year is not None:
        year -= 1
    given = year is not None
    if year is None:
        year = _next_year_of(start.month, today)
        this_year = _date(year, start.month, start_day)
        if this_year is not None and this_year < today:
            year += 1
    first_day = _date(year, start.month, start_day)
    if first_day is None:
        return _month_only(tokens, start, today)
    last_day = None
    if last is not None:
        last_day = _date(year + int(crosses_new_year), end.month, last)
        if last_day is None or last_day < first_day:
            return _month_only(tokens, start, today)
    if given and (last_day or first_day) < today:
        return None
    return TravelTime(
        year=first_day.year,
        month=first_day.month,
        day=first_day,
        last_day=None if last_day == first_day else last_day,
        dates_set=True,
    )
