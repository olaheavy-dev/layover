"""Parse a traveller's budget: exact pounds, another currency (named, never converted), or unclear.

Decimal and integer arithmetic only, never a float (decision 0011, rule 3).
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.contract.common import MoneyValue
from app.money import exact, to_minor


@dataclass(frozen=True)
class Pounds:
    value: MoneyValue


@dataclass(frozen=True)
class OtherCurrency:
    code: str


@dataclass(frozen=True)
class Unclear:
    text: str


BudgetParse = Pounds | OtherCurrency | Unclear


_DIGITS = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_NUMBER = rf"(?P<number>{_DIGITS})(?P<k>k)?"

# Currency names a traveller may write: ISO 4217 code -> symbol and words. A bare "$" or the word
# "dollars" fits several currencies (US, Canadian, Australian), so neither is listed: it stays
# unclear and the traveller is asked. Never guess a currency.
_CURRENCIES = {
    "GBP": (r"£", r"pounds?|quid|gbp"),
    "EUR": (r"€", r"euros?|eur"),
    "USD": (r"", r"usd"),
}


def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    found: list[tuple[str, re.Pattern[str]]] = []
    for code, (symbol, words) in _CURRENCIES.items():
        if symbol:
            found.append((code, re.compile(rf"{symbol}\s*{_NUMBER}")))
        found.append((code, re.compile(rf"{_NUMBER}\s*(?:{words})")))
        found.append((code, re.compile(rf"(?:{words})\s*{_NUMBER}")))
    return found


_PATTERNS = _patterns()
# A sum in pounds, written any way `parse_budget` reads one, for the "yes" that carries a budget.
_POUND_WORDS = _CURRENCIES["GBP"][1]
POUNDS_FIGURE = (
    rf"(?:{_CURRENCIES['GBP'][0]}\s*{_DIGITS}k?|{_DIGITS}k?\s*(?:{_POUND_WORDS})"
    rf"|(?:{_POUND_WORDS})\s*{_DIGITS}k?)"
)

# A budget above this is more likely a slip than a request, so it is asked about again (#501).
_MOST_POUNDS = Decimal(1_000_000)

# The words a budget may come with, here and for the "yes" that carries one (app/chat/offer.py).
# Words before a figure that only soften it. The brief agent restates the figure for the
# traveller to confirm (BRIEF-02), so a hedge is dropped, never turned into a range.
HEDGES = r"about|around|roughly|approx\.?|approximately|up to|max|maximum|under"
_HEDGE = re.compile(rf"^(?:{HEDGES}) ")

# "budget" or "budget of" before the figure, and "in total" and its kin after it, only say the
# figure is the whole budget. So does "for two": a number of people makes it the total for them all
# (owner, 26 Dec 2026, #496), and never changes the figure or the number of travellers. One person
# is left out, as "for one" may be a price each; so is "for two nights". Each is dropped once, at
# the very end, so "£800 total in total" stays unclear.
_LEAD = re.compile(r"^budget(?: of)? ")
TOTAL_WORDS = r"(?:in total|total|altogether|all in|all-in)"
_TWO_OR_MORE = r"(?:[2-9]|[1-9]\d|two|three|four|five|six|seven|eight|nine|ten)"
PARTY_WORDS = (
    rf"for (?:(?:the )?{_TWO_OR_MORE}(?: of us| people| adults| travellers)?"
    r"|both(?: of us)?|us(?: both| all)?|all(?: of us)?)"
)
# What may follow the figure: that it is the total, who it is for, or both, with a space first.
TRAIL_WORDS = rf"(?: {TOTAL_WORDS}(?: {PARTY_WORDS})?| {PARTY_WORDS}(?: {TOTAL_WORDS})?)"
_TRAIL = re.compile(rf"{TRAIL_WORDS}$")


def _amount(groups: re.Match[str]) -> Decimal:
    amount = Decimal(groups["number"].replace(",", ""))
    return amount * 1000 if groups["k"] else amount


def _pounds(text: str, amount: Decimal) -> BudgetParse:
    value = to_minor(amount, "GBP")
    if exact(value) != amount:  # more than whole pence: never round a budget
        return Unclear(text)
    return Pounds(value)


def parse_budget(text: str) -> BudgetParse:
    cleaned = _LEAD.sub("", " ".join(text.lower().split()), count=1)
    cleaned = _HEDGE.sub("", cleaned, count=1)
    cleaned = _TRAIL.sub("", cleaned, count=1)
    for code, pattern in _PATTERNS:
        match = pattern.fullmatch(cleaned)
        if match is None:
            continue
        amount = _amount(match)
        # A zero budget, or a huge one, is more likely a slip than a request. Compared before
        # any rounding: a very long number would not quantize.
        if amount == 0 or amount > _MOST_POUNDS:
            return Unclear(text)
        return _pounds(text, amount) if code == "GBP" else OtherCurrency(code)
    return Unclear(text)


def format_pounds(value: MoneyValue) -> str:
    """A pounds figure as the brief's text shows it: "£800", or "£1,250.50" with pence."""
    if value.currency != "GBP":
        raise ValueError("the brief shows pounds only")
    pounds = exact(value)
    if pounds == pounds.to_integral_value():
        return f"£{int(pounds):,}"
    return f"£{pounds:,.2f}"
