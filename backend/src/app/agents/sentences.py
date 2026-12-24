"""The sentences Layover writes about each fact card (register, 24 Dec 2026: "Layover's own
sentences"). No model writes a word of them: each is built from the card alone, with the card's
own rounding and display rules (frontend/src/components/widgets), so a sentence says nothing the
card doesn't show. Nothing here judges a place, and "safe" is never said.

Each names the place and, where the fact depends on it, the month or the date. The wording is
listed in the PR for the owner's copy review.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from app.contract.common import MoneyValue
from app.contract.widgets import Widget
from app.contract.widgets.climate_chart import ClimateChart
from app.contract.widgets.daylight import Daylight
from app.contract.widgets.map import Map
from app.contract.widgets.money import Money
from app.contract.widgets.place_intro import PlaceIntro
from app.contract.widgets.public_holidays import PublicHolidays
from app.contract.widgets.sea_conditions import SeaConditions
from app.contract.widgets.time_difference import TimeDifference
from app.money import decimal_places, exact

_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
# The website's short months and currency symbols are its browser's (`Intl`, locale en-GB). These
# are the ones Node 24 gives; a currency not listed shows its code, as there.
_SHORT_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sept",
    "Oct",
    "Nov",
    "Dec",
)
_SYMBOLS = {
    "AUD": "A$",
    "BRL": "R$",
    "CAD": "CA$",
    "CNY": "CN¥",
    "EUR": "€",
    "GBP": "£",
    "HKD": "HK$",
    "ILS": "₪",
    "INR": "₹",
    "JPY": "JP¥",
    "KRW": "₩",
    "MXN": "MX$",
    "NZD": "NZ$",
    "PHP": "₱",
    "TWD": "NT$",
    "USD": "US$",
    "VND": "₫",
    "XAF": "FCFA",
    "XCD": "EC$",
    "XCG": "Cg.",
    "XOF": "F CFA",
    "XPF": "CFPF",
}


def _joined(parts: Sequence[str]) -> str:
    """ "a", "a and b", "a, b and c"."""
    return "".join(parts) if len(parts) <= 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def _number(value: float) -> str:
    """As the card prints it: 22.0 is "22", 14.5 is "14.5"."""
    return str(int(value)) if value == int(value) else repr(value)


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _day_month(day: date) -> str:
    return f"{day.day} {_MONTHS[day.month - 1]}"


def _in_month(month: int | None) -> str:
    return "" if month is None else f" in {_MONTHS[month - 1]}"


def _failed(state: str) -> str:
    """The start of a sentence for a card with no figure."""
    return "Layover couldn't get" if state == "error" else "Layover doesn't know"


def map_sentence(card: Map, place: str) -> str:
    if card.state == "filled" and card.centre is not None:
        return f"The map shows where {place} is."
    if card.state == "error":
        return f"Layover couldn't get the map of {place}."
    return f"Layover doesn't know where {place} is on the map."


def intro_sentence(card: PlaceIntro) -> str:
    if card.state == "filled" and card.paragraphs:
        source = "Wikipedia" if card.intro_source == "wikipedia" else "Wikivoyage"
        return f"Here is an introduction to {card.place}, quoted from {source}."
    return f"{_failed(card.state)} an introduction to {card.place}."


def climate_sentence(card: ClimateChart) -> str:
    when = _in_month(card.highlight_month)
    month = next((m for m in card.months if m.month == card.highlight_month), None)
    parts: list[str] = []
    missing: list[str] = []
    if month is not None:
        if month.high_c is None:
            missing.append("the high temperature")
        else:
            parts.append(f"highs of {_number(month.high_c)}°C")
        if month.low_c is None:
            missing.append("the low temperature")
        else:
            parts.append(f"lows of {_number(month.low_c)}°C")
        if month.rainy_days is None:
            missing.append("the rainy days")
        else:
            parts.append(_plural(month.rainy_days, "rainy day"))
    if card.state == "error" or month is None or not parts:
        return f"{_failed(card.state)} the typical weather for {card.place}{when}."
    notes = [f"measured at {card.measured_at}"] if card.measured_at else []
    if card.averages_period:
        notes.append(f"averages for {card.averages_period.replace('-', ' to ')}")
    after = f" ({'; '.join(notes)})" if notes else ""
    said = f"In {_MONTHS[month.month - 1]}, {card.place} typically has {_joined(parts)}{after}."
    return f"{said} Layover doesn't know {_joined(missing)}." if missing else said


def sea_sentence(card: SeaConditions) -> str:
    when = _in_month(card.month)
    if card.state != "filled" or card.sea_temp_c is None:
        return f"{_failed(card.state)} the sea temperature for {card.place}{when}."
    temp = f"{_number(card.sea_temp_c)}°C (averages for {card.averages_period})."
    point = card.measured_at or card.place
    lead = f"For {card.place}, " if point != card.place else ""
    if card.distance_km is None:
        said = f"the sea off {point}{when} is typically {temp}"
        return lead + said if lead else said[0].upper() + said[1:]
    near = f"the nearest sea to {point} is about {card.distance_km} km away."
    near = lead + near if lead else near[0].upper() + near[1:]
    then = f"In {_MONTHS[card.month - 1]} it" if card.month else "It"
    return f"{near} {then} is typically {temp}"


def _next_day(card: Daylight) -> str:
    """A sunset that is not after the sunrise on the clock is after midnight: far north in
    summer. With one time only there is nothing to compare, so nothing is said. Equal times with
    no minutes between them are one short day, not two dates."""
    if card.sunrise is None or card.sunset is None or card.sunset > card.sunrise:
        return ""
    if card.sunset == card.sunrise and card.day_length_minutes == 0:
        return ""
    return " the next day"


def daylight_sentence(card: Daylight) -> str:
    if card.state != "filled" or card.day is None:
        return f"{_failed(card.state)} sunrise and sunset for {card.place}."
    middle = "" if card.dates_set else ", the middle of the month"
    lead = f"On {_day_month(card.day)}{middle},"
    at = f" (times for {card.measured_at})" if card.measured_at else ""
    if card.sun != "rises":
        verb = "set" if card.sun == "always_up" else "rise"
        return f"{lead} the sun does not {verb} in {card.place}{at}."
    times: list[str] = []
    missing: list[str] = []
    if card.sunrise is None:
        if card.only != "sunset":
            missing.append("the sunrise time")
    else:
        times.append(f"the sun rises in {card.place} at {card.sunrise:%H:%M}")
    if card.sunset is None:
        if card.only != "sunrise":
            missing.append("the sunset time")
    elif times:
        times.append(f"sets at {card.sunset:%H:%M}{_next_day(card)}")
    else:
        times.append(f"the sun sets in {card.place} at {card.sunset:%H:%M}")
    length = None
    if card.day_length_minutes is None:
        missing.append("the day length")
    else:
        hours, minutes = divmod(card.day_length_minutes, 60)
        length = f"{hours} h {minutes} min of daylight"
    if card.only == "sunrise":
        said = f"{lead} {times[0]}{at} and does not set after that on this day."
    elif card.only == "sunset":
        said = (
            f"{lead} the sun is already up in {card.place} at midnight "
            f"and sets at {card.sunset:%H:%M}{at}."
        )
    elif times:
        said = f"{lead} {' and '.join(times)}{at}."
        if length:
            said += f" That is {length}."
    elif length:
        said = f"{lead} {card.place} has {length}{at}."
    else:
        return f"Layover doesn't know sunrise and sunset for {card.place}."
    return f"{said} Layover doesn't know {_joined(missing)}." if missing else said


def time_sentence(card: TimeDifference, today: date) -> str:
    difference = card.difference_minutes
    if card.state != "filled" or difference is None or card.on_date is None:
        return f"{_failed(card.state)} the time difference for {card.place}."
    hours, minutes = divmod(abs(difference), 60)
    length = [_plural(hours, "hour")] if hours else []
    if minutes:
        length.append(_plural(minutes, "minute"))
    if difference == 0:
        said = f"{card.place} is on the same time as the UK"
    else:
        way = "ahead of" if difference > 0 else "behind"
        said = f"{card.place} is {' '.join(length)} {way} the UK"
    zone = f" (the time zone of {card.measured_at})" if card.measured_at else ""
    if card.on_date == today:
        return f"Today, {_day_month(today)}, {said}{zone}."
    middle = "" if card.dates_set else ", the middle of the month"
    return f"{said} on {_day_month(card.on_date)}{middle}{zone}."


def _period(card: PublicHolidays) -> str:
    if card.month is None or card.year is None:
        return ""
    first = _MONTHS[card.month - 1]
    if card.end_month is None or card.end_year is None:
        return f" in {first} {card.year}"
    if card.end_year != card.year:
        first = f"{first} {card.year}"
    return f" in {first} to {_MONTHS[card.end_month - 1]} {card.end_year}"


def holidays_sentence(card: PublicHolidays) -> str:
    where = card.country or card.place
    lead = f"For {card.place}, " if where != card.place else ""
    period = _period(card)
    if card.state == "empty":
        maybe = "Regional holidays may still apply" if card.has_regions else None
        said = f"Layover found no national public holidays in {where}{period}."
        return f"{lead}{said} {maybe or 'Local holidays may be missing'}."
    if card.state == "filled" and card.holidays:
        days = _joined([f"{_day_month(h.day)} ({h.name})" for h in card.holidays])
        said = f"national public holidays in {where}{period}: {days}."
        said = lead + said if lead else said[0].upper() + said[1:]
        return f"{said} Local holidays may be missing."
    said = f"{lead}{_failed(card.state)} the public holidays for {where}{period}."
    return f"{said} That does not mean there are none." if card.state == "error" else said


def _symbol(code: str) -> str:
    return _SYMBOLS.get(code, code)


def _amount(value: MoneyValue) -> str:
    """As the website's `formatMoney` writes it: no rounding, and no ".00"."""
    major = exact(value)
    symbol = _symbol(value.currency)
    gap = " " if symbol.isascii() and symbol.isalpha() else ""
    if major == major.to_integral_value():
        return f"{symbol}{gap}{int(major):,}"
    return f"{symbol}{gap}{major:,.{decimal_places(value.currency)}f}"


def money_sentence(card: Money, place: str) -> str:
    lead = ""
    if card.country and card.currency_name:
        start = f"For {place}: " if place != card.country else ""
        if card.to_currency == "GBP":
            return (
                f"{start}{card.country} uses pounds sterling, so there is no exchange rate to show."
            )
        lead = f"{start}{card.country} uses the {card.currency_name}. "
    if card.state != "filled" or card.rate is None or card.to_currency is None:
        return f"{lead}{_failed(card.state)} the exchange rate for {card.country or place}."
    said = f"{_symbol(card.from_currency)}1 = {_symbol(card.to_currency)}{card.rate}"
    if card.rate_date is not None:
        day = card.rate_date
        dated = f"{day.day} {_SHORT_MONTHS[day.month - 1]} {day.year}"
        if card.rate_kind == "official" and card.rate_publisher:
            said += f", worked out from {card.rate_publisher} rates for {dated}"
        else:
            said += f", the rate for {dated}"
    said = f"{lead}{said}."
    if card.conversion is not None:
        said += f" {_amount(card.conversion.amount)} is about {_amount(card.conversion.converted)}."
    if card.rate_kind == "average":
        said += " Worked out by Frankfurter, not an official rate."
    return said


def sentence(card: Widget, *, place: str, today: date) -> str:
    """What Layover says about `card`, which is about `place`."""
    match card:
        case Map():
            return map_sentence(card, place)
        case PlaceIntro():
            return intro_sentence(card)
        case ClimateChart():
            return climate_sentence(card)
        case SeaConditions():
            return sea_sentence(card)
        case Daylight():
            return daylight_sentence(card)
        case TimeDifference():
            return time_sentence(card, today)
        case PublicHolidays():
            return holidays_sentence(card)
        case Money():
            return money_sentence(card, place)
    raise ValueError(f"no sentence for a {card.kind} card")
