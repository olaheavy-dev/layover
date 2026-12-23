"""Tests for the exchange rate card (app.sources.exchange_rate), issue #433.

Expected failure before the adapter exists: `app.sources.exchange_rate` cannot be imported.

Frankfurter v2 (https://frankfurter.dev/): `GET /v2/rate/{base}/{quote}` answers
`{"date","base","quote","rate"}`; `providers=ECB` limits it to the European Central Bank's
reference rates, and answers 404 `{"status":404,"message":"not found"}` for a currency the Bank
does not publish. Then `GET /v2/rates?base=GBP&quotes={code}&expand=providers` gives a list of one
row: Frankfurter's own rate with each provider's figure behind it. `data/central_banks.json` says
which providers are the currency's own central bank.
The recordings in tests/recorded/frankfurter/ hold the body as the text it arrived as, except that
only the provider rows in KEPT_PROVIDERS are kept: a provider's figures stay under its own terms,
and some forbid republishing them. The `live` test rewrites them in that trimmed form.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.contract.common import GeoPoint, MoneyValue
from app.contract.place import TripPlace
from app.contract.widgets.money import Money
from app.sources import exchange_rate, osm_dining
from app.sources.exchange_rate import money_for
from tests.facts.places import LISBON, LONDON
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording

API = "https://api.frankfurter.dev/v2/rate/GBP/"
RATES = "https://api.frankfurter.dev/v2/rates"
# The recordings' day: the adapter refuses a rate from the future or older than 14 days.
TODAY = date(2026, 12, 22)
RECORDINGS = {
    "ecb-eur": ("EUR", "ECB"),
    "ecb-mad": ("MAD", "ECB"),
    "average-mad": ("MAD", None),
    "average-cup": ("CUP", None),
    "average-vnd": ("VND", None),
}

# The providers whose rows a recording may hold: the ones the tests need, none of which was found
# to publish terms (Banco Central de Cuba, Bank Al-Maghrib, Central Bank of Myanmar).
KEPT_PROVIDERS = frozenset({"BCC", "BAM", "CBM"})

Handler = Callable[[httpx.Request], httpx.Response]


def trimmed(body: str) -> str:
    """`body` without the provider rows outside KEPT_PROVIDERS; every other character as sent."""

    def rows(found: re.Match[str]) -> str:
        kept = [
            row
            for row in re.findall(r"\{[^{}]*\}", found[1])
            if json.loads(row)["key"].split(".")[0] in KEPT_PROVIDERS
        ]
        return f'"providers":[{",".join(kept)}]'

    return re.sub(r'"providers":\[(.*?)\]', rows, body)


def place(name: str, country: str, code: str | None, place_id: str = "Q0") -> TripPlace:
    return TripPlace(
        id=place_id,
        name=name,
        country=country,
        country_code=code,
        kind="town",
        position=GeoPoint(lat=1, lon=1),
        facts_at=None,
    )


MARRAKESH = place("Marrakesh", "Morocco", "MA", "Q101625")


def recorded(name: str) -> httpx.Response:
    response = load_recording("frankfurter", name).response
    return httpx.Response(response["status"], text=response["body"])


def rate_text(quote: str, rate: str, day: str = "2026-12-22") -> httpx.Response:
    """A rate body with `rate` written exactly as given."""
    return httpx.Response(
        200, text=f'{{"date":"{day}","base":"GBP","quote":"{quote}","rate":{rate}}}'
    )


def row_text(
    quote: str,
    rate: str,
    banks: dict[str, str] | None = None,
    day: str = "2026-12-22",
) -> httpx.Response:
    """An average's body: the rate, and each of `banks`' figures, written exactly as given."""
    providers = ",".join(
        f'{{"key":"{key}","date":"{day}","rate":{figure}}}' for key, figure in (banks or {}).items()
    )
    behind = f',"providers":[{providers}]' if banks else ""
    return httpx.Response(
        200, text=f'[{{"date":"{day}","base":"GBP","quote":"{quote}","rate":{rate}{behind}}}]'
    )


def average_of(quote: str) -> str:
    return f"{RATES}?base=GBP&quotes={quote}&expand=providers"


def not_found() -> httpx.Response:
    return httpx.Response(404, json={"status": 404, "message": "not found"})


async def money(
    where: TripPlace, *answers: httpx.Response | Exception
) -> tuple[Money, list[httpx.Request]]:
    """The card for `where`, with the source answering `answers` in order."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        answer = answers[len(seen) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await money_for(where, client=client, today=TODAY), seen


@pytest.mark.anyio
async def test_money_for_an_ecb_currency_is_official() -> None:
    """Lisbon gets the Bank's own rate, named, with one call.

    Working: the recording for EUR with providers=ECB gives date 2026-12-22 and rate 1.196; PT's
    one currency is the euro, so it is the only call.
    Source: tests/recorded/frankfurter/ecb-eur.json (captured 22 Dec 2026).
    """
    card, seen = await money(LISBON, recorded("ecb-eur"))
    assert card.state == "filled"
    assert (card.from_currency, card.to_currency) == ("GBP", "EUR")
    assert (card.rate, card.rate_date) == (Decimal("1.196"), date(2026, 12, 22))
    assert (card.rate_kind, card.rate_publisher) == ("official", "European Central Bank")
    assert (card.country, card.currency_name) == ("Portugal", "euro")
    assert card.currency_source is not None
    assert card.currency_source.source == "Wikidata"
    (label,) = card.sources
    assert (label.status, label.source, label.data_date) == (
        "live",
        "Frankfurter",
        date(2026, 12, 22),
    )
    assert label.captured_at is not None
    assert [str(r.url) for r in seen] == [f"{API}EUR?providers=ECB"]
    assert seen[0].headers["user-agent"] == osm_dining.USER_AGENT


@pytest.mark.anyio
async def test_money_for_converts_100_pounds_at_the_rate() -> None:
    """The card shows what £100 is.

    Working: £100 = 10000 pence. 100 x 1.196 = 119.60 euros exactly = 11960 cents.
    Source: the rate in tests/recorded/frankfurter/ecb-eur.json (1.196, 22 Dec 2026); EUR exponent
    2 (data/currencies.json); half up once (register, 21 Nov 2026).
    """
    card, _ = await money(LISBON, recorded("ecb-eur"))
    assert card.conversion is not None
    assert card.conversion.amount == MoneyValue(amount_minor=10000, currency="GBP")
    assert card.conversion.converted == MoneyValue(amount_minor=11960, currency="EUR")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("code", "rate", "amount"),
    [("JP", "190.555", 19056), ("MA", "13.2462", 132462), ("KW", "0.41235", 41235)],
    ids=["no decimal places", "two", "three"],
)
async def test_money_for_converts_into_the_currencys_own_minor_unit(
    code: str, rate: str, amount: int
) -> None:
    """Working: 100 x 190.555 = 19055.5 yen, no places, half up 19056. 100 x 13.2462 = 1324.62
    dirhams = 132462. 100 x 0.41235 = 41.235 dinars = 41235 fils. The rates are made up.
    Source: CLDR 49 `_digits` (JPY 0, DEFAULT 2, KWD 3) in data/currencies.json."""
    quote = {"JP": "JPY", "MA": "MAD", "KW": "KWD"}[code]
    where = LISBON.model_copy(update={"country_code": code})
    card, _ = await money(where, rate_text(quote, rate))
    assert card.conversion is not None
    assert card.conversion.converted == MoneyValue(amount_minor=amount, currency=quote)


@pytest.mark.anyio
async def test_money_for_a_currency_with_no_recorded_decimal_places_has_no_conversion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The rate is shown, and no converted amount is worked out or guessed.

    Working: with only the pound's decimal places known, how to round £100 in Hong Kong dollars is
    not known.
    Source: decision 0011 rule 4.
    """
    monkeypatch.setattr("app.money._exponents", lambda: {"GBP": 2})
    card, _ = await money(
        LISBON.model_copy(update={"country_code": "HK"}), rate_text("HKD", "10.5")
    )
    assert (card.state, card.rate) == ("filled", Decimal("10.5"))
    assert card.conversion is None


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("rate", "cents"), [("1.1960499", 11960), ("1.19605", 11961), ("1.1960501", 11961)]
)
async def test_money_for_conversion_rounds_half_a_cent_up(rate: str, cents: int) -> None:
    """The conversion is rounded once, half up, to the cent. A rate is never negative.

    Working: 100 x 1.1960499 = 119.60499 (below half a cent: 11960). 100 x 1.19605 = 119.605
    (exactly half: up, 11961). 100 x 1.1960501 = 119.60501 (above: 11961).
    Source: the register line of 21 Nov 2026 (money rounds half up to the minor unit).
    """
    card, _ = await money(LISBON, rate_text("EUR", rate))
    assert card.conversion is not None
    assert card.conversion.converted.amount_minor == cents
    assert str(card.rate) == rate  # the rate itself is shown as given, not rounded


@pytest.mark.anyio
async def test_money_for_reads_the_rate_from_the_text_as_a_decimal() -> None:
    """No float ever holds the rate.

    Working: "1.10" read as a float prints "1.1", and 0.12345678901234567890 loses its last
    digits; read as Decimal from the text both stay as written.
    Source: https://docs.python.org/3/library/json.html (parse_float).
    """
    for text in ("1.10", "0.12345678901234567890"):
        card, _ = await money(LISBON, rate_text("EUR", text))
        assert str(card.rate) == text


@pytest.mark.anyio
async def test_money_for_a_currency_the_ecb_lacks_is_an_average() -> None:
    """The Moroccan dirham has no Bank rate, so the average is shown and named as one.

    Working: the ECB call for MAD answers 404; the call without providers gives 13.2462.
    100 x 13.2462 = 1324.62 dirhams = 132462 centimes (MAD takes CLDR's DEFAULT, 2 places).
    Source: tests/recorded/frankfurter/ecb-mad.json and average-mad.json (22 Dec 2026);
    register, 22 Dec 2026: "ECB, then labelled average".
    """
    card, seen = await money(MARRAKESH, recorded("ecb-mad"), recorded("average-mad"))
    assert card.state == "filled"
    assert (card.rate_kind, card.rate_publisher) == ("average", None)
    assert card.rate == Decimal("13.2462")
    assert card.conversion is not None
    assert card.conversion.converted == MoneyValue(amount_minor=132462, currency="MAD")
    assert [str(r.url) for r in seen] == [f"{API}MAD?providers=ECB", average_of("MAD")]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "answers",
    [
        [not_found(), not_found()],
        [httpx.Response(422, json={"status": 422, "message": "invalid currency: MAD"})] * 2,
    ],
    ids=["no provider has it", "not a currency Frankfurter knows"],
)
async def test_money_for_no_rate_anywhere_is_not_known(answers: list[httpx.Response]) -> None:
    """Working: 404 from the Bank and from the average, or "invalid currency", means no provider
    has a rate: the card says so, with no figure.
    Source: decision 0011 rule 4; answers as Frankfurter v2 gave them on 22 Dec 2026."""
    card, _ = await money(MARRAKESH, *answers)
    assert card.state == "not_known"
    assert card.missing == "an exchange rate for the Moroccan dirham"
    assert (card.rate, card.conversion) == (None, None)
    assert card.currency_name == "Moroccan dirham"
    assert [s.status for s in card.sources] == ["unavailable"]


ECB_DOWN: dict[str, httpx.Response | Exception] = {
    "timeout": httpx.ReadTimeout("slow"),
    "server error": httpx.Response(503, text="down"),
    "rate limited": httpx.Response(429, json={"status": 429, "message": "too many"}),
    "another 404": httpx.Response(404, text="<html>gone</html>"),
    "another 422": httpx.Response(422, json={"status": 422, "message": "invalid provider"}),
    "not JSON": httpx.Response(200, text="oops"),
    "a list": httpx.Response(200, json=[]),
    "no rate": httpx.Response(200, json={"date": "2026-12-22", "base": "GBP", "quote": "MAD"}),
    "a zero rate": rate_text("MAD", "0"),
    "a rate that is true": rate_text("MAD", "true"),
    "a rate that is NaN": rate_text("MAD", "NaN"),
    "another currency": rate_text("EUR", "1.2"),
    "a bad date": rate_text("MAD", "1.2", day="today"),
}


@pytest.mark.anyio
@pytest.mark.parametrize("case", list(ECB_DOWN))
async def test_money_for_ecb_down_is_unavailable_and_never_the_average(case: str) -> None:
    """Working: the Bank's call failed, so whether it covers the currency is not known: one call,
    an Unavailable card and no figure.
    Source: register, 22 Dec 2026: "ECB, then labelled average"; decision 0011 rule 4."""
    card, seen = await money(MARRAKESH, ECB_DOWN[case])
    assert card.state == "error"
    assert (card.rate, card.conversion, card.rate_kind) == (None, None, None)
    assert [(s.status, s.source) for s in card.sources] == [("unavailable", "Frankfurter")]
    assert len(seen) == 1


@pytest.mark.anyio
async def test_money_for_a_failed_average_is_unavailable() -> None:
    """Working: the Bank has no MAD (404) and the average call times out: no figure.
    Source: decision 0011 rule 4."""
    card, _ = await money(MARRAKESH, not_found(), httpx.ConnectTimeout("slow"))
    assert (card.state, card.rate) == ("error", None)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "where",
    [LONDON, place("Saint Helier", "Jersey", "JE")],
    ids=["London", "Saint Helier"],
)
async def test_money_for_a_place_that_uses_pounds_makes_no_call(where: TripPlace) -> None:
    """Working: GB and JE each have one currency, GBP, which is the traveller's own, so the card
    states it from Wikidata and nothing is asked.
    Source: backend/src/app/data/country_currencies.json (Q145, Q785)."""
    card, seen = await money(where)
    assert seen == []
    assert (card.state, card.to_currency, card.rate) == ("filled", "GBP", None)
    assert card.currency_name == "pound sterling"
    assert card.currency_source is not None
    assert card.sources == [card.currency_source]


@pytest.mark.anyio
async def test_money_for_a_place_with_its_own_code_names_its_own_area() -> None:
    """Hong Kong is listed under China but uses its own dollar.

    Working: HK is Hong Kong's own code; Wikidata gives Hong Kong one currency, HKD.
    Source: backend/src/app/data/territory_currencies.json.
    """
    hong_kong = place("Hong Kong", "People's Republic of China", "HK", "Q8646")
    card, seen = await money(hong_kong, rate_text("HKD", "10.5"))
    assert (card.country, card.to_currency) == ("Hong Kong", "HKD")
    assert card.currency_name == "Hong Kong dollar"
    assert str(seen[0].url) == f"{API}HKD?providers=ECB"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("where", "missing"),
    [
        (
            place("Panama City", "Panama", "PA"),
            "one exchange rate: Panama has more than one currency",
        ),
        (
            place("Jamestown", "Saint Helena, Ascension and Tristan da Cunha", "SH"),
            "the currency used in Saint Helena, Ascension and Tristan da Cunha",
        ),
        (place("Nowhere", "Nowhere", None), "the currency used in Nowhere"),
        (place("Nowhere", "Nowhere", "ZZ"), "the currency used in Nowhere"),
    ],
    ids=["two currencies", "none", "no code", "a code with no entry"],
)
async def test_money_for_no_single_currency_is_not_known_and_makes_no_call(
    where: TripPlace, missing: str
) -> None:
    """Working: PA has PAB and USD, SH has none, and no code or ZZ names no area: a currency is
    never picked or guessed.
    Source: register, 9 Dec 2026 (several currencies, or none, is Not known)."""
    card, seen = await money(where)
    assert seen == []
    assert (card.state, card.missing) == ("not_known", missing)
    assert (card.to_currency, card.currency_name) == (None, None)


PESO_CARD_MISSING = "an exchange rate for the Cuban peso"
HAVANA = place("Havana", "Cuba", "CU", "Q1563")


@pytest.mark.anyio
async def test_money_for_an_average_far_from_the_own_central_bank_is_not_known() -> None:
    """Cuba's central bank gives a very different rate from the average, so no rate is shown.

    Working: in the recording the Banco Central de Cuba's (BCC) figure is many times the average,
    far more than 10% apart.
    Source: tests/recorded/frankfurter/average-cup.json (22 Dec 2026); register, 22 Dec 2026:
    "Not known over 10%".
    """
    card, _ = await money(HAVANA, not_found(), recorded("average-cup"))
    assert (card.state, card.missing) == ("not_known", PESO_CARD_MISSING)
    assert (card.rate, card.conversion, card.rate_kind) == (None, None, None)
    assert (card.country, card.currency_name) == ("Cuba", "Cuban peso")


@pytest.mark.anyio
async def test_money_for_another_countrys_bank_hides_nothing() -> None:
    """The Central Bank of Myanmar's dong figure is 100 times off, and is not Vietnam's bank's.

    Working: the recording gives 33367 dong, and CBM's (Myanmar) figure is about a hundredth of
    it. Vietnam has no bank among the providers, so the card shows the rate. 100 x 33367 =
    3,336,700 dong, no places.
    Source: tests/recorded/frankfurter/average-vnd.json (22 Dec 2026); data/central_banks.json.
    """
    hanoi = place("Hanoi", "Vietnam", "VN", "Q1858")
    card, _ = await money(hanoi, not_found(), recorded("average-vnd"))
    assert (card.state, card.rate) == ("filled", Decimal("33367"))
    assert card.conversion is not None
    assert card.conversion.converted == MoneyValue(amount_minor=3336700, currency="VND")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("shown", "bank", "state"),
    [
        ("110", "100", "filled"),
        ("110.001", "100", "not_known"),
        ("100", "110", "filled"),
        ("100", "110.001", "not_known"),
    ],
    ids=["10% over", "just over 10% over", "10% under", "just over 10% under"],
)
async def test_money_for_apart_is_the_larger_over_the_smaller(
    shown: str, bank: str, state: str
) -> None:
    """Working: apart = larger / smaller - 1. 110 / 100 - 1 = 0.10, which is not more than 10%.
    110.001 / 100 - 1 = 0.10001, which is. The figures are made up; BAM is Morocco's bank.
    Source: register, 22 Dec 2026: "Not known over 10%"."""
    card, _ = await money(MARRAKESH, not_found(), row_text("MAD", shown, {"BAM": bank}))
    assert card.state == state


@pytest.mark.anyio
async def test_money_for_a_shared_currencys_bank_is_its_own_bank() -> None:
    """The West African CFA franc's bank, BCEAO, is every member's own.

    Working: 900 / 750 - 1 = 0.20, more than 10%. The figures are made up.
    Source: data/central_banks.json (XOF).
    """
    dakar = place("Dakar", "Senegal", "SN")
    card, _ = await money(dakar, not_found(), row_text("XOF", "750", {"BCEAO": "900"}))
    assert card.state == "not_known"


@pytest.mark.anyio
@pytest.mark.parametrize("banks", [None, {"BAM": '"13"'}, {"BAM": "0"}], ids=["none", "text", "0"])
async def test_money_for_a_bank_figure(banks: dict[str, str] | None) -> None:
    """Working: a row with no providers (a pegged currency) is shown; a figure that is not a
    positive number makes the answer unreadable, so no figure.
    Source: decision 0011 rule 4."""
    card, _ = await money(MARRAKESH, not_found(), row_text("MAD", "13", banks))
    assert card.state == ("filled" if banks is None else "error")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "banks", [{"BDI": "30"}, None], ids=["its bank absent", "no providers at all"]
)
async def test_money_for_a_known_far_currency_stays_not_known_without_its_bank(
    banks: dict[str, str] | None,
) -> None:
    """Cuba's bank was over 10% apart when last checked, so silence does not bring the rate back.

    Working: data/central_banks.json lists CUP as apart; the answer holds no figure from BCC.
    The rows are made up.
    Source: register, 22 Dec 2026: "Remember the known ones".
    """
    card, _ = await money(HAVANA, not_found(), row_text("CUP", "30", banks))
    assert (card.state, card.missing) == ("not_known", PESO_CARD_MISSING)
    assert (card.rate, card.conversion) == (None, None)


@pytest.mark.anyio
async def test_money_for_a_known_far_currency_back_within_10_percent_is_shown() -> None:
    """The live figure decides when it is there.

    Working: 31 / 30 - 1 = 0.033, within 10%. The figures are made up.
    Source: the same register line.
    """
    card, _ = await money(HAVANA, not_found(), row_text("CUP", "30", {"BCC": "31"}))
    assert (card.state, card.rate) == ("filled", Decimal("30"))


@pytest.mark.anyio
async def test_money_for_an_unlisted_currency_is_shown_without_its_bank() -> None:
    """Pakistan's bank gave no figure on 22 Dec 2026, and was never far apart.

    Working: PKR has a bank (SBP) and is not listed as apart, so the rate shows. The rate and
    the other provider's row are made up.
    Source: the same register line; data/central_banks.json.
    """
    karachi = place("Karachi", "Pakistan", "PK")
    card, _ = await money(karachi, not_found(), row_text("PKR", "375", {"BDI": "375"}))
    assert (card.state, card.rate) == ("filled", Decimal("375"))


@pytest.mark.anyio
async def test_money_for_an_empty_average_is_not_known() -> None:
    """Working: an empty list means no provider has a rate.
    Source: decision 0011 rule 4."""
    card, _ = await money(MARRAKESH, not_found(), httpx.Response(200, text="[]"))
    assert card.state == "not_known"


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["ecb", "average"])
@pytest.mark.parametrize(
    ("day", "state"),
    [
        ("2026-12-22", "filled"),
        ("2026-12-08", "filled"),
        ("2026-12-07", "error"),
        ("2026-12-23", "error"),
    ],
    ids=["today", "14 days old", "15 days old", "tomorrow"],
)
async def test_money_for_refuses_a_rate_outside_frankfurters_window(
    path: str, day: str, state: str
) -> None:
    """Working: with today 22 Dec 2026, 14 days before is 8 Dec. Frankfurter carries a rate
    forward for 14 days at most, so an older or a future date is not an answer to trust.
    Source: https://frankfurter.dev/methodology/ ("Carry-Forward Snapshot", read 22 Dec 2026)."""
    answers = (
        [rate_text("MAD", "13", day=day)]
        if path == "ecb"
        else [not_found(), row_text("MAD", "13", day=day)]
    )
    card, _ = await money(MARRAKESH, *answers)
    assert card.state == state


@pytest.mark.anyio
async def test_money_for_a_rate_too_large_to_convert_is_unavailable() -> None:
    """Working: 100 x 1E+999999 is past Decimal's largest number.
    Source: https://docs.python.org/3/library/decimal.html#signals (Overflow)."""
    card, _ = await money(LISBON, rate_text("EUR", "1e999999"))
    assert (card.state, card.rate) == ("error", None)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("where", "code", "publisher"),
    [
        (place("Gibraltar", "Gibraltar", "GI", "Q1410"), "GIP", "HM Government of Gibraltar"),
        (
            place("Stanley", "Falkland Islands", "FK", "Q9262"),
            "FKP",
            "Falkland Islands Government",
        ),
    ],
    ids=["Gibraltar", "Falkland Islands"],
)
async def test_money_for_a_currency_at_par_with_sterling_comes_from_its_government(
    where: TripPlace, code: str, publisher: str
) -> None:
    """Working: one pound of either is one pound sterling by the government's own statement, so
    £100 = 100.00 = 10000 pence. No call is made.
    Source: data/sterling_par.json (Currency Notes Act 2011 s.6; www.gov.fk/finance/currency/,
    both read 22 Dec 2026).
    """
    card, seen = await money(where)
    assert seen == []
    assert (card.state, card.to_currency, card.rate) == ("filled", code, Decimal("1"))
    assert (card.rate_kind, card.rate_publisher, card.rate_date) == ("official", None, None)
    assert card.conversion is not None
    assert card.conversion.converted == MoneyValue(amount_minor=10000, currency=code)
    (label,) = card.sources
    assert (label.status, label.source, label.data_date) == ("cached", publisher, TODAY)
    assert label.source_url is not None


def test_trimming_keeps_the_allowed_rows_and_the_rate_as_sent() -> None:
    """A made-up body: no figure in it is any provider's.

    Working: of BAM, AAA and CBM.X, AAA is not allowed and goes; BAM stays, and CBM.X is a
    dataset of CBM. Every kept number stays as written, the trailing zero of 10.0 included.
    Source: the rule in this module's docstring.
    """
    made_up = (
        '[{"date":"2026-12-22","base":"GBP","quote":"MAD","rate":10.0,"providers":['
        '{"key":"BAM","date":"2026-12-22","rate":20.0},'
        '{"key":"AAA","date":"2026-12-22","rate":30.0,"excluded":true},'
        '{"key":"CBM.X","date":"2026-12-22","rate":40.0,"excluded":true}]}]'
    )
    assert trimmed(made_up) == (
        '[{"date":"2026-12-22","base":"GBP","quote":"MAD","rate":10.0,"providers":['
        '{"key":"BAM","date":"2026-12-22","rate":20.0},'
        '{"key":"CBM.X","date":"2026-12-22","rate":40.0,"excluded":true}]}]'
    )
    assert trimmed('{"rate":1.0}') == '{"rate":1.0}'


@pytest.mark.parametrize("name", list(RECORDINGS))
def test_a_recording_holds_no_provider_outside_the_allowed_list(name: str) -> None:
    """Working: every "key" in the body is a provider row's; each must be allowed.
    Source: the rule in this module's docstring."""
    body = load_recording("frankfurter", name).response["body"]
    keys = {key.split(".")[0] for key in re.findall(r'"key":"([^"]+)"', body)}
    assert keys <= KEPT_PROVIDERS


def _record(name: str, quote: str, provider: str | None) -> None:
    url = API + quote if provider else RATES
    params = (
        {"providers": provider}
        if provider
        else {"base": "GBP", "quotes": quote, "expand": "providers"}
    )
    answer = httpx.get(
        url,
        params=params,
        headers={"User-Agent": osm_dining.USER_AGENT},
        timeout=exchange_rate.TIMEOUT_SECONDS,
    )
    assert answer.status_code in (200, 404)
    recording: dict[str, Any] = {
        "provider": "frankfurter",
        "captured_at": date.today().isoformat(),
        "source": "https://frankfurter.dev/",
        "request": {"method": "GET", "url": url, "params": params},
        "response": {"status": answer.status_code, "body": trimmed(answer.text)},
    }
    Recording.model_validate(recording)
    assert find_secrets(recording) == []
    path = RECORDED_DIR / "frankfurter" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recording, indent=1) + "\n", encoding="utf-8")


@pytest.mark.live
@pytest.mark.parametrize("name", list(RECORDINGS))
def test_live_frankfurter_rewrites_the_recording(name: str) -> None:
    """Calls the real Frankfurter API once and rewrites its recording. A new rate changes the
    figures the tests above work from, so update them with the recording.

    Working: none; it records what the service answers.
    Source: https://frankfurter.dev/
    """
    _record(name, *RECORDINGS[name])
