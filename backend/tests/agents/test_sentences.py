"""Layover's own sentences for each fact card (register, 24 Dec 2026). No model writes them.

Each expected sentence is worked out by hand from the figures written in the test, with the card's
own display rules (frontend/src/components/widgets). The figures are made up for the test.

Expected failure before the code exists: there is no module `app.agents.sentences`.
"""

from datetime import date, time
from decimal import Decimal
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.agents.sentences import sentence
from app.contract.widgets import Widget

TODAY = date(2026, 12, 24)
LIVE = {"status": "live", "source": "A source", "captured_at": "2026-12-24T09:00:00Z"}
UNAVAILABLE = {"status": "unavailable", "source": "A source"}


def say(kind: str, state: str = "filled", at: str = "Lisbon", **fields: Any) -> str:
    label = LIVE if state in ("filled", "empty") else UNAVAILABLE
    card: Widget = TypeAdapter(Widget).validate_python(
        {"kind": kind, "state": state, "sources": [label], **fields}
    )
    return sentence(card, place=at, today=TODAY)


def month_of(month: int, **figures: Any) -> dict[str, Any]:
    return {
        "place": "Lisbon",
        "highlight_month": month,
        "averages_period": "1991-2020",
        "months": [{"month": month, **figures}],
    }


def test_weather_names_the_place_the_month_and_each_figure() -> None:
    """Working: May is month 5; 22.0 shows as 22 and 14.5 as 14.5, as the card does.
    Source: the figures written in this test.
    """
    assert say("climate_chart", **month_of(5, high_c=22.0, low_c=14.5, rainy_days=5)) == (
        "In May, Lisbon typically has highs of 22°C, lows of 14.5°C and 5 rainy days "
        "(averages for 1991 to 2020)."
    )


def test_weather_with_one_series_missing_says_so() -> None:
    """Working: one rainy day is singular; there is no low.
    Source: the figures written in this test.
    """
    assert say(
        "climate_chart", "not_known", missing="x", **month_of(5, high_c=22, rainy_days=1)
    ) == (
        "In May, Lisbon typically has highs of 22°C and 1 rainy day (averages for 1991 to 2020). "
        "Layover doesn't know the low temperature."
    )


def test_weather_for_an_island_names_the_town() -> None:
    """Working: the card's measured_at is Santa Cruz.
    Source: the figures written in this test.
    """
    assert say(
        "climate_chart",
        at="Tenerife",
        measured_at="Santa Cruz",
        **{**month_of(5, high_c=24, low_c=17, rainy_days=2), "place": "Tenerife"},
    ) == (
        "In May, Tenerife typically has highs of 24°C, lows of 17°C and 2 rainy days "
        "(measured at Santa Cruz; averages for 1991 to 2020)."
    )


def test_weather_with_no_month_is_not_known() -> None:
    """Working: no month is highlighted, so there is no month to take figures from and the
    sentence says the weather is not known.
    Source: the figures written in this test.
    """
    card: dict[str, Any] = {**month_of(5, high_c=22), "highlight_month": None}
    assert say("climate_chart", "not_known", missing="x", **card) == (
        "Layover doesn't know the typical weather for Lisbon."
    )


def test_weather_not_known() -> None:
    """Working: no month has a figure.
    Source: the figures written in this test.
    """
    assert say("climate_chart", "not_known", place="Lisbon", highlight_month=5, missing="x") == (
        "Layover doesn't know the typical weather for Lisbon in May."
    )


def test_weather_unavailable() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say("climate_chart", "error", place="Lisbon", highlight_month=5) == (
        "Layover couldn't get the typical weather for Lisbon in May."
    )


def test_sea_temperature() -> None:
    """Working: August is month 8.
    Source: the figures written in this test.
    """
    assert say(
        "sea_conditions",
        place="Lisbon",
        month=8,
        sea_temp_c=19.5,
        averages_period="December 2022 to October 2026",
    ) == (
        "The sea off Lisbon in August is typically 19.5°C "
        "(averages for December 2022 to October 2026)."
    )


def test_sea_off_an_islands_town() -> None:
    """Working: measured_at is Santa Cruz.
    Source: the figures written in this test.
    """
    assert say(
        "sea_conditions",
        at="Tenerife",
        measured_at="Santa Cruz",
        place="Tenerife",
        month=8,
        sea_temp_c=23,
        averages_period="a period",
    ) == (
        "For Tenerife, the sea off Santa Cruz in August is typically 23°C (averages for a period)."
    )


def test_sea_reading_far_away() -> None:
    """Working: distance_km is 24, over the 15 km the card names.
    Source: the figures written in this test.
    """
    assert say(
        "sea_conditions",
        distance_km=24,
        place="Lisbon",
        month=8,
        sea_temp_c=19.5,
        averages_period="December 2022 to October 2026",
    ) == (
        "The nearest sea to Lisbon is about 24 km away. In August it is typically 19.5°C "
        "(averages for December 2022 to October 2026)."
    )


def test_sea_not_known() -> None:
    """Working: the card has no temperature.
    Source: the figures written in this test.
    """
    assert say("sea_conditions", "not_known", place="Lisbon", month=8, missing="x") == (
        "Layover doesn't know the sea temperature for Lisbon in August."
    )


def test_sea_unavailable() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say("sea_conditions", "error", place="Lisbon", month=8) == (
        "Layover couldn't get the sea temperature for Lisbon in August."
    )


def test_daylight_in_the_middle_of_the_month() -> None:
    """Working: 860 minutes is 14 h 20 min.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        dates_set=False,
        place="Lisbon",
        day=date(2027, 5, 15),
        sunrise=time(6, 20),
        sunset=time(20, 40),
        day_length_minutes=860,
    ) == (
        "On 15 May, the middle of the month, the sun rises in Lisbon at 06:20 and sets at 20:40. "
        "That is 14 h 20 min of daylight."
    )


def test_daylight_on_a_set_date_at_an_islands_town() -> None:
    """Working: 860 minutes is 14 h 20 min.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        dates_set=True,
        measured_at="Santa Cruz",
        place="Lisbon",
        day=date(2027, 5, 15),
        sunrise=time(6, 20),
        sunset=time(20, 40),
        day_length_minutes=860,
    ) == (
        "On 15 May, the sun rises in Lisbon at 06:20 and sets at 20:40 (times for Santa Cruz). "
        "That is 14 h 20 min of daylight."
    )


def test_no_sunset() -> None:
    """Working: the sun stays up.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        at="Tromsø",
        place="Tromsø",
        day=date(2027, 6, 15),
        dates_set=False,
        sun="always_up",
    ) == ("On 15 June, the middle of the month, the sun does not set in Tromsø.")


def test_no_sunrise() -> None:
    """Working: the sun stays down.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        at="Tromsø",
        place="Tromsø",
        day=date(2027, 1, 3),
        dates_set=True,
        sun="always_down",
    ) == ("On 3 January, the sun does not rise in Tromsø.")


def test_daylight_with_a_time_missing() -> None:
    """Working: there is no sunset or day length.
    Source: the figures written in this test.
    """
    assert say(
        "daylight", place="Lisbon", day=date(2027, 5, 15), dates_set=True, sunrise=time(6, 20)
    ) == (
        "On 15 May, the sun rises in Lisbon at 06:20. "
        "Layover doesn't know the sunset time and the day length."
    )


def test_daylight_with_only_a_sunset() -> None:
    """Working: there is no sunrise or day length.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        dates_set=False,
        measured_at="Santa Cruz",
        place="Lisbon",
        day=date(2027, 5, 15),
        sunset=time(20, 40),
    ) == (
        "On 15 May, the middle of the month, the sun sets in Lisbon at 20:40 "
        "(times for Santa Cruz). Layover doesn't know the sunrise time and the day length."
    )


def test_daylight_with_only_the_length() -> None:
    """Working: 860 minutes is 14 h 20 min; there is no sunrise or sunset.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        dates_set=False,
        measured_at="Santa Cruz",
        place="Lisbon",
        day=date(2027, 5, 15),
        day_length_minutes=860,
    ) == (
        "On 15 May, the middle of the month, Lisbon has 14 h 20 min of daylight "
        "(times for Santa Cruz). Layover doesn't know the sunrise time and the sunset time."
    )


@pytest.mark.parametrize(
    ("fields", "said"),
    [
        (
            {"sunrise": time(1, 1), "only": "sunrise"},
            "On 18 May, the sun rises in Tromsø at 01:01 and does not set after that on this day. "
            "Layover doesn't know the day length.",
        ),
        (
            {"sunset": time(23, 31), "only": "sunset"},
            "On 18 May, the sun is already up in Tromsø at midnight and sets at 23:31. "
            "Layover doesn't know the day length.",
        ),
        (
            {"sunrise": time(1, 1), "only": "sunrise", "measured_at": "Santa Cruz"},
            "On 18 May, the sun rises in Tromsø at 01:01 (times for Santa Cruz) and does not set "
            "after that on this day. Layover doesn't know the day length.",
        ),
        (
            {"sunset": time(23, 31), "only": "sunset", "measured_at": "Santa Cruz"},
            "On 18 May, the sun is already up in Tromsø at midnight and sets at 23:31 "
            "(times for Santa Cruz). Layover doesn't know the day length.",
        ),
    ],
    ids=["only-a-sunrise", "only-a-sunset", "sunrise-at-another-point", "sunset-at-another-point"],
)
def test_a_day_with_only_one_of_the_two_says_so(fields: dict[str, Any], said: str) -> None:
    """Working: the other time is not unknown, so only the day length is.
    Source: the figures written in this test; the owner's wording, 24 Dec 2026 (the decisions
    register).
    """
    got = say(
        "daylight", at="Tromsø", place="Tromsø", day=date(2027, 5, 18), dates_set=True, **fields
    )

    assert got == said


def test_no_sunset_at_an_islands_town() -> None:
    """Working: the sun stays up, and the times are for another point.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        at="Tromsø",
        place="Tromsø",
        measured_at="Santa Cruz",
        day=date(2027, 6, 15),
        dates_set=True,
        sun="always_up",
    ) == ("On 15 June, the sun does not set in Tromsø (times for Santa Cruz).")


def test_daylight_unavailable() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say("daylight", "error", place="Lisbon", dates_set=False) == (
        "Layover couldn't get sunrise and sunset for Lisbon."
    )


def test_time_difference_today() -> None:
    """Working: the card's day is today, 24 December; 540 minutes is 9 hours.
    Source: the figures written in this test.
    """
    assert say(
        "time_difference",
        at="Tokyo",
        place="Tokyo",
        on_date=TODAY,
        dates_set=True,
        uk_offset_minutes=0,
        place_offset_minutes=540,
        difference_minutes=540,
    ) == ("Today, 24 December, Tokyo is 9 hours ahead of the UK.")


def test_time_difference_behind_in_the_middle_of_a_month() -> None:
    """Working: -210 minutes is 3 hours 30 minutes behind.
    Source: the figures written in this test.
    """
    assert say(
        "time_difference",
        at="St John's",
        place="St John's",
        on_date=date(2027, 5, 15),
        dates_set=False,
        uk_offset_minutes=60,
        place_offset_minutes=-150,
        difference_minutes=-210,
    ) == ("St John's is 3 hours 30 minutes behind the UK on 15 May, the middle of the month.")


def test_same_time_as_the_uk() -> None:
    """Working: the difference is 0; the zone is an island town's.
    Source: the figures written in this test.
    """
    assert say(
        "time_difference",
        place="Lisbon",
        on_date=date(2027, 5, 1),
        dates_set=True,
        difference_minutes=0,
        measured_at="Sintra",
    ) == ("Lisbon is on the same time as the UK on 1 May (the time zone of Sintra).")


def test_time_difference_not_known() -> None:
    """Working: the card has no difference.
    Source: the figures written in this test.
    """
    assert say("time_difference", "not_known", place="Lisbon", dates_set=False, missing="x") == (
        "Layover doesn't know the time difference for Lisbon."
    )


def test_time_difference_unavailable() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say("time_difference", "error", place="Lisbon", dates_set=False) == (
        "Layover couldn't get the time difference for Lisbon."
    )


def test_holidays_listed() -> None:
    """Working: 1 and 10 May as written; the list is national.
    Source: the figures written in this test.
    """
    assert say(
        "public_holidays",
        month=5,
        holidays=[
            {"day": date(2027, 5, 1), "name": "Labour Day"},
            {"day": date(2027, 5, 10), "name": "A day"},
        ],
        place="Lisbon",
        country="Portugal",
        year=2027,
    ) == (
        "For Lisbon, national public holidays in Portugal in May 2027: 1 May (Labour Day) and "
        "10 May (A day). Local holidays may be missing."
    )


def test_a_month_with_no_holiday_and_regions() -> None:
    """Working: an empty list for a country with regions.
    Source: the figures written in this test.
    """
    assert say(
        "public_holidays",
        "empty",
        at="Spain",
        place="Spain",
        country="Spain",
        year=2027,
        month=5,
        has_regions=True,
    ) == (
        "Layover found no national public holidays in Spain in May 2027. "
        "Regional holidays may still apply."
    )


def test_a_month_with_no_holiday() -> None:
    """Working: an empty list; May to June 2027 is both ends.
    Source: the figures written in this test.
    """
    assert say(
        "public_holidays",
        "empty",
        at="Malta",
        place="Malta",
        country="Malta",
        year=2027,
        month=5,
        end_year=2027,
        end_month=6,
    ) == (
        "Layover found no national public holidays in Malta in May to June 2027. "
        "Local holidays may be missing."
    )


def test_holidays_unavailable_never_read_as_none() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say(
        "public_holidays", "error", month=5, place="Lisbon", country="Portugal", year=2027
    ) == (
        "For Lisbon, Layover couldn't get the public holidays for Portugal in May 2027. "
        "That does not mean there are none."
    )


def test_holidays_not_known() -> None:
    """Working: the card is not known.
    Source: the figures written in this test.
    """
    assert say(
        "public_holidays",
        "not_known",
        month=5,
        missing="x",
        place="Lisbon",
        country="Portugal",
        year=2027,
    ) == ("For Lisbon, Layover doesn't know the public holidays for Portugal in May 2027.")


def test_an_official_rate_and_the_cards_own_conversion() -> None:
    """Working: 50000 pence is £500 and 57500 cents is €575;
    the card's short date for 18 September is 18 Sept.
    Source: the figures written in this test.
    """
    assert say(
        "money",
        rate_kind="official",
        rate_publisher="European Central Bank",
        conversion={
            "amount": {"amount_minor": 50000, "currency": "GBP"},
            "converted": {"amount_minor": 57500, "currency": "EUR"},
        },
        to_currency="EUR",
        country="Portugal",
        currency_name="euro",
        currency_source=LIVE,
        rate=Decimal("1.15"),
        rate_date=date(2026, 9, 18),
    ) == (
        "For Lisbon: Portugal uses the euro. £1 = €1.15, worked out from European Central Bank "
        "rates for 18 Sept 2026. £500 is about €575."
    )


def test_an_average_rate_says_it_is_not_official() -> None:
    """Working: the rate is the card's own text.
    Source: the figures written in this test.
    """
    assert say(
        "money",
        at="Portugal",
        rate_kind="average",
        to_currency="EUR",
        country="Portugal",
        currency_name="euro",
        currency_source=LIVE,
        rate=Decimal("1.15"),
        rate_date=date(2026, 9, 18),
    ) == (
        "Portugal uses the euro. £1 = €1.15, the rate for 18 Sept 2026. "
        "Worked out by Frankfurter, not an official rate."
    )


def test_a_currency_at_par() -> None:
    """Working: the rate is 1; the card shows GIP with no symbol,
    and 10000 minor units as GIP 100.
    Source: the figures written in this test.
    """
    assert say(
        "money",
        at="Gibraltar",
        to_currency="GIP",
        country="Gibraltar",
        currency_name="Gibraltar pound",
        currency_source=LIVE,
        rate=Decimal(1),
        rate_kind="official",
        conversion={
            "amount": {"amount_minor": 10000, "currency": "GBP"},
            "converted": {"amount_minor": 10000, "currency": "GIP"},
        },
    ) == ("Gibraltar uses the Gibraltar pound. £1 = GIP1. £100 is about GIP 100.")


def test_a_place_that_uses_pounds() -> None:
    """Working: the card says pounds, so no rate.
    Source: the figures written in this test.
    """
    assert say(
        "money",
        at="Jersey",
        to_currency="GBP",
        country="Jersey",
        currency_name="pound sterling",
        currency_source=LIVE,
    ) == ("Jersey uses pounds sterling, so there is no exchange rate to show.")


def test_a_rate_not_known() -> None:
    """Working: the card names the currency and no rate.
    Source: the figures written in this test.
    """
    assert say(
        "money",
        "not_known",
        at="Portugal",
        to_currency="EUR",
        country="Portugal",
        currency_name="euro",
        currency_source=LIVE,
        missing="x",
    ) == ("Portugal uses the euro. Layover doesn't know the exchange rate for Portugal.")


def test_a_rate_unavailable() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say("money", "error", country="Portugal") == (
        "Layover couldn't get the exchange rate for Portugal."
    )


def test_an_introduction_is_announced_not_retold() -> None:
    """Working: the text stays in the card.
    Source: the figures written in this test.
    """
    assert say(
        "place_intro",
        place="Lisbon",
        intro_source="wikivoyage",
        paragraphs=["A very safe place with 9 hills."],
    ) == ("Here is an introduction to Lisbon, quoted from Wikivoyage.")


def test_a_fallback_introduction_names_wikipedia() -> None:
    """Working: intro_source is wikipedia.
    Source: the figures written in this test.
    """
    assert say("place_intro", place="Lisbon", intro_source="wikipedia", paragraphs=["Text."]) == (
        "Here is an introduction to Lisbon, quoted from Wikipedia."
    )


def test_no_introduction() -> None:
    """Working: the card has no text.
    Source: the figures written in this test.
    """
    assert say("place_intro", "not_known", place="Lisbon", missing="x") == (
        "Layover doesn't know an introduction to Lisbon."
    )


def test_introduction_unavailable() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say("place_intro", "error", place="Lisbon") == (
        "Layover couldn't get an introduction to Lisbon."
    )


def test_a_map() -> None:
    """Working: the card has a centre.
    Source: the figures written in this test.
    """
    assert say("map", centre={"name": "Lisbon", "lat": 38.7, "lon": -9.1}) == (
        "The map shows where Lisbon is."
    )


def test_no_position_for_the_map() -> None:
    """Working: the card is not known.
    Source: the figures written in this test.
    """
    assert say("map", "not_known", missing="x") == (
        "Layover doesn't know where Lisbon is on the map."
    )


def test_a_map_unavailable() -> None:
    """Working: the card is in its error state.
    Source: the figures written in this test.
    """
    assert say("map", "error") == ("Layover couldn't get the map of Lisbon.")


@pytest.mark.parametrize(
    ("currency", "shown"),
    [
        ("BHD", "0.100"),
        ("JOD", "0.100"),
        ("KWD", "0.100"),
        ("LYD", "0.100"),
        ("OMR", "0.100"),
        ("TND", "0.100"),
        ("CLF", "0.0100"),
        ("UYW", "0.0100"),
    ],
)
def test_a_sum_has_its_currencys_own_decimal_places(currency: str, shown: str) -> None:
    """Working: 100 minor units is 0.100 with three decimal places (BHD, JOD, KWD, LYD, OMR,
    TND) and 0.0100 with four (CLF, UYW), as the card writes it: every place, never cut short.
    Source: data/currencies.json's minor units and the website's `formatMoney`.
    """
    said = say(
        "money",
        at="Kuwait",
        to_currency=currency,
        country="Kuwait",
        currency_name="money",
        currency_source=LIVE,
        rate=Decimal("0.001"),
        rate_kind="official",
        conversion={
            "amount": {"amount_minor": 10000, "currency": "GBP"},
            "converted": {"amount_minor": 100, "currency": currency},
        },
    )
    assert said.endswith(f"£100 is about {currency} {shown}.")


def test_a_sunset_after_midnight_says_the_next_day() -> None:
    """Working: rise 02:55; 21 h 9 min = 1269 minutes; 02:55 is minute 175, 175 + 1269 = 1444,
    and 1444 - 1440 = 4, so the sun sets at 00:04 on the following day.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        at="Reykjavík",
        place="Reykjavík",
        day=date(2027, 6, 21),
        dates_set=True,
        sunrise=time(2, 55),
        sunset=time(0, 4),
        day_length_minutes=1269,
    ) == (
        "On 21 June, the sun rises in Reykjavík at 02:55 and sets at 00:04 the next day. "
        "That is 21 h 9 min of daylight."
    )


def test_a_sunset_after_midnight_with_no_day_length() -> None:
    """Working: 00:04 is before 02:55 on the clock, so it is the following day.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        at="Reykjavík",
        place="Reykjavík",
        measured_at="Santa Cruz",
        day=date(2027, 6, 21),
        dates_set=True,
        sunrise=time(2, 55),
        sunset=time(0, 4),
    ) == (
        "On 21 June, the sun rises in Reykjavík at 02:55 and sets at 00:04 the next day "
        "(times for Santa Cruz). Layover doesn't know the day length."
    )


def test_a_lone_early_sunset_is_not_guessed_to_be_the_next_day() -> None:
    """Working: with no sunrise there is nothing to compare 00:04 with.
    Source: the figures written in this test.
    """
    said = say("daylight", place="Lisbon", day=date(2027, 6, 21), dates_set=True, sunset=time(0, 4))
    assert "next day" not in said


def test_a_day_of_under_a_minute_is_not_said_to_end_the_next_day() -> None:
    """Working: a rise at 11:57:40 and a set at 11:58:21 both show as 11:58, and 0 minutes lie
    between the two shown times, so the sunset is on the same day.
    Source: the figures written in this test.
    """
    assert say(
        "daylight",
        at="Tromsø",
        place="Tromsø",
        day=date(2027, 11, 26),
        dates_set=True,
        sunrise=time(11, 58),
        sunset=time(11, 58),
        day_length_minutes=0,
    ) == (
        "On 26 November, the sun rises in Tromsø at 11:58 and sets at 11:58. "
        "That is 0 h 0 min of daylight."
    )
