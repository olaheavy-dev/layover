"""The exchange rate from pounds to a place's currency, from Frankfurter v2.

Frankfurter (https://frankfurter.dev/, free, no key). The European Central Bank's reference rate is
asked for first (`providers=ECB`) and labelled official. Only when the Bank does not publish the
currency (404 "not found") is Frankfurter's own rate asked for, and labelled as not official; a
failed call to the Bank's rate is Unavailable, never that rate (register, 22 Dec 2026). That second
answer lists each provider's figure too: when the currency's own central bank
(`data/central_banks.json`) is more than 10% apart, the larger over the smaller, the rate is Not
known (register, 22 Dec 2026). A currency whose bank was that far apart when the file was made
stays Not known while the answer holds no figure from its bank. A rate dated
after today, or more than the 14 days Frankfurter carries a rate forward
(https://frankfurter.dev/methodology/), is Unavailable.

The rate is shown as Frankfurter gives it, read as a `Decimal` from the response's text; only the
converted amount is rounded (`app.money`), and there is none for a currency whose decimal places
`data/currencies.json` does not hold. The call carries currency codes only. A place that uses
pounds, or has no single currency, needs no call (`app.sources.currency`), and neither does a
currency its government states is at par with sterling (`data/sterling_par.json`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import httpx
import structlog

from app.contract.common import MoneyValue, SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets.money import Conversion, Money
from app.money import UnknownCurrency, convert_exact, to_minor
from app.sources.currency import AreaCurrencies, Currency, currencies_at
from app.sources.errors import SourceFailed
from app.sources.osm_dining import USER_AGENT

log = structlog.get_logger()

FRANKFURTER = "Frankfurter"
SITE_URL = "https://frankfurter.dev/"
API_URL = "https://api.frankfurter.dev/v2/rate/GBP/"
RATES_URL = "https://api.frankfurter.dev/v2/rates"
# Frankfurter's carry-forward window: the oldest rate it gives for a day.
WINDOW = timedelta(days=14)
# Apart by no more than this: the larger of the shown rate and the own bank's, over the smaller.
MOST_APART = Decimal("1.1")
_DATA = Path(__file__).resolve().parent.parent / "data"
ECB_NAME = "European Central Bank"
TIMEOUT_SECONDS = 10
# The amount the card converts: £100.
SHOWN_AMOUNT = MoneyValue(amount_minor=10000, currency="GBP")


@dataclass(frozen=True)
class _Rate:
    rate: Decimal
    day: date
    # Each provider's figure for the same pair, by its key (the average only).
    providers: tuple[tuple[str, Decimal], ...] = ()


@lru_cache(maxsize=1)
def _central_banks() -> tuple[dict[str, list[str]], frozenset[str]]:
    """Each currency's own bank, and the currencies whose bank was last seen far apart."""
    data = json.loads((_DATA / "central_banks.json").read_text(encoding="utf-8"))
    return data["banks"], frozenset(entry["code"] for entry in data["apart"])


@lru_cache(maxsize=1)
def _sterling_par() -> dict[str, dict[str, str]]:
    data = json.loads((_DATA / "sterling_par.json").read_text(encoding="utf-8"))
    return {entry["code"]: entry for entry in data["currencies"]}


def _says(answer: httpx.Response, start: str) -> bool:
    """True when Frankfurter's own error body has a message that starts with `start`."""
    try:
        message = answer.json()["message"]
    except (ValueError, KeyError, TypeError):
        return False
    return isinstance(message, str) and message.startswith(start)


def _figure(value: Any) -> Decimal:
    # `type` and not `isinstance`: true is an int, and NaN is a float.
    if type(value) not in (int, Decimal) or value <= 0:
        raise SourceFailed("unexpected shape")
    return Decimal(value)


def _row(payload: Any, code: str, today: date) -> _Rate:
    try:
        rate, day = _figure(payload["rate"]), date.fromisoformat(payload["date"])
        asked = (payload["base"], payload["quote"]) == ("GBP", code)
        providers = tuple((str(p["key"]), _figure(p["rate"])) for p in payload.get("providers", []))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise SourceFailed("unexpected shape") from error
    if not asked:
        raise SourceFailed("unexpected shape")
    if not today - WINDOW <= day <= today:
        raise SourceFailed("rate date out of range")
    return _Rate(rate, day, providers)


async def _answer(url: str, params: dict[str, str], *, client: httpx.AsyncClient) -> Any:
    """The answer's JSON with every number exact, or None when Frankfurter has no such rate."""
    answer = await client.get(
        url, params=params, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
    )
    if answer.status_code == 404 and _says(answer, "not found"):
        return None
    if answer.status_code == 422 and _says(answer, "invalid currency"):
        return None
    if answer.status_code != 200:
        raise SourceFailed(f"http {answer.status_code}")
    try:
        return json.loads(answer.text, parse_float=Decimal)
    except ValueError as error:
        raise SourceFailed("unexpected shape") from error


async def _official(code: str, today: date, *, client: httpx.AsyncClient) -> _Rate | None:
    payload = await _answer(API_URL + code, {"providers": "ECB"}, client=client)
    return None if payload is None else _row(payload, code, today)


async def _average(code: str, today: date, *, client: httpx.AsyncClient) -> _Rate | None:
    params = {"base": "GBP", "quotes": code, "expand": "providers"}
    payload = await _answer(RATES_URL, params, client=client)
    if payload is None or payload == []:
        return None
    if not isinstance(payload, list) or len(payload) != 1:
        raise SourceFailed("unexpected shape")
    return _row(payload[0], code, today)


def _far_from_own_bank(found: _Rate, code: str) -> bool:
    """True when the currency's own central bank is more than 10% apart from the shown rate, or
    it gives no figure and was that far apart when last checked."""
    banks, apart = _central_banks()
    own = banks.get(code, [])
    figures = [
        figure
        for key, figure in found.providers
        # A dataset's key is its provider's, a dot and its name (BOL.REFERENCE).
        if key.split(".")[0] in own
    ]
    if not figures:
        return code in apart
    return any(max(found.rate, f) > MOST_APART * min(found.rate, f) for f in figures)


def conversion_of(rate: Decimal, code: str, amount: MoneyValue) -> Conversion | None:
    """What `amount` pounds is, or None when `data/currencies.json` has no decimal places for the
    currency. Rounded once, to the minor unit (`app.money`)."""
    try:
        converted = to_minor(convert_exact(amount, rate), code)
    except UnknownCurrency:
        return None
    except ArithmeticError as error:
        raise SourceFailed("rate out of range") from error
    return Conversion(amount=amount, converted=converted)


def _not_known(place: TripPlace, missing: str) -> Money:
    return Money(
        kind="money",
        state="not_known",
        country=place.country,
        missing=missing,
        sources=[SourceLabel(status="unavailable", source=FRANKFURTER)],
    )


def _pounds(area: AreaCurrencies, currency: Currency) -> Money:
    return Money(
        kind="money",
        state="filled",
        to_currency="GBP",
        country=area.name,
        currency_name=currency.name,
        currency_source=area.source,
        sources=[area.source],
    )


def _at_par(area: AreaCurrencies, currency: Currency, par: dict[str, str]) -> Money:
    """A currency its government states is worth one pound sterling: the rate is 1, from there."""
    label = SourceLabel(
        status="cached",
        source=par["source_name"],
        source_url=par["source_url"],
        data_date=date.fromisoformat(par["checked"]),
        date_kind="downloaded",
    )
    return Money(
        kind="money",
        state="filled",
        to_currency=currency.code,
        country=area.name,
        currency_name=currency.name,
        currency_source=area.source,
        rate=Decimal(1),
        rate_kind="official",
        conversion=conversion_of(Decimal(1), currency.code, SHOWN_AMOUNT),
        sources=[label],
    )


async def money_for(place: TripPlace, *, client: httpx.AsyncClient, today: date) -> Money:
    """The money card for `place`: the pounds card, a rate, Not known or Unavailable."""
    area = None if place.country_code is None else currencies_at(place.country_code)
    if area is None or not area.currencies:
        name = place.country if area is None else area.name
        return _not_known(place, f"the currency used in {name}")
    if len(area.currencies) > 1:
        return _not_known(place, f"one exchange rate: {area.name} has more than one currency")
    (currency,) = area.currencies
    if currency.code == "GBP":
        return _pounds(area, currency)
    if (par := _sterling_par().get(currency.code)) is not None:
        return _at_par(area, currency, par)
    kind: Literal["official", "average"] = "official"
    try:
        found = await _official(currency.code, today, client=client)
        if found is None:
            kind = "average"
            found = await _average(currency.code, today, client=client)
        conversion = (
            None if found is None else conversion_of(found.rate, currency.code, SHOWN_AMOUNT)
        )
    except (httpx.HTTPError, SourceFailed) as error:
        log.error("exchange_rate_failed", source=FRANKFURTER, error=type(error).__name__)
        return Money(
            kind="money",
            state="error",
            country=area.name,
            sources=[SourceLabel(status="unavailable", source=FRANKFURTER)],
        )
    if found is not None and kind == "average" and _far_from_own_bank(found, currency.code):
        found = None
    known: dict[str, Any] = {
        "kind": "money",
        "to_currency": currency.code,
        "country": area.name,
        "currency_name": currency.name,
        "currency_source": area.source,
    }
    if found is None:
        return Money(
            **known,
            state="not_known",
            missing=f"an exchange rate for the {currency.name}",
            sources=[SourceLabel(status="unavailable", source=FRANKFURTER)],
        )
    label = SourceLabel(
        status="live",
        source=FRANKFURTER,
        source_url=SITE_URL,
        captured_at=datetime.now(UTC),
        data_date=found.day,
    )
    return Money(
        **known,
        state="filled",
        rate=found.rate,
        rate_date=found.day,
        rate_kind=kind,
        rate_publisher=ECB_NAME if kind == "official" else None,
        conversion=conversion,
        sources=[label],
    )
