"""Budget parsing: the traveller's words to exact pence, or a question (never a guess).

Every expected figure is worked by hand from the traveller's words. Pence rule: 1 pound = 100 pence
(GBP's minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
"""

import pytest

from app.brief.budget import OtherCurrency, Pounds, Unclear, format_pounds, parse_budget
from app.contract.common import MoneyValue


def pence(amount_minor: int) -> Pounds:
    return Pounds(MoneyValue(amount_minor=amount_minor, currency="GBP"))


def test_parse_budget_pound_sign_whole_pounds_gives_pence() -> None:
    """Working: "£800" is 800 pounds; 800 x 100 = 80,000 pence.

    Source: the traveller's words "£800"; 1 pound = 100 pence (GBP's minor-unit exponent 2,
    backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("£800") == pence(80_000)


def test_parse_budget_pounds_word_gives_pence() -> None:
    """Working: "800 pounds" is 800 pounds; 800 x 100 = 80,000 pence.

    Source: the traveller's words "800 pounds"; 1 pound = 100 pence (GBP's minor-unit exponent 2,
    backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("800 pounds") == pence(80_000)


def test_parse_budget_quid_gives_pence() -> None:
    """Working: "800 quid" is 800 pounds; 800 x 100 = 80,000 pence.

    Source: the traveller's words "800 quid" (slang for pounds); 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("800 quid") == pence(80_000)


def test_parse_budget_k_means_thousand() -> None:
    """Working: "£1.2k" is 1.2 x 1,000 = 1,200 pounds; 1,200 x 100 = 120,000 pence.

    Source: k means thousand, the traveller's shorthand; 1 pound = 100 pence (GBP's minor-unit
    exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("£1.2k") == pence(120_000)


def test_parse_budget_thousands_comma_and_pence() -> None:
    """Working: "£1,250.50" is 1,250.50 pounds; 1,250.50 x 100 = 125,050 pence.

    Source: the traveller's words "£1,250.50" (comma groups thousands); 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("£1,250.50") == pence(125_050)


def test_parse_budget_gbp_code_before_figure() -> None:
    """Working: "GBP 800" is 800 pounds; 800 x 100 = 80,000 pence.

    Source: the traveller's words "GBP 800" (ISO 4217 code for pounds); 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("GBP 800") == pence(80_000)


def test_parse_budget_gbp_code_after_figure() -> None:
    """Working: "800 GBP" is 800 pounds; 800 x 100 = 80,000 pence.

    Source: the traveller's words "800 GBP" (ISO 4217 code for pounds); 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("800 GBP") == pence(80_000)


def test_parse_budget_k_with_four_decimals_is_whole_pence() -> None:
    """Working: "£1.2345k" is 1.2345 x 1,000 = 1,234.50 pounds; 1,234.50 x 100 = 123,450 pence.

    Source: k means thousand, the traveller's shorthand; 1 pound = 100 pence (GBP's minor-unit
    exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One). Exactly whole pence, so
    nothing is rounded.
    """
    assert parse_budget("£1.2345k") == pence(123_450)


def test_parse_budget_about_before_figure_is_ignored() -> None:
    """Working: "about £800" is the figure 800 pounds with a hedge; 800 x 100 = 80,000 pence.

    Source: the traveller's words "about £800"; 1 pound = 100 pence (GBP's minor-unit exponent 2,
    backend/src/app/data/currencies.json, ISO 4217 List One). The brief agent restates the figure
    for the traveller to confirm (BRIEF-02).
    """
    assert parse_budget("about £800") == pence(80_000)


def test_parse_budget_other_hedges_are_ignored() -> None:
    """Working: "around", "roughly", "up to", "max" and "under" before "£800" all leave 800 pounds;
    800 x 100 = 80,000 pence.

    Source: the traveller's words (for example "up to £800"); 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One). The brief
    agent restates the figure for the traveller to confirm (BRIEF-02).
    """
    for text in ("around £800", "roughly 800 quid", "up to £800", "max £800", "under 800 pounds"):
        assert parse_budget(text) == pence(80_000), text


def test_parse_budget_euros_word_is_named_not_converted() -> None:
    """Working: "800 euros" names the euro; the result is the ISO 4217 code EUR and no amount,
    because no exchange rate is applied here.

    Source: the traveller's words "800 euros"; EUR is the ISO 4217 code for the euro. Conversion
    needs a dated rate (decision 0011, rule 3), so none happens in parsing.
    """
    assert parse_budget("800 euros") == OtherCurrency("EUR")


def test_parse_budget_euro_sign_is_named_not_converted() -> None:
    """Working: "€800" names the euro; the result is the ISO 4217 code EUR and no amount.

    Source: the traveller's words "€800"; EUR is the ISO 4217 code for the euro. No rate is
    applied (decision 0011, rule 3).
    """
    assert parse_budget("€800") == OtherCurrency("EUR")


def test_parse_budget_eur_and_usd_codes_are_named() -> None:
    """Working: "EUR 800" names EUR and "800 USD" names USD; neither gives an amount.

    Source: the traveller's words; EUR and USD are ISO 4217 codes (the euro and the US dollar). No
    rate is applied (decision 0011, rule 3).
    """
    assert parse_budget("EUR 800") == OtherCurrency("EUR")
    assert parse_budget("800 USD") == OtherCurrency("USD")


def test_parse_budget_dollar_sign_or_word_is_unclear() -> None:
    """Working: "$" and "dollars" fit the US, Canadian, Australian and other dollars, so the
    currency is not known: unclear, not USD.

    Source: the traveller's words "$800" and "800 dollars"; "$" is shared by several ISO 4217
    currencies. Never guess a currency; ask.
    """
    assert parse_budget("$800") == Unclear("$800")
    assert parse_budget("800 dollars") == Unclear("800 dollars")


def test_parse_budget_no_currency_is_unclear() -> None:
    """Working: "800" and "about 800" carry no currency, so pounds are not assumed: unclear.

    Source: the traveller's words "800"; a figure with no currency could be any currency. Never
    assume pounds; ask.
    """
    assert parse_budget("800") == Unclear("800")
    assert parse_budget("about 800") == Unclear("about 800")


def test_parse_budget_zero_is_unclear() -> None:
    """Working: "£0", "0 pounds" and "€0" are 0 x 100 = 0 pence or zero euros: not a budget to plan
    with, so unclear.

    Source: the traveller's words; a zero budget is far more likely a slip than a request, so the
    traveller is asked.
    """
    for text in ("£0", "0 pounds", "£0.00", "€0"):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_negative_is_unclear() -> None:
    """Working: "-£800" and "£-800" are minus 800 pounds, which is not a budget: unclear.

    Source: the traveller's words; a budget cannot be below zero.
    """
    for text in ("-£800", "£-800", "-800 pounds", "-€800"):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_empty_text_is_unclear() -> None:
    """Working: empty or blank text holds no figure: unclear.

    Source: the traveller's words (none).
    """
    assert parse_budget("") == Unclear("")
    assert parse_budget("   ") == Unclear("   ")


def test_parse_budget_more_than_whole_pence_is_unclear() -> None:
    """Working: "£12.345" is 12.345 x 100 = 1,234.5 pence, not whole pence: unclear.

    Source: the traveller's words "£12.345"; XX is rounded and the traveller is asked.
    """
    assert parse_budget("£12.345") == Unclear("£12.345")


def test_parse_budget_two_figures_or_a_range_is_unclear() -> None:
    """Working: "£800-£1000" and "800 to 1000 pounds" hold two figures (800 and 1,000): unclear.

    Source: the traveller's words; picking one of two figures would invent a budget, so the
    traveller is asked.
    """
    for text in ("£800-£1000", "800 to 1000 pounds", "£800 or £1000", "800 - 1000 quid"):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_words_with_no_figure_are_unclear() -> None:
    """Working: "cheap" and "a few hundred quid" hold no figure: unclear.

    Source: the traveller's words; a vague size is not an amount, so the traveller is asked.
    """
    for text in ("cheap", "a few hundred quid", "as little as possible"):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_misplaced_comma_is_unclear() -> None:
    """Working: "£1,25" has a comma that is not a thousands separator (a group of 2
    digits): it could mean 125 or 1,250, so unclear.

    Source: the traveller's words "£1,25"; never guess between readings.
    """
    for text in ("£1,25", "£12,34", "£1,2500"):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_per_person_figure_is_unclear() -> None:
    """Working: "£800pp" and "£800 per person" give a cost for one person, not the trip's budget
    (800 x number of travellers is a different figure): unclear.

    Source: the traveller's words; the trip total is not known from a per-person figure, and the
    model must not multiply (decision 0011, rule 3), so the traveller is asked.
    """
    for text in ("£800pp", "£800 pp", "£800 per person", "800 quid each"):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_ignores_case_and_spaces() -> None:
    """Working: "  £800  ", "800 POUNDS" and "gbp   800" are 800 pounds; 800 x 100 = 80,000 pence.

    Source: the traveller's words; case and spacing carry no meaning; 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    for text in ("  £800  ", "800 POUNDS", "gbp   800", "£ 800", "800Pounds"):
        assert parse_budget(text) == pence(80_000), text


def test_format_pounds_whole_pounds_has_no_pence() -> None:
    """Working: 80,000 pence / 100 = 800 pounds exactly, shown "£800" (no ".00").

    Source: the brief's figure 80,000 pence; 1 pound = 100 pence (GBP's minor-unit exponent 2,
    backend/src/app/data/currencies.json).
    """
    assert format_pounds(MoneyValue(amount_minor=80_000, currency="GBP")) == "£800"


def test_format_pounds_thousands_and_pence() -> None:
    """Working: 125,050 pence / 100 = 1,250.50 pounds, shown "£1,250.50" with a thousands comma.

    Source: the brief's figure 125,050 pence; 1 pound = 100 pence (GBP's minor-unit exponent 2,
    backend/src/app/data/currencies.json).
    """
    assert format_pounds(MoneyValue(amount_minor=125_050, currency="GBP")) == "£1,250.50"


def test_format_pounds_refuses_another_currency() -> None:
    """Working: 80,000 cents of EUR is not pounds, so nothing is shown as "£" (never converted).

    Source: decision 0011 rule 3 (no conversion outside tested code); the brief holds pounds only.
    """
    with pytest.raises(ValueError, match="pounds only"):
        format_pounds(MoneyValue(amount_minor=80_000, currency="EUR"))


def test_parse_budget_pound_total_phrases_give_pence() -> None:
    """Working: "£800" with a trailing total phrase is 800 pounds; 800 x 100 = 80,000 pence.

    "in total", "total", "altogether", "all in" and "all-in" only say the figure is the whole
    budget, so they are dropped, like a hedge.

    Source: the traveller's words "£800 in total" and the like; 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    for text in ("£800 in total", "£800 total", "£800 altogether", "£800 all in", "£800 all-in"):
        assert parse_budget(text) == pence(80_000), text


def test_parse_budget_thousands_comma_with_total_phrase() -> None:
    """Working: "£1,200" is 1,200 pounds; 1,200 x 100 = 120,000 pence.

    Source: the traveller's words "£1,200 in total"; 1 pound = 100 pence (GBP's minor-unit
    exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("£1,200 in total") == pence(120_000)


def test_parse_budget_leading_budget_words_are_dropped() -> None:
    """Working: "budget £800 in total" and "budget of £800" are 800 pounds; 800 x 100 = 80,000
    pence.

    Source: the traveller's words; 1 pound = 100 pence (GBP's minor-unit exponent 2,
    backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("budget £800 in total") == pence(80_000)
    assert parse_budget("budget of £800") == pence(80_000)


def test_parse_budget_hedge_with_total_phrase() -> None:
    """Working: "about £800 in total" is 800 pounds; 800 x 100 = 80,000 pence.

    Source: the traveller's words; 1 pound = 100 pence (GBP's minor-unit exponent 2,
    backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("about £800 in total") == pence(80_000)


def test_parse_budget_euro_total_is_named_not_converted() -> None:
    """Working: "€800 in total" names euros; no conversion, so no figure is worked out.

    Source: the traveller's words "€800 in total"; ISO 4217 code EUR for the euro sign.
    """
    assert parse_budget("€800 in total") == OtherCurrency("EUR")


@pytest.mark.parametrize(
    "text",
    [
        "£800 per person",
        "£800 each",
        "£800 pp",
        "in total",
        "budget",
        "£0 in total",
        "£800 total in total",
        "£800 per person in total",
        "£800 pp all in",
    ],
)
def test_parse_budget_total_phrase_does_not_make_unclear_text_clear(text: str) -> None:
    """Working: no amount is read, so no figure is worked out; the answer stays Unclear.

    Source: the traveller's words; a per-person, bare, zero or doubled-total text is not one
    exact total (a zero budget is a likely slip, decision 0011 rule 4).
    """
    assert parse_budget(text) == Unclear(text)


# --- "for two" and its kin (#496) ---


def test_parse_budget_for_two_is_the_total() -> None:
    """Working: "£800 for two" is 800 pounds for everyone, never 800 x 2; 800 x 100 = 80,000 pence.

    Source: the owner's answer of 26 Dec 2026, "Yes, it's the total" (decision register, #496);
    1 pound = 100 pence (GBP's minor-unit exponent 2, backend/src/app/data/currencies.json, ISO
    4217 List One).
    """
    for text in (
        "£800 for two",
        "about £800 for two",
        "about £800 for 2",
        "£800 for the two of us",
        "£800 for two of us",
        "£800 for both of us",
        "£800 for us both",
        "£800 for all of us",
        "£800 for 2 people",
        "800 pounds for two adults",
        "budget of £800 for four",
        "£800 in total for two",
        "£800 for two in total",
    ):
        assert parse_budget(text) == pence(80_000), text


def test_parse_budget_a_price_for_each_person_stays_unclear() -> None:
    """Working: a price for each person is not the total, and one person's share of a trip for more
    is not either, so no figure is worked out.

    Source: the owner's answer of 26 Dec 2026 (decision register, #496): "£800 each" and "£800 per
    person" are still asked about.
    """
    for text in (
        "£800 each",
        "£800 each for two",
        "£800 for two each",
        "£800pp",
        "£800pp for two",
        "£800 per person",
        "£800 per person for two",
        "£800 for each of us",
        "£800 for one",
        "£800 for 1",
        "£800 for 1 person",
    ):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_for_a_time_or_a_part_of_the_trip_stays_unclear() -> None:
    """Working: "for two nights" or "for flights" may be a part of the budget, so no figure is
    worked out.

    Source: the traveller's words; only a number of people is the owner's answer of 26 Dec 2026
    (decision register, #496).
    """
    for text in (
        "£800 for two nights",
        "£800 for 2 weeks",
        "£800 for flights",
        "£800 for two for flights",
        "£800 for two for two",
        "£800 for 0",
    ):
        assert parse_budget(text) == Unclear(text), text


def test_parse_budget_other_currency_for_two_is_still_named() -> None:
    """Working: "€900 for two" names euros; no conversion, so no figure is worked out.

    Source: the traveller's words "€900 for two"; ISO 4217 code EUR for the euro sign.
    """
    assert parse_budget("€900 for two") == OtherCurrency("EUR")


# The ceiling (#501, agent's call, 26 Dec 2026): above £1,000,000 is unclear, and never raises.


def test_parse_budget_at_the_ceiling_gives_pence() -> None:
    """Working: £1,000,000 is 1,000,000 x 100 = 100,000,000 pence.

    Source: the ceiling in the decisions register, 26 Dec 2026; 1 pound = 100 pence (GBP's
    minor-unit exponent 2, backend/src/app/data/currencies.json, ISO 4217 List One).
    """
    assert parse_budget("£1,000,000") == pence(100_000_000)
    assert parse_budget("£1000k") == pence(100_000_000)


@pytest.mark.parametrize(
    "text",
    [
        "£1,000,001",
        "£1,000,000.01",
        "£1001k",
        "£" + "9" * 27,
        "£" + "9" * 300,
        "9" * 300 + " pounds",
        "£" + "9" * 300 + "k",
    ],
    ids=["one_over", "one_penny_over", "k_over", "27_digits", "300_digits", "words", "k_300"],
)
def test_parse_budget_over_the_ceiling_is_unclear(text: str) -> None:
    """Working: each is more than £1,000,000 (1,000,001 and 1,000,000.01 are above it; 1001k is
    1,001,000; 27 and 300 nines are far above). Source: the register's ceiling, 26 Dec 2026.
    """
    assert parse_budget(text) == Unclear(text)
