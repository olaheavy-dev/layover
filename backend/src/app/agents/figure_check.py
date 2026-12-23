"""The check on the research agent's own words (build step 3, spec 6c.4; decision 0011).

`unsupported(text, widgets)` lists what the text says that the cards beside it do not give; an
empty list means every figure and date in it was found on a card, in the right month, kind, unit
and place. Code reads the words, with no model call. It reads only the model's words, never the
traveller's question.

When it is in doubt it fails: the reply then shows the cards with a fixed line, so hiding a true
sentence costs little and showing an unsupported figure is not possible by a form the check does
not understand. What is left over after the known forms are read is itself unsupported.

A figure passes when it equals the card's value, or is that value rounded (a half goes away from
zero, register 22 Dec 2026) and written as approximate ("about 22°C" for 22.4).

It cannot check claims made without a figure ("Lisbon has lovely beaches"). Words that judge
safety, give entry advice or compare two values always fail.

What it returns holds pieces of the model's text: never log it.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.contract.common import MoneyValue
from app.contract.widgets import Widget
from app.contract.widgets.climate_chart import ClimateChart
from app.contract.widgets.daylight import Daylight
from app.contract.widgets.money import Money
from app.contract.widgets.public_holidays import PublicHolidays
from app.contract.widgets.sea_conditions import SeaConditions
from app.contract.widgets.time_difference import TimeDifference
from app.money import UnknownCurrency, exact
from app.tools.folding import fold
from app.tools.place_match import is_listed

# "safety" is allowed: it names the FCDO's section (tools/check_copy.py).
_JUDGEMENTS = re.compile(
    r"\b(?:un)?safe(?:r|st|ly|ness)?\b|\bdanger\w*|\brisk\w*|\bsecure(?:ly)?\b|\bharmless\w*"
    r"|\bworr(?:y|ied|ies)\b|\bcrimes?\b|\bcriminal\w*|\bperil\w*"
    r"|\bvisas?\b|\bpassports?\b|\bvaccin\w*|\bmalaria\b|\bentry (?:requirements?|rules?)\b",
    re.IGNORECASE,
)
_NEVER = re.compile(
    r"%|°\s*f\b|https?:|www\."
    r"|\b(?:per ?cent|percentage|fahrenheit|couple|dozens?|half|halves|quarters?|doubled?"
    r"|twice|thrice|triple|hundreds?|thousands?|millions?|billions?|few|several|handful"
    r"|twenties|thirties|forties|fifties|teens|digits|figures|freezing|fortnight|decades?"
    r"|centur(?:y|ies))\b"
    # A comparison is a sum the model must not do (rule 3).
    r"|\b(?:\w+er|more|less|fewer) than\b"
    r"|\b(?:warmer|colder|hotter|cooler|longer|shorter|wetter|drier|dryer|higher|lower"
    r"|cheaper|pricier)\b"
    r"|\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b",
    re.IGNORECASE,
)

# A number written in Roman numerals is not read, so it never passes.
_ROMAN = re.compile(r"\b[IVXL]{2,}\b")

_UNITS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
_TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_ORDINALS = [
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
    "sixteenth",
    "seventeenth",
    "eighteenth",
    "nineteenth",
    "twentieth",
]

_MONTH_NAMES = (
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
)
_MONTHS = {name: number for number, names in enumerate(_MONTH_NAMES, 1) for name in names}
_MONTH = "(?:" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\b"

_CURRENCY_WORD = (
    "euro|dollar|yen|yuan|franc|krone|krona|kroner|peso|rupee|dirham|lira|zloty|forint"
    "|koruna|leu|lev|baht|ringgit|rand|shekel|riyal|dinar|shilling|rouble|ruble|dong"
    "|rupiah|hryvnia|pound"
)
_SYMBOLS = {"£": "GBP", "€": "EUR", "$": "USD", "¥": "JPY"}
_NOT_CODES = frozenset({"GMT", "BST", "UTC", "USA"})
# Listed places that are also everyday words.
_ORDINARY = frozenset(
    fold(word)
    for word in [
        "on",
        "of",
        "and",
        "are",
        "be",
        "so",
        "march",
        "may",
        "sunrise",
        "sunset",
        "holiday",
        "nice",
        "male",
        "bath",
        "reading",
        "best",
        "most",
    ]
)
_PLACE_WORDS = re.compile(r"[A-ZÀ-Þ][\w'-]*(?:[ -][A-ZÀ-Þ][\w'-]*)*")

_TEMPERATURE = r"\s?(?:°\s?C\b|°|C\b|-?\s?degrees?(?:\s(?:C|[Cc]elsius))?\b)"
_NUMBER = re.compile(r"(?<![\w.])(?:-(?=\d))?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
_APPROXIMATE = re.compile(
    r"(?:\b(about|around|roughly|approximately|approx\.?|nearly|almost|close to|just over"
    r"|just under|some)|([~≈]))\s*(?:£|€|\$|¥)?\s*$",
    re.IGNORECASE,
)
_BOUND = re.compile(
    r"(?<!just )\b(?:over|more than|above|under|less than|below|at least|at most|up to|beyond)"
    r"\s+(?:about )?(?:£|€|\$|¥)?\s*$",
    re.IGNORECASE,
)
_NEGATED = re.compile(r"\b(?:no|not|never|without|unlike|rather|instead)\b|n't\b", re.IGNORECASE)
_NOW = re.compile(
    r"\b(?:now|today|tonight|tomorrow|yesterday|currently|forecast|this week)\b", re.IGNORECASE
)
_HIGH = re.compile(r"\b(?:highs?|daytime|by day|maximum|max|afternoons?)\b", re.IGNORECASE)
_LOW = re.compile(r"\b(?:lows?|at night|nights?|overnight|minimum|min|mornings?)\b", re.IGNORECASE)
_SEA = re.compile(r"\b(?:sea|water|swim\w*|ocean)\b", re.IGNORECASE)
_RISES = re.compile(r"\b(?:sunrise|rises?|dawn|comes up)\b", re.IGNORECASE)
_SETS = re.compile(r"\b(?:sunsets?|sets?|dusk|goes down)\b", re.IGNORECASE)
_DIRECTION = re.compile(r"\b(ahead|behind)\b", re.IGNORECASE)
_CLOCKS = re.compile(r"\b(?:hours?|time|clocks?|UK)\b", re.IGNORECASE)
_SAME_TIME = re.compile(r"\b(?:no time difference|same time)\b", re.IGNORECASE)
_NO_RAIN = re.compile(r"\b(?:no|zero) (?:rain|rainy days|wet days|days of rain)\b", re.IGNORECASE)
_NO_HOLIDAYS = re.compile(r"\bno (?:national )?(?:public )?holidays?\b", re.IGNORECASE)
_SUN_STAYS = re.compile(
    r"\b(?:midnight sun|polar night|(?:does not|doesn't|never) (?:set|rise))", re.IGNORECASE
)


@dataclass(frozen=True)
class _Cards:
    climate: ClimateChart | None = None
    sea: SeaConditions | None = None
    daylight: Daylight | None = None
    time: TimeDifference | None = None
    holidays: PublicHolidays | None = None
    money: Money | None = None

    @classmethod
    def of(cls, widgets: Sequence[Widget]) -> _Cards:
        def one[W](kind: type[W]) -> W | None:
            return next((w for w in widgets if isinstance(w, kind)), None)

        return cls(
            one(ClimateChart),
            one(SeaConditions),
            one(Daylight),
            one(TimeDifference),
            one(PublicHolidays),
            one(Money),
        )

    def holiday_months(self) -> set[tuple[int, int]]:
        card = self.holidays
        if card is None or card.year is None or card.month is None:
            return set()
        first = card.year * 12 + card.month - 1
        last = (card.end_year or card.year) * 12 + (card.end_month or card.month) - 1
        return {(n // 12, n % 12 + 1) for n in range(first, last + 1)}

    def months(self) -> set[int]:
        found = {m.month for m in (self.climate.months if self.climate else [])}
        found |= {month for _, month in self.holiday_months()}
        if self.sea and self.sea.month:
            found.add(self.sea.month)
        for day in self._days():
            found.add(day.month)
        return found

    def years(self) -> set[int]:
        periods = [
            self.climate.averages_period if self.climate else None,
            self.sea.averages_period if self.sea else None,
        ]
        found = {int(y) for text in periods if text for y in re.findall(r"(?:19|20)\d\d", text)}
        found |= {year for year, _ in self.holiday_months()}
        found |= {day.year for day in self._days()}
        return found

    def _days(self) -> list[date]:
        days = [
            self.daylight.day if self.daylight else None,
            self.time.on_date if self.time else None,
            self.money.rate_date if self.money else None,
        ]
        return [day for day in days if day is not None]


@dataclass(frozen=True)
class _Figure:
    start: int
    end: int
    value: Decimal
    approximate: str | None
    bound: bool


def _matches(figure: _Figure, value: Decimal) -> bool:
    """The card's value as written, or its correct rounding written as approximate."""
    how, claim = figure.approximate, figure.value
    if figure.bound:
        return False
    if how == "just over" and not value > claim:
        return False
    if how == "just under" and not value < claim:
        return False
    if claim == value:
        return True
    if how is None or (how in ("nearly", "almost") and not value < claim):
        return False
    places = claim.as_tuple().exponent
    if not isinstance(places, int):
        return False
    return value.quantize(Decimal(1).scaleb(places), rounding=ROUND_HALF_UP) == claim


def _decimal(value: float | int) -> Decimal:
    return Decimal(str(value))


def _digits(text: str) -> str:
    """Numbers written as words, as figures: "twenty-five" is "25", "an hour" is "1 hour"."""
    ones = "|".join(_UNITS[1:10])
    nth = "|".join(_ORDINALS[:9])
    tens = "|".join(_TENS)

    def compound(found: re.Match[str]) -> str:
        total = 20 + 10 * _TENS.index(found[1].lower())
        if found[2]:
            word = found[2].lower()
            if word in _ORDINALS:
                return f"{total + _ORDINALS.index(word) + 1}th"
            total += _UNITS.index(word)
        return str(total)

    text = re.sub(rf"\b({tens})(?:[- ]({ones}|{nth}))?\b", compound, text, flags=re.IGNORECASE)
    text = re.sub(r"\bthirtieth\b", "30th", text, flags=re.IGNORECASE)
    text = re.sub(r"\btwentieth\b", "20th", text, flags=re.IGNORECASE)
    later = "|".join(_ORDINALS[3:19])
    text = re.sub(
        rf"\b({later})\b",
        lambda m: f"{_ORDINALS.index(m[1].lower()) + 1}th",
        text,
        flags=re.IGNORECASE,
    )
    # "first", "second" and "third" are a date only beside a month.
    text = re.sub(
        rf"\b({'|'.join(_ORDINALS[:3])})\b(?= (?:of )?{_MONTH})",
        lambda m: f"{_ORDINALS.index(m[1].lower()) + 1}th",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        rf"\b({'|'.join(_UNITS)})\b",
        lambda m: str(_UNITS.index(m[1].lower())),
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\ban?\b(?=[ -](?:hour|degree|minute|pound|euro|dollar)\b)",
        "1",
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\bminus (?=\d)", "-", text, flags=re.IGNORECASE)


def _months(sentence: str) -> set[int]:
    """The months a sentence names. "may" and "march" count when written as a month."""
    found = set()
    for match in re.finditer(rf"\b{_MONTH}", sentence, re.IGNORECASE):
        word = match.group()
        name = word.lower()
        if name in ("may", "march", "mar"):
            before = sentence[: match.start()]
            dated = re.search(
                r"(?:\b(?:in|of|during|for|mid|early|late|until|from|by|and|to)|\d(?:st|nd|rd|th)?)"
                r"[ -]$",
                before,
                re.IGNORECASE,
            )
            verb = re.match(
                r" (?:I|be|want|need|like|find|get|see|also|have|not|vary|wish|bring|pack)\b",
                sentence[match.end() :],
            )
            if not (dated or (word[0].isupper() and not verb)):
                continue
        found.add(_MONTHS[name])
    return found


def _gap(pattern: re.Pattern[str], sentence: str, start: int, end: int) -> int | None:
    """How far the nearest match of `pattern` is from the text between `start` and `end`."""
    gaps = [
        start - m.end() if m.end() <= start else max(m.start() - end, 0)
        for m in pattern.finditer(sentence)
    ]
    return min(gaps, default=None)


class _Sentence:
    """One sentence against the cards. Each form that is read and checked is blanked out, so
    whatever figure is left at the end was never checked."""

    def __init__(self, text: str, cards: _Cards) -> None:
        self.text = text
        self.cards = cards
        self.months = _months(text)
        self.wrong: list[str] = []
        self.figures = False

    def blank(self, start: int, end: int) -> None:
        self.text = self.text[:start] + " " * (end - start) + self.text[end:]

    def judge(self, start: int, end: int, right: bool) -> None:
        self.figures = True
        if not right:
            self.wrong.append(self.text[start:end].strip() or "figure")
        self.blank(start, end)

    def in_month(self, month: int | None) -> bool:
        return month is not None and all(named == month for named in self.months)

    # Dates -----------------------------------------------------------------------------------

    def date_ok(self, day: int, month: int | None, year: int | None, names: list[str]) -> bool:
        cards = self.cards
        if month is None:
            if len(self.months) != 1:
                return False
            (month,) = self.months
        allowed: list[date] = []
        said = self.text.lower()
        holidays = cards.holidays.holidays if cards.holidays else []
        if names:
            allowed = [h.day for h in holidays if h.name in names]
        elif "holiday" in said:
            allowed = [h.day for h in holidays]
        else:
            if cards.money and cards.money.rate_date and re.search(r"\b(?:rate|exchange)", said):
                allowed.append(cards.money.rate_date)
            if cards.daylight and cards.daylight.day and re.search(r"\b(?:sun|daylight)", said):
                allowed.append(cards.daylight.day)
            if (
                cards.time
                and cards.time.on_date
                and (_DIRECTION.search(said) or re.search(r"\b(?:clock|time)", said))
            ):
                allowed.append(cards.time.on_date)
        return any(
            d.day == day and d.month == month and (year is None or d.year == year) for d in allowed
        )

    def dates(self, names: list[str]) -> None:
        number = r"(\d{1,2})(?:st|nd|rd|th)?"
        year = r"(?:,? ((?:19|20)\d\d)\b)?"
        day_first = re.compile(
            rf"\b{number}(?:\s*(?:-|to|and)\s*{number})? (?:of )?({_MONTH}){year}",
            re.IGNORECASE,
        )
        month_first = re.compile(
            rf"\b({_MONTH}) (?:the )?{number}"
            r"(?![\d:])(?!\s*(?:°|-?\s*degrees?|hours?|minutes?|rainy|wet|days?|public"
            rf"|holidays?|km|\.\d|{_MONTH})){year}",
            re.IGNORECASE,
        )
        for found in list(day_first.finditer(self.text)):
            month, when = _MONTHS[found[3].lower()], int(found[4]) if found[4] else None
            days = [int(d) for d in (found[1], found[2]) if d]
            right = all(self.date_ok(d, month, when, names) for d in days)
            self.judge(found.start(), found.end(), right)
        for found in list(month_first.finditer(self.text)):
            month, when = _MONTHS[found[1].lower()], int(found[3]) if found[3] else None
            right = self.date_ok(int(found[2]), month, when, names)
            self.judge(found.start(), found.end(), right)
        for found in list(re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)\b", self.text)):
            right = self.date_ok(int(found[1]), None, None, names)
            self.judge(found.start(), found.end(), right)

    # Times of day and lengths of time --------------------------------------------------------

    def clock(self, start: int, end: int, hour: int, minute: int, half: str | None) -> None:
        card = self.cards.daylight
        if half:
            hour = hour % 12 + (12 if half.lower().startswith("p") else 0)
        rises, sets = _gap(_RISES, self.text, start, end), _gap(_SETS, self.text, start, end)
        right = False
        if card and card.day and self.in_month_or_unnamed(card.day.month):
            if rises is not None and (sets is None or rises < sets):
                right = card.sunrise is not None and (hour, minute) == (
                    card.sunrise.hour,
                    card.sunrise.minute,
                )
            elif sets is not None:
                right = card.sunset is not None and (hour, minute) == (
                    card.sunset.hour,
                    card.sunset.minute,
                )
        self.judge(start, end, right)

    def in_month_or_unnamed(self, month: int) -> bool:
        return all(named == month for named in self.months)

    def times(self) -> None:
        half = r"(a\.?m\b\.?|p\.?m\b\.?)"
        for found in list(
            re.finditer(rf"\b(\d{{1,2}})(?::(\d\d)(?:\s*{half})?|\.(\d\d)\s*{half})", self.text)
        ):
            minute = int(found[2] or found[4])
            self.clock(found.start(), found.end(), int(found[1]), minute, found[3] or found[5])
        for found in list(re.finditer(rf"\b(\d{{1,2}})\s*(?:{half}|o'clock)", self.text)):
            self.clock(found.start(), found.end(), int(found[1]), 0, found[2])
        for found in list(re.finditer(r"\b(?:noon|midday|midnight)\b", self.text, re.IGNORECASE)):
            self.judge(found.start(), found.end(), False)

    def figure(self, start: int, end: int, value: Decimal) -> _Figure:
        before = self.text[:start]
        how = _APPROXIMATE.search(before)
        return _Figure(
            start,
            end,
            value,
            (how[1] or how[2]).lower() if how else None,
            bool(_BOUND.search(before)),
        )

    def durations(self) -> None:
        pattern = re.compile(
            r"(?<![\d.])(\d+(?:\.\d+)?)[ -]?(?:hours?|hrs?|h)\b"
            r"(?:(?:\s*and)?\s*(\d+)[ -]?(?:minutes?|mins?|m)\b)?"
            r"|(?<![\d.])(\d+)[ -]?(?:minutes?|mins?)\b",
            re.IGNORECASE,
        )
        for found in list(pattern.finditer(self.text)):
            hours, extra, alone = found[1], found[2], found[3]
            total = Decimal(alone) if alone else Decimal(hours) * 60 + Decimal(extra or 0)
            whole = self.figure(found.start(), found.end(), Decimal(hours or 0))
            whole_hours = hours is not None and extra is None
            self.judge(found.start(), found.end(), self.duration_ok(total, whole, whole_hours))

    def duration_ok(self, total: Decimal, whole: _Figure, whole_hours: bool) -> bool:
        cards = self.cards
        said = self.text.lower()
        direction = _DIRECTION.search(said)
        if direction or re.search(r"\b(?:difference|clocks?)\b", said):
            card = cards.time
            if card is None or card.difference_minutes is None or card.on_date is None:
                return False
            if not self.in_month_or_unnamed(card.on_date.month) or whole.bound:
                return False
            actual = Decimal(abs(card.difference_minutes))
        else:
            light = cards.daylight
            if light is None or light.day_length_minutes is None or light.day is None:
                return False
            if not re.search(r"\b(?:daylight|light|sun|days?)\b", said) or whole.bound:
                return False
            if not self.in_month_or_unnamed(light.day.month):
                return False
            actual = Decimal(light.day_length_minutes)
        if total == actual and whole.approximate not in ("just over", "just under"):
            return True
        return whole_hours and whole.approximate is not None and _matches(whole, actual / 60)

    # Claims with no figure -------------------------------------------------------------------

    def claims(self) -> None:
        cards, said = self.cards, self.text
        difference = cards.time.difference_minutes if cards.time else None
        direction = _DIRECTION.search(said)
        if direction and (cards.time or _CLOCKS.search(said)):
            sign = 1 if direction[1].lower() == "ahead" else -1
            if difference is None or difference * sign <= 0:
                self.wrong.append(direction[1])
        for found in list(_SAME_TIME.finditer(self.text)):
            self.judge(found.start(), found.end(), difference == 0)
        for found in list(_NO_RAIN.finditer(self.text)):
            self.judge(found.start(), found.end(), self.rain_ok(None))
        for found in list(_NO_HOLIDAYS.finditer(self.text)):
            self.judge(found.start(), found.end(), self.holidays_ok(None))
        stays = _SUN_STAYS.search(said)
        if stays and (cards.daylight is None or cards.daylight.sun == "rises"):
            self.wrong.append(stays.group())

    def climate_months(self) -> list[int]:
        card = self.cards.climate
        if self.months:
            return sorted(self.months)
        return [card.highlight_month] if card and card.highlight_month else []

    def rain_ok(self, figure: _Figure | None) -> bool:
        card, months = self.cards.climate, self.climate_months()
        if card is None or not months:
            return False
        by_month = {m.month: m.rainy_days for m in card.months}
        for month in months:
            days = by_month.get(month)
            if days is None:
                return False
            if figure is None:
                if days != 0:
                    return False
            elif not _matches(figure, Decimal(days)):
                return False
        return True

    def holidays_ok(self, figure: _Figure | None) -> bool:
        card = self.cards.holidays
        if card is None or card.state not in ("filled", "empty"):
            return False
        covered = {month for _, month in self.cards.holiday_months()}
        if not self.months <= covered:
            return False
        days = [h for h in card.holidays if not self.months or h.day.month in self.months]
        if figure is None:
            return not days
        return _matches(figure, Decimal(len(days)))

    # The figures left ------------------------------------------------------------------------

    def temperature_kind(self, start: int, end: int) -> str:
        """Whether a temperature is said of the day, the night or the sea: a word straight after
        it ("17°C in the sea"), else the last word before it, else the first one after."""
        kinds = (("sea", _SEA), ("high", _HIGH), ("low", _LOW))
        after = re.sub(r"^\s*(?:in the |for the )?", "", self.text[end:])
        for kind, pattern in kinds:
            if pattern.match(after):
                return kind
        before = [
            (m.end(), kind)
            for kind, pattern in kinds
            for m in pattern.finditer(self.text, 0, start)
        ]
        if before:
            return max(before)[1]
        later = [
            (m.start(), kind) for kind, pattern in kinds for m in pattern.finditer(self.text, end)
        ]
        return min(later)[1] if later else "high"

    def temperature_ok(self, figure: _Figure) -> bool:
        # A word after the figure is measured from the end of its unit.
        unit = re.match(_TEMPERATURE, self.text[figure.end :])
        end = figure.end + (unit.end() if unit else 0)
        kind = self.temperature_kind(figure.start, end)
        if kind == "sea":
            sea = self.cards.sea
            return (
                sea is not None
                and sea.sea_temp_c is not None
                and self.in_month(sea.month)
                and _matches(figure, _decimal(sea.sea_temp_c))
            )
        card, months = self.cards.climate, self.climate_months()
        if card is None or not months:
            return False
        by_month = {m.month: m for m in card.months}
        for month in months:
            row = by_month.get(month)
            value = None if row is None else (row.high_c if kind == "high" else row.low_c)
            if value is None or not _matches(figure, _decimal(value)):
                return False
        return True

    def currency_of(self, start: int, end: int) -> str | None:
        """The currency written against the figure, if any."""
        before, after = self.text[:start], self.text[end:]
        if symbol := re.search(r"([£€$¥])\s?$", before):
            return _SYMBOLS[symbol[1]]
        if code := re.search(r"\b([A-Z]{3})\s?$", before):
            return code[1] if code[1] not in _NOT_CODES else None
        if code := re.match(r"\s?([A-Z]{3})\b", after):
            return code[1] if code[1] not in _NOT_CODES else None
        word = re.match(rf"\s?({_CURRENCY_WORD}|sterling)s?\b", after, re.IGNORECASE)
        if word is None:
            return None
        card = self.cards.money
        stem = word[1].lower()[:4]
        if stem in ("poun", "ster"):
            return "GBP"
        if card and card.currency_name and stem in card.currency_name.lower():
            return card.to_currency
        return "another"

    def money(self, pounds: list[_Figure], others: list[tuple[_Figure, str]]) -> None:
        """Pounds and the other currency are read together: each figure passes only as one half
        of the card's conversion, or of its rate for one pound."""
        card = self.cards.money
        if not pounds and not others:
            return
        ok = card is not None and card.to_currency not in (None, "GBP") and bool(others)
        if ok and card is not None and card.rate is not None:
            if card.rate_date and not self.in_month_or_unnamed(card.rate_date.month):
                ok = False
            amount = converted = None
            if card.conversion:
                amount = _major(card.conversion.amount)
                converted = _major(card.conversion.converted)
            sterling = re.search(r"\b(?:pound|sterling|GBP)|£", self.text, re.IGNORECASE)
            for figure, code in others:
                if code != card.to_currency:
                    ok = False
                elif converted is not None and _matches(figure, converted):
                    ok = ok and bool(pounds) and all(p.value == amount for p in pounds)
                elif _matches(figure, card.rate):
                    ok = ok and bool(sterling) and all(p.value == 1 for p in pounds)
                else:
                    ok = False
        else:
            ok = False
        for figure in [*pounds, *(f for f, _ in others)]:
            self.figures = True
            if not ok:
                self.wrong.append(str(figure.value))
            self.blank(figure.start, figure.end)

    def numbers(self) -> None:
        found = [
            self.figure(m.start(), m.end(), Decimal(m.group().replace(",", "")))
            for m in _NUMBER.finditer(self.text)
        ]
        units: list[str | None] = [self.unit_of(f) for f in found]
        # "18 to 22°C": the first figure takes the second's unit, and its own "about".
        for at in range(len(found) - 2, -1, -1):
            first, second = found[at], found[at + 1]
            between = self.text[first.end : second.start]
            if units[at] is None and re.fullmatch(r"\s*(?:-|to|and|or)\s*", between):
                units[at] = units[at + 1]
        pounds: list[_Figure] = []
        others: list[tuple[_Figure, str]] = []
        rest = []
        for figure, unit in zip(found, units, strict=True):
            if unit and unit.startswith("money:"):
                code = unit.removeprefix("money:")
                if code == "GBP":
                    pounds.append(figure)
                else:
                    others.append((figure, code))
            else:
                rest.append((figure, unit))
        for figure, unit in rest:
            self.judge(figure.start, figure.end, self.number_ok(figure, unit))
        self.money(pounds, others)

    def unit_of(self, figure: _Figure) -> str | None:
        after = self.text[figure.end :]
        if code := self.currency_of(figure.start, figure.end):
            return f"money:{code}"
        forms = (
            ("temperature", _TEMPERATURE),
            ("km", r"\s?-?(?:km|kilometres?)\b"),
            ("rain", r"\s(?:(?:rainy|wet) days?\b|days? (?:of|with) rain\b)"),
            ("holidays", r"\s(?:national )?(?:public )?holidays?\b"),
            ("days", r"\sdays?\b"),
        )
        for unit, form in forms:
            if re.match(form, after):
                return unit
        return None

    def number_ok(self, figure: _Figure, unit: str | None) -> bool:
        cards, value = self.cards, figure.value
        if unit == "temperature":
            return self.temperature_ok(figure)
        if unit == "rain" or (unit == "days" and re.search(r"\b(?:rain|wet)", self.text)):
            return self.rain_ok(figure)
        if unit == "holidays":
            return self.holidays_ok(figure)
        if unit == "km":
            sea = cards.sea
            return (
                sea is not None
                and sea.distance_km is not None
                and self.in_month_or_unnamed(sea.month or 0)
                and _matches(figure, Decimal(sea.distance_km))
            )
        if unit is None:
            if re.fullmatch(r"(?:19|20)\d\d", str(value)):
                return int(value) in cards.years()
            money = cards.money
            if money and money.rate is not None and re.search(r"\brate\b", self.text):
                return _matches(figure, money.rate)
        return False

    def check(self, names: list[str]) -> None:
        said = self.text
        self.dates(names)
        self.times()
        self.durations()
        self.claims()
        self.numbers()
        if self.figures and (_NOW.search(said) or _negates(said)):
            self.wrong.append("a figure that is denied or said of now")


def _negates(said: str) -> bool:
    """A "no" or "not" outside the claims of nothing that are checked for themselves."""
    for pattern in (_NO_RAIN, _NO_HOLIDAYS, _SAME_TIME, _SUN_STAYS):
        said = pattern.sub(" ", said)
    return bool(_NEGATED.search(said))


def _major(amount: MoneyValue) -> Decimal | None:
    try:
        return exact(amount)
    except UnknownCurrency:
        return None


def _currencies_named(text: str, money: Money | None) -> list[str]:
    """A currency named, with or without a figure, that is neither pounds nor the card's."""
    used = money.to_currency if money else None
    name = (money.currency_name or "").lower() if money else ""
    wrong = [s for s, code in _SYMBOLS.items() if s in text and code not in ("GBP", used)]
    wrong += [
        code
        for code in re.findall(r"\b[A-Z]{3}\b", text)
        if code not in _NOT_CODES and code not in ("GBP", used)
    ]
    for found in re.finditer(rf"\b({_CURRENCY_WORD})s?\b", text, re.IGNORECASE):
        word = found[1].lower()
        if word != "pound" and word[:4] not in name:
            wrong.append(found.group())
    return wrong


def _other_places(text: str, allowed: Sequence[str]) -> list[str]:
    """Listed places the text names that no card is about."""
    for name in sorted(allowed, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(name)}\b", " . ", text)
    wrong = []
    for run in _PLACE_WORDS.findall(text):
        words = run.split()
        for first in range(len(words)):
            for last in range(len(words), first, -1):
                name = " ".join(words[first:last])
                key = fold(name)
                if key in _ORDINARY or key in _MONTHS or len(key) < 3:
                    continue
                if is_listed(name):
                    wrong.append(name)
    return wrong


def unsupported(text: str, widgets: Sequence[Widget], *, names: Sequence[str] = ()) -> list[str]:
    """What `text` states that `widgets` do not give. `names` are other names of the place the
    cards are about, which a sentence may use."""
    wrong = [c for c in text if unicodedata.category(c).startswith("N") and c not in "0123456789"]
    text = re.sub("[\u2010-\u2015\u2212]", "-", text).replace("\u2019", "'")
    text = " ".join(text.split())
    wrong += [m.group() for m in _JUDGEMENTS.finditer(text)]
    wrong += [m.group() for m in _NEVER.finditer(text)]
    wrong += [m.group() for m in _ROMAN.finditer(text)]
    cards = _Cards.of(widgets)

    allowed = [*names, "UK", "United Kingdom", "Britain"]
    holiday_names = [h.name for h in cards.holidays.holidays] if cards.holidays else []
    for widget in widgets:
        for field in ("place", "country", "measured_at", "currency_name", "rate_publisher"):
            if isinstance(value := getattr(widget, field, None), str):
                allowed.append(value)

    figures = False
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        # A holiday's own name may hold a number or a place: it is read, then set aside.
        said = [name for name in holiday_names if name.lower() in sentence.lower()]
        for name in said:
            sentence = re.sub(re.escape(name), "holiday", sentence, flags=re.IGNORECASE)
        read = _Sentence(_digits(sentence), cards)
        if not read.months <= cards.months():
            read.wrong.append("a month no card gives")
        read.check(said)
        wrong += read.wrong
        figures = figures or read.figures or bool(read.months)

    wrong += _currencies_named(text, cards.money)
    if figures:
        for name in holiday_names:
            text = re.sub(re.escape(name), " . ", text, flags=re.IGNORECASE)
        wrong += _other_places(text, allowed)
    return wrong
