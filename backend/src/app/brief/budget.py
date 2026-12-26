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


_NUMBER = r"(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?P<k>k)?"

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

# Words before a figure that only soften it. The brief agent restates the figure for the
# traveller to confirm (BRIEF-02), so a hedge is dropped, never turned into a range.
_HEDGE = re.compile(r"^(?:about|around|roughly|approx\.?|approximately|up to|max|maximum|under) ")

# "budget" or "budget of" before the figure, and "in total" and its kin after it, only say the
# figure is the whole budget. So does "for two": a number of people makes it the total for them all
# (owner, 26 Dec 2026, #496), and never changes the figure or the number of travellers. One person
# is left out, as "for one" may be a price each; so is "for two nights". Each is dropped once, at
# the very end, so "£800 total in total" stays unclear.
_LEAD = re.compile(r"^budget(?: of)? ")
_TOTAL = r" (?:in total|total|altogether|all in|all-in)"
_TWO_OR_MORE = r"(?:[2-9]|[1-9]\d|two|three|four|five|six|seven|eight|nine|ten)"
_PARTY = (
    rf" for (?:(?:the )?{_TWO_OR_MORE}(?: of us| people| adults| travellers)?"
    r"|both(?: of us)?|us(?: both| all)?|all(?: of us)?)"
)
_TRAIL = re.compile(rf"(?:{_TOTAL}(?:{_PARTY})?|{_PARTY}(?:{_TOTAL})?)$")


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
        if amount == 0:  # a zero budget is more likely a slip than a request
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
