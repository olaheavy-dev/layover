"""The brief's "when" as a month and a day, read by tested code and never a model (spec 6b.4).

The traveller's words are read for a month name and, beside it, days and a year. Words that give no
month ("sometime warm") give None: nothing is guessed (decision 0011, rule 1).

- A month with no year means the next one; the month of today means this year. "next" with the
  month of today means a year from now, with days or without, and "next year" means the year
  after today's. "this" with the month of today means this year, so a day already past gives None.
- A day with no year that is already past means next year.
- With no days, the day is the 15th, the middle of the month, and `dates_set` is False. So it is
  when days are written but it is not clear which ("12 and 17 May").
- A number that counts people, nights or money is not a day, and a year counts only directly
  beside the month or the date.
- "may" and "march" are months only when written as one: after "in", "for", "around" and the
  like, beside a day or a year, joined to another month, at the start or on their own. Before a
  pronoun or a verb they are verbs. Straight after a pronoun, "may this year go" is one too.
- "This coming May" is the next May to come.
- "Is" names May or March only at the start of a clause or in a question ("is May warm").
- In "last year May, this year June", June is meant: the month of last year is over.
- A month the traveller rules out ("except August") is not read.
- Dates that cannot be ("31 June", "17 to 12 May") keep only the month.
- A month or date in a past year gives None.
- Text longer than 200 characters is not read.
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
_BEFORE_A_MONTH = frozenset(
    {
        "in",
        "of",
        "mid",
        "early",
        "late",
        "this",
        "next",
        "until",
        "to",
        "around",
        "about",
        "during",
        "for",
        "maybe",
        "between",
        "from",
        "since",
        "by",
    }
)
# After these, "may" is the month even when a verb follows ("in May I want to go").
_SURELY_BEFORE_A_MONTH = frozenset(
    {
        "in",
        "of",
        "mid",
        "early",
        "late",
        "around",
        "about",
        "during",
        "until",
    }
)
# Before one of these, "may" and "march" are verbs.
_SUBJECT_OR_VERB = frozenset(
    {
        "i",
        "we",
        "you",
        "they",
        "he",
        "she",
        "it",
        "be",
        "have",
        "need",
        "want",
        "bring",
        "go",
        "take",
        "get",
        "see",
        "visit",
        "travel",
        "work",
        "not",
        "also",
        "there",
        "this",
        "that",
        "do",
        "come",
        "join",
        "stay",
        "book",
        "change",
        "know",
        "ask",
        "prefer",
        "like",
        "suit",
        "depend",
        "happen",
        "well",
    }
)
_PRONOUNS = frozenset({"i", "we", "you", "they", "he", "she", "it"})
# "It" after one of these is the thing done, not who "may" ("do it May next year").
_TAKE_IT = frozenset({"do", "book", "repeat", "visit", "make", "move", "take", "have", "want"})
# Words that may stand between "next", "this" or "last" and the month ("last mid May").
_PART_WORDS = frozenset({"mid", "early", "late"})
_PART_OF_MONTH = _PART_WORDS | {"-"}
# "Does the season last May to October": one of these, a short subject, then the verb "last".
_ASKS_HOW_LONG = frozenset({"does", "do", "will", "would", "can"})
_MOST_SUBJECT_WORDS = 3
# The subject ends with one of these: something that goes on for a time.
_THINGS_THAT_LAST = frozenset(
    {"it", "season", "snow", "rain", "rains", "weather", "heat", "festival", "festivals"}
)
# And none of these is in it: "do you have weather for last May" is about the past.
_NOT_IN_A_SUBJECT = frozenset(
    {"you", "me", "us", "i", "we", "they", "as", "like", "for", "of", "about", "have", "tell"}
)
# "Coming May" names the month only after one of these, or at the start of a clause.
_BEFORE_COMING = frozenset({"this", "about", "in", "for"})
# "Is May warm?" and "how warm is May" name the month; "my name is May" does not.
_QUESTION_WORDS = frozenset({"how", "what", "when", "where", "why"})
# "We went last year in May": the words that may stand between "last year" and its month.
_AFTER_LAST_YEAR = frozenset({"it", "was", "we", "went", "in", "were", "there"})
_SENTENCE_ENDS = frozenset({".", "?", "!", ";"})
_RANGE = frozenset({"to", "until", "till", "through", "thru", "-", "\u2013", "\u2014"})
_LIST = frozenset({"and", "or", ",", "&", "+", "/"})
_JOINS_MONTHS = _RANGE | _LIST | {"nor"}
_RULES_OUT = frozenset(
    {"not", "cannot", "never", "except", "avoid", "avoiding", "excluding", "outside"}
)
# "any month but August": "but" rules a month out only after one of these.
_ANY_TIME = frozenset({"month", "months", "time", "anytime", "anything"})
# Words that may stand between what rules a month out and the month ("don't want to go in May").
_BETWEEN_NOT_AND_MONTH = frozenset(
    {
        "in",
        "for",
        "during",
        "to",
        "do",
        "go",
        "going",
        "travel",
        "travelling",
        "traveling",
        "want",
        "be",
        "get",
        "away",
        "come",
        "make",
        "manage",
        "next",
        "this",
    }
)
_MOST_WORDS_BETWEEN = 5
_WEEKDAYS = frozenset(
    {
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
        "mon",
        "tue",
        "tues",
        "wed",
        "thu",
        "thur",
        "thurs",
        "fri",
        "sat",
        "sun",
    }
)
# A number before one of these counts nights, people or money, not a day of the month.
_UNITS = frozenset(
    {
        "night",
        "nights",
        "nts",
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
        "infant",
        "infants",
        "baby",
        "babies",
        "teen",
        "teens",
        "teenagers",
        "couples",
        "guests",
        "traveller",
        "travellers",
        "traveler",
        "travelers",
        "am",
        "pm",
        "pounds",
        "euro",
        "euros",
        "dollars",
        "gbp",
        "eur",
        "usd",
        "grand",
        "k",
    }
)
_TOKEN = re.compile(r"£|\d+(?:st|nd|rd|th)?\b|\d+|[a-z]+|[^\sa-z0-9]")
_DAY = re.compile(r"(\d{1,2})(?:st|nd|rd|th)?")
_YEAR = re.compile(r"20\d\d")
_SHORT_YEAR = re.compile(r"\d\d")
_SAYS_WHICH_YEAR = frozenset(
    {"next", "this", "last", "following", "coming", "previous", "same", "that"}
)
# In a question, a number before one of these is a height, a distance or money, not a year.
_NOT_YEARS = frozenset(
    {
        "m",
        "metre",
        "metres",
        "meter",
        "meters",
        "km",
        "kilometre",
        "kilometres",
        "kilometer",
        "kilometers",
        "ft",
        "foot",
        "feet",
        "mile",
        "miles",
        "steps",
        "yen",
        "kr",
        "krone",
        "kroner",
        "krona",
        "kronor",
        "koruna",
        "baht",
        "lira",
        "zloty",
        "forint",
        "dirham",
        "dirhams",
        "rand",
        "rupee",
        "rupees",
        "peso",
        "pesos",
        "franc",
        "francs",
        "yuan",
        "won",
        "dong",
        "lev",
        "lei",
        "quid",
        "pence",
        "cents",
    }
)
MAX_LENGTH = 200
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
    of the whole phrase. `unclear`: days are written, but not which one is meant."""

    at: int
    month: int
    first: int | None
    last: int | None
    start: int
    end: int
    unclear: bool = False


def month_key(when: TravelTime | None) -> str | None:
    """The travel time as text: "2027-05", or ISO days ("2027-05-12/2027-05-17") with dates."""
    if when is None:
        return None
    if not when.dates_set:
        return f"{when.year:04d}-{when.month:02d}"
    if when.last_day is None:
        return when.day.isoformat()
    return f"{when.day.isoformat()}/{when.last_day.isoformat()}"


def travel_time(when: str | None, today: date, *, keep_past: bool = False) -> TravelTime | None:
    """The first month written in `when`, with its days; None when there is none, and, unless
    `keep_past`, when the year said makes it a past one."""
    if when is None or len(when) > MAX_LENGTH:
        return None
    tokens = _tidy(_TOKEN.findall(when.lower()))
    mentions = _without_last_years(tokens, _months_written(tokens))
    if not mentions:
        return None
    first = mentions[0]
    second = mentions[1] if len(mentions) > 1 else None
    if first.first is None:
        return _month_only(tokens, mentions, today, keep_past)
    if first.last is not None:
        return _dates(tokens, mentions, first.first, first.last, first, today, keep_past)
    if second is not None and second.first is not None and _is_range(tokens, first, second):
        return _dates(tokens, mentions, first.first, second.first, second, today, keep_past)
    return _dates(tokens, mentions, first.first, None, first, today, keep_past)


def passed_key(when: str | None, today: date) -> str | None:
    """Why `when` gives no travel time although it names a month, written like `month_key`:
    "2026-05" when that month is over (the stay ended before the month of today), and the stay's
    last day, "2026-12-12", when only the days are over. None otherwise."""
    if travel_time(when, today) is not None:
        return None
    read = travel_time(when, today, keep_past=True)
    if read is None:
        return None
    end = read.last_day or read.day
    if (end.year, end.month) >= (today.year, today.month):
        return end.isoformat()
    return f"{read.year:04d}-{read.month:02d}"


class YearNotClear(Exception):
    """The text says a year, but not beside the month asked about, or only a past one."""


class MonthPassed(YearNotClear):
    """Every time the month asked about is named, it has its own year and is past, its month or
    its day."""


def years_of_a_stay(stay: TravelTime | None) -> dict[int, int]:
    """The year of each month the stay is in: {12: 2028, 1: 2029} over a new year."""
    if stay is None:
        return {}
    last = stay.last_day or stay.day
    years: dict[int, int] = {}
    year, month = stay.year, stay.month
    while (year, month) <= (last.year, last.month) and month not in years:
        years[month] = year
        year, month = (year, month + 1) if month < 12 else (year + 1, 1)
    return years


# "At (long) last May" is not about a May that is over, and neither is "the last May bank
# holiday". "The last May we were there" is: a pronoun follows.
_A_MONTH_NEXT = rf"(?:(?:early|mid|late)[\s-]+)?(?:{'|'.join(MONTHS)})\b"
_NOT_THE_PAST_ONE = re.compile(
    rf"\b(?:(at(?: long)?) last\b(?=\s+{_A_MONTH_NEXT})"
    rf"|(the) last\b(?=\s+{_A_MONTH_NEXT}(?!\s+(?:i|we|you|they|he|she|it)\b)))"
)


def month_asked(
    text: str, month: int | None, today: date, trip: TravelTime | None = None
) -> TravelTime | None:
    """`month` as `text` says it, or its first month when `month` is None. For a question, which
    may name several months: "May or October 2028" does not say whether May is in 2028 too, any
    more than "June? My passport expires in March 2028" does for June. So a year counts only when
    it is written beside the month (the owner's rule, register, 24 Dec 2026).

    - The month has its own year: that one; the first not past, if it is named more than once.
    - Each time it is named it is past, by its own year or by "last" directly before it:
      MonthPassed. "Last" counts across "mid", "early" and "late", and is a verb in "does the
      season last May to October". "The last May" counts only before a pronoun.
    - The text says a year somewhere else: YearNotClear, never a guess.
    - The text says no year: the trip's year when `trip` is in that month (the owner's rule, same
      day) and no "this" or "next" says which one, else the next such month. None when it names
      no month.

    "Last May" counts as past only when May is nowhere named without "last". With no `month`, a
    past one does not hide a later one that can be answered, and a "last" month not read as one
    is left to the trip's."""
    tokens = _tidy(_TOKEN.findall(_NOT_THE_PAST_ONE.sub(r"\1\2", text.lower())))
    mentions = _months_written(tokens)
    # "last May", which is not always read as a month: "Last May we went".
    lasts = {at for at, token in enumerate(tokens) if token in MONTHS and _says_last(tokens, at)}

    def asked(month: int | None) -> TravelTime | None:
        return _month_asked(text, tokens, mentions, lasts, month, today, trip)

    if month is not None:
        return asked(month)
    read = {mention.at for mention in mentions}
    if trip is not None:
        lasts &= read  # "Last May it rained": the question is about the trip
    named = [MONTHS[tokens[at]] for at in sorted(lasts | read)]
    passed = False
    for one in dict.fromkeys(named):
        try:
            return asked(one)
        except MonthPassed:
            passed = True
        except YearNotClear:
            if not passed:
                raise
    if passed:
        raise MonthPassed
    return asked(None)


def _month_asked(
    text: str,
    tokens: list[str],
    mentions: list[_Mention],
    lasts: set[int],
    month: int | None,
    today: date,
    trip: TravelTime | None,
) -> TravelTime | None:
    """`month_asked` for one month, or for a text that names none."""
    # "It rained last May. Is May warm?": the other May may be the question's.
    if month is not None and any(
        MONTHS.get(token) == month
        and not _says_last(tokens, at)
        # "I may go again" does not name May; "Will May be better?" does.
        and not _is_a_verb_beside_a_pronoun(tokens, at)
        for at, token in enumerate(tokens)
    ):
        lasts = set()
    said = [mention for mention in mentions if mention.month == month]
    # The times it is named: as a month, or after "last" where it was not read as one.
    others = {at for at in lasts if MONTHS[tokens[at]] == month} - {m.at for m in said}
    passed = len(others)
    # Built once for all the mentions: a mention's own end is never before its own start.
    follows = {at for other in mentions for at in (other.end, other.end + 1)}
    for mention in said:
        year = _year_of_its_own(tokens, follows, mention, today)
        if year is None:
            passed += mention.at in lasts
            continue
        # The first month may start a stay that ends in another ("28 May 2028 to 3 June 2028").
        whole = travel_time(text, today) if mention is mentions[0] else None
        if whole is not None and (whole.year, whole.month) == (year, mention.month):
            return whole
        when = travel_time(f"{_phrase(tokens, mention)} {year}", today)
        if when is not None:
            return when
        # A past day of this month is past too.
        passed += (year, mention.month) <= (today.year, today.month)
    if passed and passed == len(said) + len(others):
        raise MonthPassed
    if _says_a_year(tokens):
        raise YearNotClear
    if month is None:
        return None
    when = travel_time(text, today)
    if when is None or when.month != month:
        name = next(name for name, number in MONTHS.items() if number == month)
        phrases = [_phrase(tokens, mention) for mention in said] or [f"in {name}"]
        # A past day does not hide a later one: "this December 1 or December 28".
        readings = (travel_time(phrase, today) for phrase in phrases)
        when = next((reading for reading in readings if reading is not None), None)
        # "this December 3", after the 3rd.
        if when is None and any(passed_key(phrase, today) is not None for phrase in phrases):
            raise MonthPassed
    if any(_says(tokens, mention, word) for mention in said for word in ("next", "this", "coming")):
        return when
    year = years_of_a_stay(trip).get(month)
    return when if when is None or year is None else _in_year(when, year)


def _in_year(when: TravelTime, year: int) -> TravelTime:
    """The same days in another year; the month alone when a day is not in it (29 February)."""
    first = _date(year, when.month, when.day.day)
    last = when.last_day
    moved = last and _date(last.year + year - when.year, last.month, last.day)
    if first is None or (last is not None and moved is None):
        return TravelTime(year, when.month, date(year, when.month, MIDDLE_DAY), None, False)
    return TravelTime(year, when.month, first, moved, when.dates_set)


def _phrase(tokens: list[str], mention: _Mention) -> str:
    """The month and its days, on their own, with the "next" or "this" said of them: "in october",
    "3 october", "next december"."""
    words = " ".join(tokens[mention.start : mention.end])
    for word in ("next", "this"):
        if _says(tokens, mention, word) and word not in words.split():
            return f"{word} {words}"
    return f"in {words}" if mention.first is None and not mention.unclear else words


def _year_of_its_own(
    tokens: list[str], follows: set[int], mention: _Mention, today: date
) -> int | None:
    """The year directly after the month or its days ("October 2028", "October in 2028", "October
    next year"), else directly before it, unless that one directly follows another month, or
    is a past one across a comma. `follows` holds the positions directly after each month."""
    after = mention.end + (_token(tokens, mention.end) in (",", "of", "in"))
    before = mention.start - 1
    before -= _token(tokens, before) in (",", "in")
    year = _year_written(tokens, after, after, today)
    if year is not None or follows & {before, before - 1}:
        return year
    year = _year_written(tokens, before, before - 1, today)
    # "We went in 2019, October this time": across a comma a past year may be about something
    # else, so it is not the month's own.
    comma = _token(tokens, mention.start - 1) == ","
    if year is not None and comma and (year, mention.month) < (today.year, today.month):
        return None
    return year


def _year_written(tokens: list[str], at: int, words_at: int, today: date) -> int | None:
    """The year at `at`, or the one "next", "this" or "last year" at `words_at` means."""
    if (year := _trip_year_at(tokens, at)) is not None:
        return year
    words = tokens[max(words_at, 0) : words_at + 2]
    for word, offset in (("next", 1), ("this", 0), ("last", -1)):
        if words == [word, "year"]:
            return today.year + offset
    return None


def _trip_year_at(tokens: list[str], at: int) -> int | None:
    if _token(tokens, at - 1) in ("€", "$") or _token(tokens, at + 1) in _NOT_YEARS:
        return None
    return _year_at(tokens, at)


def _says_a_year(tokens: list[str]) -> bool:
    """Whether a year is said anywhere. "Our 3 year old" says none."""
    return any(
        _trip_year_at(tokens, at) is not None
        or (
            token == "year"  # noqa: S105 - a word of the text
            and (_token(tokens, at - 1) in _SAYS_WHICH_YEAR or _token(tokens, at + 1) == "after")
        )
        for at, token in enumerate(tokens)
    )


def _token(tokens: list[str], at: int) -> str:
    return tokens[at] if 0 <= at < len(tokens) else ""


def _tidy(tokens: list[str]) -> list[str]:
    """Without the words that sit between a day and its month ("the", a weekday before a day,
    "of" before a month), with "through to" as "to", "n't" as "not" and "'27" as 2027."""
    words: list[str] = []
    for token in tokens:
        if token == "the":  # noqa: S105 - a word of the text
            continue
        apostrophe = bool(words) and words[-1] in ("'", "\u2019")
        if apostrophe and _SHORT_YEAR.fullmatch(token):
            words[-1] = f"20{token}"
        elif apostrophe and token == "t" and len(words) > 1:  # noqa: S105 - a word of the text
            words[-2:] = ["not"]
        elif words and token == "to" and words[-1] in ("through", "thru"):  # noqa: S105
            words[-1] = token
        else:
            words.append(token)
    kept: list[str] = []
    skip_comma = False
    for at, token in enumerate(words):
        if skip_comma:
            skip_comma = False
            continue
        if token in _WEEKDAYS:
            comma = _token(words, at + 1) == ","
            if _DAY.fullmatch(_token(words, at + 1 + comma)):
                skip_comma = comma
                continue
        before_a_month = _token(words, at + 1) in MONTHS
        day_behind = bool(kept) and _DAY.fullmatch(kept[-1]) is not None
        if token == "of" and before_a_month and day_behind:  # noqa: S105 - a word of the text
            continue
        kept.append(token)
    return kept


def _day_at(tokens: list[str], at: int) -> int | None:
    found = _DAY.fullmatch(_token(tokens, at))
    if found is None or not 1 <= int(found[1]) <= 31:
        return None
    if _token(tokens, at - 1) == "£" or _token(tokens, at + 1) in _UNITS:
        return None
    if (_token(tokens, at + 1), _token(tokens, at + 2)) == ("of", "us"):
        return None
    return int(found[1])


def _mention(tokens: list[str], at: int, ranges: frozenset[str]) -> _Mention:
    """The days beside the month name at `at`: before it ("12 to 17 May") or after it
    ("May 12 to 17")."""
    month = MONTHS[tokens[at]]
    lists = _LIST - ranges
    # "23 next December": the day is before "next" or "this".
    named = at - 1 if _token(tokens, at - 1) in ("next", "this") else at
    if (day := _day_at(tokens, named - 1)) is not None:
        joiner = _token(tokens, named - 2)
        other = _day_at(tokens, named - 3)
        if other is not None and _token(tokens, named - 4) not in MONTHS:
            if joiner in ranges:
                return _Mention(at, month, other, day, named - 3, at + 1)
            if joiner in lists:
                return _Mention(at, month, None, None, named - 3, at + 1, unclear=True)
        # "12 May to the 17th"
        last = _day_at(tokens, at + 2)
        if (
            last is not None
            and _token(tokens, at + 1) in ranges
            and _token(tokens, at + 3) not in MONTHS
        ):
            return _Mention(at, month, day, last, named - 1, at + 3)
        return _Mention(at, month, day, None, named - 1, at + 1)
    if (day := _day_at(tokens, at + 1)) is not None:
        joiner = _token(tokens, at + 2)
        other = _day_at(tokens, at + 3)
        if other is not None and _token(tokens, at + 4) not in MONTHS:
            if joiner in ranges:
                return _Mention(at, month, day, other, at, at + 4)
            if joiner in lists:
                return _Mention(at, month, None, None, at, at + 4, unclear=True)
        return _Mention(at, month, day, None, at, at + 2)
    return _Mention(at, month, None, None, at, at + 1)


def _joined(tokens: list[str], one: _Mention, two: _Mention) -> bool:
    between = tokens[one.end : two.start]
    return len(between) == 1 and between[0] in _JOINS_MONTHS


def _months_written(tokens: list[str]) -> list[_Mention]:
    """The month names that are written as months and not ruled out, in order. Each pass looks at
    one mention and its neighbour, so the work grows with the length of the text and no faster."""
    ranges = _RANGE | {"and"} if "between" in tokens else _RANGE
    found = [_mention(tokens, at, ranges) for at, token in enumerate(tokens) if token in MONTHS]
    counted = [_written_as_a_month(tokens, m) for m in found]
    # "March or May": joined to a month that counts, it counts too, in both directions.
    pairs = list(range(1, len(found)))
    for index, other in [(i, i - 1) for i in pairs] + [(i - 1, i) for i in reversed(pairs)]:
        one, two = found[min(index, other)], found[max(index, other)]
        if (
            counted[other]
            and one.month != two.month
            and _joined(tokens, one, two)
            and not _is_a_verb(tokens, found[index])
        ):
            counted[index] = True
    # "not July or August": what is ruled out stays ruled out along the list.
    ruled_out = [_ruled_out(tokens, m) for m in found]
    for index in pairs:
        if ruled_out[index - 1] and _joined(tokens, found[index - 1], found[index]):
            ruled_out[index] = True
    kept = zip(found, counted, ruled_out, strict=True)
    return [mention for mention, is_month, out in kept if is_month and not out]


def _ruled_out(tokens: list[str], mention: _Mention) -> bool:
    before = mention.start - 1
    # "not this coming May", but "isn't coming in June" is about people.
    if _token(tokens, before) == "coming" and _token(tokens, before - 1) == "this":
        before -= 1
    for _ in range(_MOST_WORDS_BETWEEN):
        if _token(tokens, before) not in _BETWEEN_NOT_AND_MONTH:
            break
        before -= 1
    word, previous = _token(tokens, before), _token(tokens, before - 1)
    if word == "but":
        return previous in _ANY_TIME
    # "why not June?" and "June, or if not September" offer the month.
    return word in _RULES_OUT and previous not in ("why", "if")


def _is_a_verb(tokens: list[str], mention: _Mention) -> bool:
    """A pronoun or a verb follows ("may I", "12 may work") and nothing before says month. A
    year after it ("May this year") is not such a word, unless a pronoun is before and a verb
    after the year ("we may this year go")."""
    at = mention.at
    before = _token(tokens, at - 1)
    # "Is it May next year we are going?"
    if _is_it(tokens, at):
        return False
    follows = at + 1
    if tokens[at + 1 : at + 3] in (["this", "year"], ["next", "year"]):
        if not _is_who(tokens, at - 1):
            return False
        follows = at + 3
        # "Is it May next year that the festival is on?"
        if _token(tokens, follows) == "that":
            return False
    elif _year_at(tokens, at + 1) is not None:
        return False
    return (
        tokens[at] in _ALSO_VERBS
        and _token(tokens, follows) in _SUBJECT_OR_VERB
        and before not in _SURELY_BEFORE_A_MONTH
        and not _is_coming(tokens, at)
    )


def _is_who(tokens: list[str], at: int) -> bool:
    """Whether the pronoun at `at` says who: not the "it" of "do it" or "repeat it"."""
    object_of_a_verb = _token(tokens, at) == "it" and _token(tokens, at - 1) in _TAKE_IT
    return _token(tokens, at) in _PRONOUNS and not object_of_a_verb


def _starts_a_clause(tokens: list[str], at: int) -> bool:
    return not any(c.isalnum() for c in _token(tokens, at - 1))


def _is_coming(tokens: list[str], at: int) -> bool:
    """ "This coming May", "about coming May", or "Coming May?" on its own: not "friends coming
    may need a cot" or "Coming may not be possible"."""
    alone = _starts_a_clause(tokens, at - 1) and not any(
        c.isalnum() for c in _token(tokens, at + 1)
    )
    return _token(tokens, at - 1) == "coming" and (
        _token(tokens, at - 2) in _BEFORE_COMING or alone
    )


def _is_it(tokens: list[str], at: int) -> bool:
    """ "Is it May", "so is it May": not "whatever it is it may rain"."""
    return (
        _token(tokens, at - 1) == "it"
        and _token(tokens, at - 2) in ("is", "not")  # `_tidy` makes "isn't" "not"
        and (_starts_a_clause(tokens, at - 2) or _token(tokens, at - 3) in ("so", "and", "but"))
    )


def _is_asked(tokens: list[str], at: int) -> bool:
    """ "Is May warm?", "how warm is May", "is it May we are going"."""
    if _is_it(tokens, at):
        return True
    return _token(tokens, at - 1) == "is" and (
        _starts_a_clause(tokens, at - 1)
        or _token(tokens, at - 2) in _QUESTION_WORDS
        or _token(tokens, at - 3) == "how"
    )


def _is_a_verb_beside_a_pronoun(tokens: list[str], at: int) -> bool:
    """ "I may go", "may I ask"."""
    # "Is it May that is best?" asks about the month.
    if _token(tokens, at + 1) == "that":
        return False
    beside = _is_who(tokens, at - 1) or _token(tokens, at + 1) in _PRONOUNS
    return beside and _is_a_verb(tokens, _mention(tokens, at, _RANGE))


def _written_as_a_month(tokens: list[str], mention: _Mention) -> bool:
    at = mention.at
    if tokens[at] not in _ALSO_VERBS:
        return True
    if _is_a_verb(tokens, mention):
        return False
    before = at - 2 if _token(tokens, at - 1) == "-" else at - 1
    after = _token(tokens, at + 1)
    return (
        mention.first is not None
        or mention.unclear
        or _is_coming(tokens, at)
        or _is_asked(tokens, at)
        or _token(tokens, before) in _BEFORE_A_MONTH
        or _year_beside(tokens, mention) is not None
        or _says_year(tokens, mention, "next")
        or _says_year(tokens, mention, "this")
        or after in ("half", "bank")
        or (after == "," and _token(tokens, at + 2).isdigit())
        or not any(t.isalnum() for t in tokens[:at])
    )


def months_named(text: str) -> frozenset[int]:
    """Every month the words name, one ruled out included ("not May"); "may" and "march" used
    as verbs ("may I") don't name one."""
    tokens = _tidy(_TOKEN.findall(text.lower()))
    ranges = _RANGE
    return frozenset(
        MONTHS[token]
        for at, token in enumerate(tokens)
        if token in MONTHS and not _is_a_verb(tokens, _mention(tokens, at, ranges))
    )


def _is_range(tokens: list[str], first: _Mention, second: _Mention) -> bool:
    between = [t for t in tokens[first.end : second.start] if not _YEAR.fullmatch(t) and t != ","]
    joins = _RANGE | {"and"} if "between" in tokens[: first.start] else _RANGE
    return len(between) == 1 and between[0] in joins


def _year_at(tokens: list[str], at: int) -> int | None:
    token = _token(tokens, at)
    if not _YEAR.fullmatch(token):
        return None
    if _token(tokens, at - 1) == "£" or _token(tokens, at + 1) in _UNITS:
        return None
    return int(token)


def _year_beside(tokens: list[str], mention: _Mention) -> int | None:
    """The year written directly after the month or date, else directly before it."""
    after = mention.end + (_token(tokens, mention.end) in (",", "of"))
    before = mention.start - 1 - (_token(tokens, mention.start - 1) == ",")
    return _year_at(tokens, after) or _year_at(tokens, before)


def _says_year(tokens: list[str], mention: _Mention, word: str) -> bool:
    """Whether "next year" or "this year" stands directly beside the month or date."""
    after = mention.end + (_token(tokens, mention.end) == ",")
    before = mention.start - (_token(tokens, mention.start - 1) in ("in", ","))
    return [word, "year"] in (tokens[after : after + 2], tokens[max(before - 2, 0) : before])


def _says(tokens: list[str], mention: _Mention, word: str) -> bool:
    """Whether "next" or "this" stands before the month or its days ("next mid May", "this 23
    December")."""
    for before in (mention.at - 1, mention.start - 1):
        while _token(tokens, before) in _PART_OF_MONTH:
            before -= 1
        if _token(tokens, before) == word:
            return True
    return False


def _says_last(tokens: list[str], at: int) -> bool:
    """Whether "last" stands before the month at `at` and means a past one. It is a verb in "does
    the season last May to October" and "will the weather last late September"."""
    last = at - 1
    while True:
        if _token(tokens, last) in _PART_WORDS:
            last -= 1
        # "mid-May", but not "last-May".
        elif _token(tokens, last) == "-" and _token(tokens, last - 1) in _PART_WORDS:
            last -= 2
        else:
            break
    if _token(tokens, last) != "last":
        return False
    after = at + 2
    while _token(tokens, after) in _PART_OF_MONTH:
        after += 1
    runs_on = _token(tokens, at + 1) in _RANGE and _token(tokens, after) in MONTHS
    return not ((runs_on or last < at - 1) and _after_a_subject(tokens, last))


def _after_a_subject(tokens: list[str], at: int) -> bool:
    """Whether "does", "will" or the like and a short subject stand just before `at`."""
    if _token(tokens, at - 1) not in _THINGS_THAT_LAST:
        return False
    for words in range(1, _MOST_SUBJECT_WORDS + 1):
        word = _token(tokens, at - words)
        if not word.isalpha() or word in _NOT_IN_A_SUBJECT:
            return False
        if _token(tokens, at - words - 1) in _ASKS_HOW_LONG:
            return True
    return False


def _without_last_years(tokens: list[str], mentions: list[_Mention]) -> list[_Mention]:
    """Without a month of last year that another month is set against: "last year it was May,
    this year June". A list ("May or June next year") is not set against itself. Months joined to
    a dropped one go with it ("last year May to June, this year July")."""
    this_or_next = (["this", "year"], ["next", "year"])
    kept: list[_Mention] = []
    dropped: _Mention | None = None  # the month before, when it was left out
    for index, mention in enumerate(mentions):
        # The words since the month or the punctuation before, and the two after.
        start = mentions[index - 1].end if index else 0
        before = tokens[start : mention.start]
        for at in range(len(before) - 1, -1, -1):
            if before[at] == "," or before[at] in _SENTENCE_ENDS:
                before = before[at + 1 :]
                break
        after = tokens[mention.end : mention.end + 2]
        of_last_year = after == ["last", "year"] or _follows_last_year(before)
        of_its_own = after in this_or_next or before[-2:] in this_or_next
        set_against = any(
            not _joined(tokens, mention, later)
            and (_says_year(tokens, later, "this") or _says_year(tokens, later, "next"))
            for later in mentions[index + 1 :]
        )
        goes_with_it = (
            dropped is not None
            and _joined(tokens, dropped, mention)
            and tokens[dropped.end] in ("to", "and", "or")
        )
        if of_its_own or not (goes_with_it or (of_last_year and set_against)):
            kept.append(mention)
            dropped = None
        else:
            dropped = mention
    return kept


def _follows_last_year(words: list[str]) -> bool:
    """ "Last year May", "last year it was May", "we went last year in May": not "from last year
    for May"."""
    for at in range(len(words) - 1, -1, -1):
        if words[at] not in _AFTER_LAST_YEAR:
            return words[max(at - 1, 0) : at + 1] == ["last", "year"]
    return False


def _crosses_new_year(tokens: list[str], first: _Mention, later: _Mention) -> bool:
    """Whether `first` to `later` runs into the next year. A range ("to", a dash) always does when
    the months go backwards. A list does only when `later` is at most six months on ("December or
    January"): "June or May" is two choices out of order."""
    if later.month >= first.month:
        return False
    for at in range(first.end, later.start):
        # The hyphen of "mid-May" is part of a word, not a range.
        if tokens[at] in _RANGE and not (tokens[at] == "-" and _token(tokens, at - 1) == "mid"):
            return True
    return (later.month - first.month) % 12 <= 6


def _year_said(tokens: list[str], mentions: list[_Mention], today: date) -> int | None:
    """The year of the first month: the one said beside it, else the one said beside the next
    month that has one, whatever words stand between. Said means a written year, "next year" or
    "this year". One said after January belongs to January, so a December before it is a year
    earlier. Used with days and without."""
    for mention in mentions:
        if _says_year(tokens, mention, "next"):
            year: int | None = today.year + 1
        elif _says_year(tokens, mention, "this"):
            year = today.year
        else:
            year = _year_beside(tokens, mention)
        if year is not None:
            return year - int(_crosses_new_year(tokens, mentions[0], mention))
    return None


def _next_year_of(month: int, today: date) -> int:
    return today.year if month >= today.month else today.year + 1


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _month_only(
    tokens: list[str], mentions: list[_Mention], today: date, keep_past: bool
) -> TravelTime | None:
    mention = mentions[0]
    month = mention.month
    year = _year_said(tokens, mentions, today)
    if year is None:
        year = _next_year_of(month, today)
        if month == today.month and _says(tokens, mention, "next"):
            year += 1
    elif (year, month) < (today.year, today.month) and not keep_past:
        return None
    return TravelTime(
        year=year, month=month, day=date(year, month, MIDDLE_DAY), last_day=None, dates_set=False
    )


def _dates(
    tokens: list[str],
    mentions: list[_Mention],
    start_day: int,
    last: int | None,
    end: _Mention,
    today: date,
    keep_past: bool,
) -> TravelTime | None:
    """The stay that starts in the first month of `mentions` and ends in `end`."""
    start = mentions[0]
    crosses_new_year = end.month < start.month
    year = _year_said(tokens, mentions, today)
    # "next" and "this" with the month of today, as with no days.
    if year is None and start.month == today.month:
        if _says(tokens, start, "next"):
            year = today.year + 1
        elif _says(tokens, start, "this"):
            year = today.year
    given = year is not None
    if year is None:
        year = _next_year_of(start.month, today)
        this_year = _date(year, start.month, start_day)
        if this_year is not None and this_year < today:
            year += 1
    first_day = _date(year, start.month, start_day)
    if first_day is None:
        return _month_only(tokens, mentions, today, keep_past)
    last_day = None
    if last is not None:
        last_day = _date(year + int(crosses_new_year), end.month, last)
        if last_day is None or last_day < first_day:
            return _month_only(tokens, mentions, today, keep_past)
    if given and not keep_past and (last_day or first_day) < today:
        return None
    return TravelTime(
        year=first_day.year,
        month=first_day.month,
        day=first_day,
        last_day=None if last_day == first_day else last_day,
        dates_set=True,
    )
