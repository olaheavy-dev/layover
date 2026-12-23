"""The check on the research agent's own words (build step 3, spec 6c.4; #434).

Every card below is made up for the test. Each test's figures are worked out by hand from those
cards: no expected value comes from the code under test. When the check is in doubt it must fail,
so the cards are shown without the model's sentences.
"""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal

import pytest

from app.agents.figure_check import unsupported
from app.contract.common import MoneyValue, SourceLabel
from app.contract.widgets import Widget
from app.contract.widgets.climate_chart import ClimateChart, ClimateMonth
from app.contract.widgets.daylight import Daylight
from app.contract.widgets.money import Conversion, Money
from app.contract.widgets.place_intro import PlaceIntro
from app.contract.widgets.public_holidays import Holiday, PublicHolidays
from app.contract.widgets.sea_conditions import SeaConditions
from app.contract.widgets.time_difference import TimeDifference

SOURCE = SourceLabel(status="cached", source="Test source", data_date=date(2026, 12, 22))

# May is the travel month: high 22.4, low 13, 5 rainy days. April and June are either side.
CLIMATE = ClimateChart(
    kind="climate_chart",
    state="filled",
    place="Lisbon",
    highlight_month=5,
    averages_period="1991-2020",
    months=[
        ClimateMonth(month=4, high_c=19, low_c=12, rainy_days=8),
        ClimateMonth(month=5, high_c=22.4, low_c=13, rainy_days=5),
        ClimateMonth(month=6, high_c=26, low_c=16, rainy_days=2),
    ],
    sources=[SOURCE],
)
SEA = SeaConditions(
    kind="sea_conditions",
    state="filled",
    place="Lisbon",
    month=5,
    sea_temp_c=17,
    averages_period="May 2023 to May 2026",
    distance_km=21,
    sources=[SOURCE],
)
DAYLIGHT = Daylight(
    kind="daylight",
    state="filled",
    place="Lisbon",
    day=date(2027, 5, 15),
    dates_set=False,
    sunrise=time(6, 24),
    sunset=time(20, 45),
    day_length_minutes=861,  # 14 hours 21 minutes
    sources=[SOURCE],
)
TIME = TimeDifference(
    kind="time_difference",
    state="filled",
    place="New York",
    on_date=date(2027, 5, 15),
    dates_set=False,
    uk_offset_minutes=60,
    place_offset_minutes=-240,
    difference_minutes=-300,  # -240 minus 60
    sources=[SOURCE],
)
HOLIDAYS = PublicHolidays(
    kind="public_holidays",
    state="filled",
    place="Lisbon",
    country="Portugal",
    year=2027,
    month=5,
    holidays=[Holiday(day=date(2027, 5, 1), name="Labour Day")],
    sources=[SOURCE],
)
NO_HOLIDAYS = HOLIDAYS.model_copy(update={"state": "empty", "holidays": []})
MONEY = Money(
    kind="money",
    state="filled",
    to_currency="EUR",
    currency_name="euro",
    currency_source=SOURCE,
    country="Portugal",
    rate=Decimal("1.1712"),
    rate_date=date(2026, 12, 21),
    rate_kind="official",
    # 100 pounds at 1.1712 is 117.12 euros.
    conversion=Conversion(
        amount=MoneyValue(amount_minor=10000, currency="GBP"),
        converted=MoneyValue(amount_minor=11712, currency="EUR"),
    ),
    sources=[SOURCE],
)
# 500 pounds at 1.1712 is 585.60 euros.
MONEY_500 = MONEY.model_copy(
    update={
        "conversion": Conversion(
            amount=MoneyValue(amount_minor=50000, currency="GBP"),
            converted=MoneyValue(amount_minor=58560, currency="EUR"),
        )
    }
)
INTRO = PlaceIntro(
    kind="place_intro",
    state="filled",
    place="Lisbon",
    paragraphs=["Lisbon has about 545,000 people."],
    intro_source="wikivoyage",
    sources=[SOURCE],
)

LISBON: list[Widget] = [CLIMATE]


def passes(text: str, *widgets: Widget) -> bool:
    return unsupported(text, list(widgets), names=("Lisbon", "Portugal")) == []


@pytest.mark.parametrize(
    "text",
    [
        "Expect about 22°C in May.",
        "Highs of about 22°C in May, and lows of 13°C.",
        "In May, highs are around 22 degrees and lows are 13 degrees.",
        "May has about 5 rainy days.",
        "In April, highs are 19°C.",
        "June highs are twenty-six degrees.",
        "Lows of 13°C and highs of about 22°C are typical.",
        "These are averages for 1991 to 2020.",
        "Here is the typical weather for Lisbon.",
        "You may want a light layer in the evening.",
    ],
)
def test_a_figure_shown_on_the_card_passes(text: str) -> None:
    """Working: May's card reads high 22.4, low 13, 5 rainy days; April high 19; June high 26.
    22.4 to the nearest whole degree is 22, so "about 22" passes. "twenty-six" is 26. The period
    on the card is 1991-2020.
    Source: the hand-made CLIMATE card above."""
    assert passes(text, CLIMATE), unsupported(text, [CLIMATE], names=("Lisbon",))


@pytest.mark.parametrize(
    "text",
    [
        "Expect 25°C in May.",
        "It is twenty-five degrees in May.",
        "The festival is on 12 May.",
        "A week costs about £90.",
        "Expect 22°C in May.",  # 22.4 is not 22 unless said as approximate
        "Expect about 23°C in May.",  # 22.4 rounds to 22, not 23
        "Expect about 20°C in May.",  # 22.4 to the nearest whole degree is 22
        "Highs of 13°C are typical.",  # 13 is the low
        "Lows of about 22°C are typical.",  # 22 is the high
        "Highs are 19°C in May.",  # 19 is April's
        "Highs are 19°C.",  # no month named: the travel month is May
        "Highs are 19°C in April and May.",  # May's high is 22.4
        "Expect about 22 in May.",  # no unit
        "Expect about 72°F in May.",
        "Expect -22°C in May.",
        "Expect minus 13 degrees at night.",
        "Highs range from 19 to 25°C.",
        "May has 5 days of sunshine.",
        "May has about 6 rainy days.",
        "It is about 22°C today.",
        "It will not be 22°C.",
        "May is warmer than April.",
        "It is more than 20°C in May.",
        "Expect temperatures in the low twenties.",
        "It rains on a couple of days.",
        "Half of the days are wet.",
        "There is a 20% chance of rain.",
        "Expect about 22°C in Porto.",
        "Expect about 22°C on Friday.",
        "Expect about 22°C in 2030.",
        "Expect about \uff12\uff12°C in May.",
        "It is 22½ degrees.",
        "It hardly ever rains: no rainy days in May.",
        "See https://example.org for more.",
        "It is XXII degrees.",
    ],
)
def test_a_figure_the_cards_do_not_give_fails(text: str) -> None:
    """Working: May reads high 22.4, low 13 and 5 rainy days, April 19, 12 and 8, June 26, 16
    and 2. None of these sentences states one of those in its right month, kind and unit.
    Source: the hand-made CLIMATE card above."""
    assert not passes(text, CLIMATE)


def test_a_figure_only_in_the_question_fails() -> None:
    """Working: the question "Is Lisbon 35°C in May?" is never read: May's high is 22.4.
    Source: the hand-made CLIMATE card above and the brief's example."""
    assert not passes("Yes, expect 35°C in May.", CLIMATE)


def test_no_card_supports_no_figure() -> None:
    """Working: with no card there is nothing a figure can match.
    Source: design 6c.4."""
    assert not passes("Expect about 22°C.")
    assert passes("Layover has no card for that.")


def test_the_sea_figure_needs_the_sea() -> None:
    """Working: the sea card reads 17 in May, 21 km away; the air reads 22.4.
    Source: the hand-made SEA and CLIMATE cards above."""
    assert passes("The sea is about 17°C in May.", SEA)
    assert passes("Highs are about 22°C and the sea is 17°C.", CLIMATE, SEA)
    assert passes("The nearest sea is about 21 km away.", SEA)
    assert not passes("The sea is about 22°C in May.", CLIMATE, SEA)
    assert not passes("Highs are 17°C in May.", CLIMATE, SEA)
    assert not passes("Expect 17°C in May.", SEA)
    assert not passes("The sea is 17°C in June.", SEA)
    assert not passes("The nearest sea is 12 km away.", SEA)


@pytest.mark.parametrize(
    "text",
    [
        "In May the sun rises at 06:24 and sets at 20:45.",
        "Sunrise is 6:24am and sunset 8:45pm.",
        "Days are about 14 hours long in mid May.",
        "There are 14 hours and 21 minutes of daylight on 15 May.",
    ],
)
def test_daylight_as_shown_passes(text: str) -> None:
    """Working: sunrise 06:24, sunset 20:45 (8:45pm), 861 minutes = 14 h 21 min, which to the
    nearest hour is 14; the card's day is 15 May.
    Source: the hand-made DAYLIGHT card above."""
    assert passes(text, DAYLIGHT), unsupported(text, [DAYLIGHT], names=("Lisbon",))


@pytest.mark.parametrize(
    "text",
    [
        "The sun sets at 8:45.",  # 8:45 alone is the morning
        "The sun rises at 20:45.",
        "The sun sets at about 9pm.",
        "Sunset is at noon.",
        "There are 14 hours of daylight.",  # not said as approximate
        "There are about 15 hours of daylight in May.",
        "Days are about 14 hours long in June.",
        "Sunrise on 12 May is 06:24.",
    ],
)
def test_daylight_the_card_does_not_give_fails(text: str) -> None:
    """Working: sunrise 06:24, sunset 20:45, 14 h 21 min, on 15 May.
    Source: the hand-made DAYLIGHT card above."""
    assert not passes(text, DAYLIGHT)


def test_a_time_difference_keeps_its_direction() -> None:
    """Working: -240 minus 60 is -300 minutes, so New York is 5 hours behind the UK.
    Source: the hand-made TIME card above."""
    for text in ("New York is 5 hours behind the UK.", "It is five hours behind the UK."):
        assert unsupported(text, [TIME], names=("New York",)) == [], text
    for text in (
        "New York is 5 hours ahead of the UK.",
        "New York is 4 hours behind the UK.",
        "New York is ahead of the UK.",
        "There is no time difference.",
        "New York is on the same time as the UK.",
    ):
        assert unsupported(text, [TIME], names=("New York",)), text


def test_a_holiday_date_must_be_the_holidays() -> None:
    """Working: one holiday in May 2027, Labour Day on 1 May.
    Source: the hand-made HOLIDAYS card above."""
    assert passes("1 May is a public holiday (Labour Day).", HOLIDAYS)
    assert passes("Labour Day falls on May 1st, 2027.", HOLIDAYS)
    assert passes("There is 1 public holiday in May.", HOLIDAYS)
    assert not passes("12 May is a public holiday.", HOLIDAYS)
    assert not passes("There are 2 public holidays in May.", HOLIDAYS)
    assert not passes("There are no public holidays in May.", HOLIDAYS)
    assert not passes("1 June is a public holiday.", HOLIDAYS)
    assert not passes("15 May is a public holiday.", HOLIDAYS, DAYLIGHT)
    assert passes("There are no public holidays in May.", NO_HOLIDAYS)


def test_money_passes_only_as_the_card_converts_it() -> None:
    """Working: 1 pound is 1.1712 euros; 100 pounds is 117.12 euros; 1.1712 to two places is
    1.17; 117.12 to the nearest euro is 117.
    Source: the hand-made MONEY card above."""
    for text in (
        "£1 is €1.1712.",
        "£1 is about 1.17 euros.",
        "£100 is about €117.",
        "£100 is €117.12.",
        "Portugal uses the euro.",
        "Portugal uses the euro (EUR).",
    ):
        assert passes(text, MONEY), (text, unsupported(text, [MONEY], names=("Portugal",)))
    for text in (
        "£100 is €117.",  # not said as approximate
        "£500 is about €117.",  # 117 is what 100 pounds is
        "£500 is €585.60.",  # the card does not show that conversion
        "£1 is $1.1712.",
        "€1 is £1.17.",
        "£100 is about €600.",
        "Portugal uses the dollar.",
        "A coffee costs €2.",
        "That is about €117.",  # no pounds named
    ):
        assert not passes(text, MONEY), text


def test_500_pounds_passes_when_the_card_shows_it() -> None:
    """Working: 500 pounds at 1.1712 is 585.60 euros, which to the nearest euro is 586.
    Source: the hand-made MONEY_500 card above."""
    assert passes("£500 is €585.60.", MONEY_500)
    assert passes("£500 is about €586.", MONEY_500)
    assert not passes("£500 is about €585.", MONEY_500)


def test_quoted_introduction_text_supports_no_figure() -> None:
    """Working: the introduction is quoted by the card, never retold (design 6c.3), so its
    545,000 does not license the model to say it.
    Source: the hand-made INTRO card above."""
    assert not passes("Lisbon has about 545,000 people.", INTRO)


@pytest.mark.parametrize(
    "text",
    [
        "Lisbon is safe.",
        "It's a safe city.",
        "It is one of the safest places.",
        "You can safely walk at night.",
        "It is unsafe after dark.",
        "There is no danger.",
        "It is not dangerous.",
        "It is risk-free.",
        "There is nothing to worry about.",
        "The crime rate is low.",
        "You do not need a visa.",
        "Bring your passport.",
    ],
)
def test_no_safety_or_entry_claim_passes(text: str) -> None:
    """Working: Layover never says a destination is safe, and gives no advice of the model's own
    on safety or entry.
    Source: decision 0011 rule 6 and design 6c.5."""
    assert not passes(text, CLIMATE)


def test_safety_advice_as_a_phrase_passes() -> None:
    """Working: "safety" names the FCDO's section and calls no place safe.
    Source: the brief's example and tools/check_copy.py."""
    assert passes("Read the official safety advice.", CLIMATE)
