"""Tests for the 24 widget models."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from app.contract.widgets import (
    WIDGET_KINDS,
    WIDGET_STATES,
    AdviceCard,
    BookingApproval,
    BriefSummary,
    FareCard,
    Widget,
)
from app.contract.widgets.daylight import Daylight
from app.contract.widgets.web_results import WebResults, upgrade_stored_widget
from app.trips.stored_widgets import read_stored_widget

EXPECTED_KINDS = (
    "brief_summary",
    "comparison_table",
    "fare_card",
    "climate_chart",
    "sea_conditions",
    "daylight",
    "money",
    "advice_card",
    "place_intro",
    "map",
    "itinerary_day",
    "hotel_list",
    "cost_estimate",
    "booking_approval",
    "web_results",
    "not_known",
    "public_holidays",
    "time_difference",
    "fare_list",
    "transport_route",
    "choices",
    "place_offer",
    "passages",
    "unloadable",
)

SOURCE = {"status": "live", "source": "Open-Meteo"}
CAPTURED = datetime(2026, 11, 18, tzinfo=UTC)
CACHED = {"status": "cached", "source": "Travelpayouts", "captured_at": CAPTURED}
FARE = {
    "price": {"amount_minor": 9600, "currency": "GBP"},
    "captured_at": CAPTURED,
    "source": CACHED,
}

OPTION_A = {"label": "London Heathrow (LHR)", "value": "LHR"}
OPTION_B = {"label": "London Gatwick (LGW)", "value": "LGW"}

# The smallest valid payload per kind. Fields without a default are the required ones.
MINIMAL: dict[str, dict[str, Any]] = {
    "brief_summary": {},
    "comparison_table": {},
    "fare_card": {"origin": "MAN", "destination": "LIS", "month": "2027-05"},
    "climate_chart": {"place": "Lisbon"},
    "sea_conditions": {"place": "Lisbon"},
    "daylight": {"place": "Lisbon", "dates_set": True},
    "money": {},
    "advice_card": {
        "place": "Portugal",
        "fcdo_url": "https://www.gov.uk/foreign-travel-advice/portugal",
    },
    "place_intro": {"place": "Lisbon"},
    "map": {},
    "itinerary_day": {"day_number": 1},
    "hotel_list": {"place": "Lisbon"},
    "cost_estimate": {"place": "Lisbon"},
    "booking_approval": {"sandbox": True},
    "web_results": {},
    "not_known": {},
    "public_holidays": {"place": "Lisbon"},
    "time_difference": {"place": "Lisbon", "dates_set": True},
    "fare_list": {"origin": "BRS", "month": "2027-03"},
    "transport_route": {"origin": "Paddington", "destination": "Heathrow", "dates_set": True},
    "choices": {"question": "Which airport?", "options": [OPTION_A, OPTION_B]},
    "place_offer": {},
    "passages": {"place": "Lisbon"},
    "unloadable": {
        "original_kind": "daylight",
        "sources": [{"status": "unavailable", "source": "Layover"}],
    },
}


def _payload(kind: str) -> dict[str, Any]:
    state = {"not_known": "not_known", "unloadable": "error"}.get(kind, "loading")
    extra = {"missing": "no source has it"} if kind == "not_known" else {}
    return {"kind": kind, "state": state, "sources": [], **extra, **MINIMAL[kind]}


def test_twenty_four_kinds() -> None:
    assert len(WIDGET_KINDS) == 24
    assert WIDGET_KINDS == EXPECTED_KINDS


@pytest.mark.parametrize("kind", EXPECTED_KINDS)
def test_discriminator_routes_each_kind(kind: str) -> None:
    widget = TypeAdapter(Widget).validate_python(_payload(kind))
    assert widget.kind == kind
    assert type(widget).__name__ == "".join(p.capitalize() for p in kind.split("_"))


def test_advice_card_has_no_safety_field() -> None:
    assert not [name for name in AdviceCard.model_fields if "safe" in name.lower()]


def test_no_widget_field_names_safety() -> None:
    adapter = TypeAdapter(Widget)
    for kind in WIDGET_KINDS:
        cls = type(adapter.validate_python(_payload(kind)))
        assert not [n for n in cls.model_fields if "safe" in n.lower()], kind


def test_booking_approval_is_always_sandbox() -> None:
    with pytest.raises(ValidationError):
        BookingApproval(kind="booking_approval", state="loading", sources=[], sandbox=False)


def test_no_source_kinds() -> None:
    BriefSummary(kind="brief_summary", state="filled", sources=[], brief_state="waiting")
    with pytest.raises(ValidationError):
        FareCard(
            kind="fare_card",
            state="filled",
            sources=[],
            origin="MAN",
            destination="LIS",
            month="2027-05",
        )


def test_states_cover_brief() -> None:
    """Every kind has states; all but `not_known` and `unloadable` include `loading`.

    The brief's "Widget states" table says `not_known` has no Loading state (Layover writes it
    without an outside call), so it has no `loading`.
    Nor has `unloadable`, which only shows an error.
    """
    assert set(WIDGET_STATES) == set(WIDGET_KINDS)
    for kind, states in WIDGET_STATES.items():
        assert len(states) == len(set(states)), kind
        if kind in ("not_known", "unloadable"):
            assert "loading" not in states
        else:
            assert "loading" in states, kind
            assert "filled" in states, kind


def test_fare_has_capture_time() -> None:
    """A fare without `captured_at` fails on that field, not on some other rule."""
    no_time = {k: v for k, v in FARE.items() if k != "captured_at"}
    with pytest.raises(ValidationError) as exc:
        FareCard(
            kind="fare_card",
            state="filled",
            sources=[CACHED],
            origin="MAN",
            destination="LIS",
            month="2027-05",
            fare=no_time,
        )
    assert [e["loc"] for e in exc.value.errors()] == [("fare", "captured_at")]


def test_fare_time_matches_its_label() -> None:
    other = {**CACHED, "captured_at": datetime(2026, 11, 1, tzinfo=UTC)}
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            {
                **_payload("fare_card"),
                "state": "filled",
                "sources": [CACHED],
                "fare": {**FARE, "source": other},
            }
        )


def test_filled_fare_card_validates_with_a_source() -> None:
    card = FareCard.model_validate(
        {
            "kind": "fare_card",
            "state": "filled",
            "sources": [CACHED],
            "origin": "MAN",
            "destination": "LIS",
            "month": "2027-05",
            "fare": FARE,
        }
    )
    assert card.fare is not None
    assert card.fare.price.amount_minor == 9600


def test_fare_list_must_be_sorted_lowest_first() -> None:
    """Fares sort lowest first.

    Working: 5900 (Faro, 59 pounds) < 6400 (Valencia, 64 pounds), so [5900, 6400] is in order.
    Source: sample-data.md, "Widget gallery: proposed widgets", `fare_list` (made-up fares).
    """

    def row(dest: str, minor: int) -> dict[str, Any]:
        return {
            "destination": dest,
            "fare": {**FARE, "price": {"amount_minor": minor, "currency": "GBP"}},
        }

    base = {
        "kind": "fare_list",
        "state": "filled",
        "sources": [SOURCE],
        "origin": "BRS",
        "month": "2027-03",
    }
    TypeAdapter(Widget).validate_python({**base, "rows": [row("FAO", 5900), row("VLC", 6400)]})
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**base, "rows": [row("VLC", 6400), row("FAO", 5900)]})


def test_time_difference_works_out_by_hand() -> None:
    """The difference is the place offset minus the UK offset.

    Working: Valletta is CEST, UTC+2 = 120 minutes; the UK is BST, UTC+1 = 60 minutes;
    120 - 60 = 60 minutes ahead.
    Source: sample-data.md, "Widget gallery: proposed widgets", `time_difference`, Valletta.
    """
    base = {
        "kind": "time_difference",
        "state": "filled",
        "sources": [SOURCE],
        "place": "Valletta",
        "dates_set": False,
    }
    ok = {**base, "uk_offset_minutes": 60, "place_offset_minutes": 120, "difference_minutes": 60}
    TypeAdapter(Widget).validate_python(ok)
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**ok, "difference_minutes": 120})


def test_transport_total_is_sum_of_legs() -> None:
    """The total is the sum of the legs.

    Working: 5 + 32 + 6 = 43 minutes.
    Source: sample-data.md, "Widget gallery: proposed widgets", `transport_route` (made-up times).
    """
    legs = [
        {"mode": "walk", "minutes": 5},
        {"mode": "Elizabeth line", "minutes": 32},
        {"mode": "walk", "minutes": 6},
    ]
    base = {**_payload("transport_route"), "state": "filled", "sources": [SOURCE], "legs": legs}
    TypeAdapter(Widget).validate_python({**base, "total_minutes": 43})
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**base, "total_minutes": 44})


def test_cost_line_without_amount_needs_a_reason() -> None:
    base = {**_payload("cost_estimate"), "state": "filled", "sources": [SOURCE]}
    TypeAdapter(Widget).validate_python({**base, "stay": {"missing": "too few priced listings"}})
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**base, "stay": {}})


def test_not_known_kind_is_always_not_known() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            {"kind": "not_known", "state": "filled", "sources": [], "missing": "local bus fares"}
        )


def test_time_difference_accepts_a_place_behind_the_uk() -> None:
    """A place behind the UK has a negative difference.

    Working: constructed example, a zone at UTC-1 (-60 minutes) against BST UTC+1 (60):
    -60 - 60 = -120 minutes, two hours behind.
    Source: constructed example, not from sample-data.md.
    """
    widget = TypeAdapter(Widget).validate_python(
        {
            "kind": "time_difference",
            "state": "filled",
            "sources": [SOURCE],
            "place": "Sample place",
            "dates_set": True,
            "uk_offset_minutes": 60,
            "place_offset_minutes": -60,
            "difference_minutes": -120,
        }
    )
    assert widget.difference_minutes == -120  # type: ignore[union-attr]


@pytest.mark.parametrize("kind", ["daylight", "time_difference", "transport_route"])
def test_dates_set_is_required(kind: str) -> None:
    payload = {k: v for k, v in _payload(kind).items() if k != "dates_set"}
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(payload)


def _advice(**over: Any) -> dict[str, Any]:
    return {
        "kind": "advice_card",
        "state": "filled",
        "sources": [CACHED],
        "place": "Portugal",
        "fcdo_url": "https://www.gov.uk/foreign-travel-advice/portugal",
        "warnings": [],
        **over,
    }


def test_a_filled_advice_card_says_what_fcdo_advises_against() -> None:
    """An empty list is "nothing"; no list at all is a card that doesn't know, and is refused."""
    filled = _advice(updated_on="2026-12-18", sources=[CACHED])
    TypeAdapter(Widget).validate_python(filled)
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**filled, "warnings": None})


def test_filled_advice_card_needs_its_update_date() -> None:
    TypeAdapter(Widget).validate_python(_advice(updated_on="2026-11-12"))
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(_advice())
    # error and not_known states keep the link and need no date
    TypeAdapter(Widget).validate_python(_advice(state="error"))


def test_comparison_weather_has_its_own_label_and_period() -> None:
    """Each card's weather carries a source label and its averages period."""
    weather = {
        "high_c": 22.0,
        "low_c": 14.0,
        "rainy_days": 5,
        "averages_period": "1991-2020",
        "source": SOURCE,
    }
    card = {"place": "Lisbon", "card_state": "ready"}
    base = {**_payload("comparison_table"), "state": "filled", "sources": [SOURCE]}
    TypeAdapter(Widget).validate_python({**base, "cards": [{**card, "weather": weather}]})
    no_period = {k: v for k, v in weather.items() if k != "averages_period"}
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**base, "cards": [{**card, "weather": no_period}]})
    no_label = {k: v for k, v in weather.items() if k != "source"}
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**base, "cards": [{**card, "weather": no_label}]})


def test_fare_list_search_links() -> None:
    url = "https://www.aviasales.com/search"
    base = {
        "kind": "fare_list",
        "state": "empty",
        "sources": [],
        "origin": "BRS",
        "month": "2027-03",
    }
    widget = TypeAdapter(Widget).validate_python(
        {
            **base,
            "search_url": url,
            "rows": [{"destination": "NAP", "missing": "no cached fare", "search_url": url}],
        }
    )
    assert str(widget.search_url) == url  # type: ignore[union-attr]


def _money(minor: int) -> dict[str, Any]:
    return {"amount_minor": minor, "currency": "GBP"}


def _estimate(exact: int, shown: int) -> dict[str, Any]:
    return {"exact": _money(exact), "shown": _money(shown), "is_estimate": True}


def _line(**over: Any) -> dict[str, Any]:
    return {"amount": _estimate(19200, 19000), "source": CACHED, **over}


def _cost(**over: Any) -> dict[str, Any]:
    return {**_payload("cost_estimate"), "state": "filled", "sources": [SOURCE], **over}


def test_cost_estimate_with_a_missing_line_must_be_partial() -> None:
    missing = {"missing": "no source has local bus fares"}
    TypeAdapter(Widget).validate_python(_cost(local_transport=missing, is_partial=True))
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(_cost(local_transport=missing, is_partial=False))
    # An omitted line counts as missing, so a cost estimate with only flights is still partial.
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(_cost(flights=_line(), is_partial=False))


def test_comparison_card_with_a_missing_line_must_be_partial() -> None:
    base = {**_payload("comparison_table"), "state": "filled", "sources": [SOURCE]}
    card = {
        "place": "Valencia",
        "card_state": "ready",
        "stay": {"missing": "too few priced listings"},
    }
    TypeAdapter(Widget).validate_python({**base, "cards": [{**card, "is_partial": True}]})
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**base, "cards": [{**card, "is_partial": False}]})


BUDGET = _money(80000)


def _core(**over: Any) -> dict[str, Any]:
    return {"flights": _line(), "stay": _line(), "meals": _line(), "budget": BUDGET, **over}


def test_lisbon_is_under_budget_on_the_known_costs() -> None:
    """Lisbon: a partial total is still compared with the budget on the known costs.

    Working: 80000 - 78200 = 1800 pence under; nearest 10 pounds, half up: 1800 -> 2000.
    Source: sample-data.md line 36 (Lisbon, 800 - 782 = 18 under).
    """
    under = {
        "budget_gap": _estimate(1800, 2000),
        "budget_position": "under",
        "is_partial": True,
        "total": _total(78200),
    }
    TypeAdapter(Widget).validate_python(_cost(**_core(local_transport={"missing": "x"}), **under))
    with pytest.raises(ValidationError):  # negative gap
        TypeAdapter(Widget).validate_python(
            _cost(**_core(), **{**under, "budget_gap": _estimate(-1800, -2000)})
        )
    with pytest.raises(ValidationError):  # gap without position
        TypeAdapter(Widget).validate_python(_cost(**_core(), budget_gap=_estimate(1800, 2000)))
    with pytest.raises(ValidationError):  # position without gap
        TypeAdapter(Widget).validate_python(_cost(**_core(), budget_position="under"))
    with pytest.raises(ValidationError):  # "on" needs a gap of exactly zero
        TypeAdapter(Widget).validate_python(_cost(**_core(), **{**under, "budget_position": "on"}))
    TypeAdapter(Widget).validate_python(
        _cost(**_core(), total=_total(80000), budget_gap=_estimate(0, 0), budget_position="on")
    )
    with pytest.raises(ValidationError):  # a gap needs a budget
        TypeAdapter(Widget).validate_python(_cost(**{**_core(), "budget": None}, **under))


def test_valletta_is_over_budget_on_the_known_costs() -> None:
    """Valletta: over on the known costs alone.

    Working: 90200 - 80000 = 10200 pence over; nearest 10 pounds: 10200 -> 10000.
    Source: sample-data.md line 36 (Valletta, 902 - 800 = 102 over).
    """
    TypeAdapter(Widget).validate_python(
        _cost(
            **_core(),
            is_partial=True,
            total=_total(90200),
            budget_gap=_estimate(10200, 10000),
            budget_position="over",
        )
    )


def test_no_comparison_when_the_stay_is_missing() -> None:
    """Valencia: the stay is Not known, so there is no comparison (sample-data.md line 36)."""
    stay = {"missing": "too few priced listings"}
    base = _core(stay=stay, is_partial=True)
    TypeAdapter(Widget).validate_python(_cost(**base))
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            _cost(**base, budget_gap=_estimate(1800, 2000), budget_position="under")
        )


def test_no_comparison_when_the_flights_line_is_unavailable() -> None:
    """Fares source failed: the comparison is withheld (sample-data.md, widget gallery: place)."""
    flights = {
        "missing": "fares source unavailable",
        "source": {"status": "unavailable", "source": "Travelpayouts"},
    }
    base = _core(flights=flights, is_partial=True)
    TypeAdapter(Widget).validate_python(_cost(**base))
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            _cost(**base, budget_gap=_estimate(5900, 6000), budget_position="under")
        )


def test_comparison_card_budget_gap_rules() -> None:
    base = {**_payload("comparison_table"), "state": "filled", "sources": [SOURCE]}
    card = {
        "place": "Lisbon",
        "card_state": "ready",
        "is_partial": True,
        "flights": _line(),
        "stay": _line(),
        "meals": _line(),
    }
    TypeAdapter(Widget).validate_python(
        {
            **base,
            "cards": [{**card, "budget_gap": _estimate(1800, 2000), "budget_position": "under"}],
        }
    )
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            {**base, "cards": [{**card, "budget_gap": _estimate(1800, 2000)}]}
        )


def test_fare_list_has_a_slug_for_one_place_not_known() -> None:
    assert "one_place_not_known" in WIDGET_STATES["fare_list"]


def test_comparison_card_has_no_comparison_when_the_stay_is_missing() -> None:
    """Valencia's card: the stay is Not known, so no gap (sample-data.md line 36)."""
    base = {**_payload("comparison_table"), "state": "filled", "sources": [SOURCE]}
    card = {
        "place": "Valencia",
        "card_state": "ready",
        "is_partial": True,
        "flights": _line(),
        "stay": {"missing": "too few priced listings"},
        "meals": _line(),
    }
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            {
                **base,
                "cards": [
                    {**card, "budget_gap": _estimate(1800, 2000), "budget_position": "under"}
                ],
            }
        )


def _all_lines(**over: Any) -> dict[str, Any]:
    return {
        "flights": _line(),
        "stay": _line(),
        "meals": _line(),
        "local_transport": _line(),
        "activities": _line(),
        **over,
    }


def test_complete_cost_estimate_may_say_it_is_not_partial() -> None:
    TypeAdapter(Widget).validate_python(_cost(**_all_lines(), is_partial=False))
    with pytest.raises(ValidationError):  # one line omitted
        TypeAdapter(Widget).validate_python(
            _cost(**{**_all_lines(), "activities": None}, is_partial=False)
        )


def test_comparison_card_with_known_costs_is_always_partial() -> None:
    """A card has no local transport or activities lines, so its known costs are partial.

    Working: Lisbon known costs 78200 pence cover flights, stay and meals only.
    Source: sample-data.md line 36, "Known costs" (local transport and activities not known).
    """
    base = {**_payload("comparison_table"), "state": "filled", "sources": [SOURCE]}
    card = {
        "place": "Lisbon",
        "card_state": "ready",
        "flights": _line(),
        "stay": _line(),
        "meals": _line(),
        "known_costs": _line(),
    }
    TypeAdapter(Widget).validate_python({**base, "cards": [card]})  # defaults to partial
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**base, "cards": [{**card, "is_partial": False}]})


def _total(exact: int, *, estimate: bool = True) -> dict[str, Any]:
    amount = (
        _estimate(exact, exact) if estimate else {**_estimate(exact, exact), "is_estimate": False}
    )
    return {"amount": amount, "source": SOURCE}


def test_budget_gap_must_match_the_budget_and_total() -> None:
    """Lisbon: budget 80000, total 78200.

    Working: 80000 - 78200 = 1800 pence, under budget. A total of 90200 gives 10200 over.
    Source: sample-data.md line 36 (Lisbon 800 - 782 = 18 under; Valletta 902 - 800 = 102 over).
    """
    core = _core(local_transport={"missing": "x"})
    good = {"total": _total(78200), "budget_gap": _estimate(1800, 2000), "budget_position": "under"}
    TypeAdapter(Widget).validate_python(_cost(**core, **good))
    over = {
        "total": _total(90200),
        "budget_gap": _estimate(10200, 10000),
        "budget_position": "over",
    }
    TypeAdapter(Widget).validate_python(_cost(**core, **over))
    on = {"total": _total(80000), "budget_gap": _estimate(0, 0), "budget_position": "on"}
    TypeAdapter(Widget).validate_python(_cost(**core, **on))
    wrong_gap = {**good, "budget_gap": _estimate(50000, 50000), "budget_position": "over"}
    with pytest.raises(ValidationError):  # 50000 is not |80000 - 78200|
        TypeAdapter(Widget).validate_python(_cost(**core, **wrong_gap))
    with pytest.raises(ValidationError):  # right figure, wrong direction
        TypeAdapter(Widget).validate_python(_cost(**core, **{**good, "budget_position": "over"}))
    euro = {
        **good,
        "budget_gap": {
            **_estimate(1800, 2000),
            "exact": {"amount_minor": 1800, "currency": "EUR"},
            "shown": {"amount_minor": 2000, "currency": "EUR"},
        },
    }
    with pytest.raises(ValidationError):  # currency differs from the budget
        TypeAdapter(Widget).validate_python(_cost(**core, **euro))


def test_total_of_estimates_must_be_an_estimate() -> None:
    """Working: the stay line is an estimate, so a total that includes it is an estimate."""
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            _cost(flights=_line(), stay=_line(), total=_total(38400, estimate=False))
        )


def test_advice_card_links_only_to_the_fcdo_page() -> None:
    for url in (
        "https://example.com/foreign-travel-advice/portugal",
        "https://gov-uk.example.com/foreign-travel-advice/portugal",
        "https://www.gov.uk.example.com/foreign-travel-advice/portugal",
        "http://www.gov.uk/foreign-travel-advice/portugal",
        "https://www.gov.uk/other/portugal",
    ):
        with pytest.raises(ValidationError):
            TypeAdapter(Widget).validate_python(_advice(fcdo_url=url, updated_on="2026-11-20"))
    TypeAdapter(Widget).validate_python(_advice(updated_on="2026-11-20"))
    TypeAdapter(Widget).validate_python(
        _advice(fcdo_url="https://www.gov.uk/foreign-travel-advice", updated_on="2026-11-20")
    )


@pytest.mark.parametrize("kind", ["fare_card", "fare_list"])
def test_month_must_be_a_year_and_month(kind: str) -> None:
    for bad in ("May 2027", "2027-13", "2027-5"):
        with pytest.raises(ValidationError):
            TypeAdapter(Widget).validate_python({**_payload(kind), "month": bad})


def test_hotel_list_chosen_needs_a_hotel() -> None:
    base = {**_payload("hotel_list"), "state": "filled", "sources": [SOURCE]}
    for selection in ("chosen", "changed"):
        with pytest.raises(ValidationError):
            TypeAdapter(Widget).validate_python({**base, "selection": selection})
        TypeAdapter(Widget).validate_python(
            {**base, "selection": selection, "chosen_hotel": "Sample Hotel Alfama"}
        )
    TypeAdapter(Widget).validate_python({**base, "selection": "skipped"})


def test_itinerary_day_base_and_centre_must_agree() -> None:
    base = {**_payload("itinerary_day"), "state": "filled", "sources": [SOURCE]}
    TypeAdapter(Widget).validate_python({**base, "base": "Sample Hotel Alfama"})
    TypeAdapter(Widget).validate_python({**base, "starts_from_centre": True})
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            {**base, "base": "Sample Hotel Alfama", "starts_from_centre": True}
        )


def test_stop_hours_can_depend_on_the_day() -> None:
    """The board with no dates set: opening times depend on the day (sample-data.md line 252)."""
    base = {
        **_payload("itinerary_day"),
        "state": "filled",
        "sources": [SOURCE],
        "base": "Sample Hotel",
    }
    stop = {"name": "Castelo de São Jorge", "hours_status": "depends_on_day"}
    TypeAdapter(Widget).validate_python({**base, "stops": [stop]})
    with pytest.raises(ValidationError):  # no one set of hours when they depend on the day
        TypeAdapter(Widget).validate_python(
            {**base, "stops": [{**stop, "opens": "10:00:00", "closes": "18:00:00"}]}
        )


def test_filled_itinerary_day_needs_base_or_centre() -> None:
    """A day that is not loading says where it starts: a base hotel or the centre."""
    base = {**_payload("itinerary_day"), "state": "filled", "sources": [SOURCE]}
    with pytest.raises(ValidationError):  # no base and not from the centre
        TypeAdapter(Widget).validate_python({**base, "starts_from_centre": False})
    TypeAdapter(Widget).validate_python({**base, "starts_from_centre": True})
    TypeAdapter(Widget).validate_python({**base, "base": "Sample Hotel Alfama"})
    loading = {**base, "state": "loading", "sources": []}
    TypeAdapter(Widget).validate_python(loading)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.gov.uk:8443/foreign-travel-advice/portugal",
        "https://www.gov.uk/foreign-travel-advicex",
    ],
)
def test_advice_card_rejects_other_ports_and_path_lookalikes(url: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(_advice(fcdo_url=url, updated_on="2026-11-20"))
    TypeAdapter(Widget).validate_python(
        _advice(
            fcdo_url="https://www.gov.uk:443/foreign-travel-advice/portugal",
            updated_on="2026-11-20",
        )
    )


def test_budget_gap_needs_a_total() -> None:
    """Working: Lisbon 80000 - 78200 = 1800 under (sample-data.md line 36); with no total the
    gap cannot be checked against its figures, so it is refused."""
    core = _core(local_transport={"missing": "x"})
    gap = {"budget_gap": _estimate(1800, 2000), "budget_position": "under"}
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(_cost(**core, **gap))
    TypeAdapter(Widget).validate_python(_cost(**core, **gap, total=_total(78200)))


def test_filled_brief_needs_a_state() -> None:
    """#79: a filled brief says whether it waits, is being edited or is confirmed."""
    base = {"kind": "brief_summary", "state": "filled", "sources": []}
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(base)
    TypeAdapter(Widget).validate_python({**base, "brief_state": "waiting"})
    # A loading brief has no state yet.
    TypeAdapter(Widget).validate_python({**base, "state": "loading"})


def test_children_not_negative() -> None:
    base = {"kind": "brief_summary", "state": "loading", "sources": []}
    assert BriefSummary.model_validate({**base, "children": 0}).children == 0
    assert BriefSummary.model_validate({**base, "children": 2}).children == 2
    with pytest.raises(ValidationError):
        BriefSummary.model_validate({**base, "children": -1})


def _choices(**over: Any) -> dict[str, Any]:
    return {**_payload("choices"), **over}


def test_choices_needs_two_options() -> None:
    adapter = TypeAdapter(Widget)
    adapter.validate_python(_choices())
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(options=[OPTION_A]))
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(options=[]))
    many = [{"label": f"Airport {n}", "value": f"A{n:02d}"} for n in range(9)]
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(options=many))
    adapter.validate_python(_choices(options=many[:8]))


def test_choices_chosen_is_one_of_the_options() -> None:
    adapter = TypeAdapter(Widget)
    adapter.validate_python(_choices(chosen="LHR"))
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(chosen="STN"))
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(options=[OPTION_A, {"label": "Another", "value": "LHR"}]))


def test_filled_choices_needs_a_source() -> None:
    """The options come from a dataset, so a filled `choices` carries a label (rule 2)."""
    adapter = TypeAdapter(Widget)
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(state="filled"))
    adapter.validate_python(
        _choices(
            state="filled",
            sources=[{"status": "cached", "source": "OurAirports", "data_date": "2026-11-18"}],
        )
    )


def test_choices_options_all_carry_a_departure_or_none_do() -> None:
    """Owner, 29 Nov 2026: a departure question's options each carry their own departure."""
    adapter = TypeAdapter(Widget)
    heathrow = {"kind": "airport", "codes": ["LHR"], "label": "London Heathrow (LHR)"}
    group = {
        "kind": "city_group",
        "codes": ["LHR", "LGW"],
        "label": "Any London airport",
    }
    with_group = [
        {"label": "Any London airport", "value": "any-london", "departure": group},
        {**OPTION_A, "departure": heathrow},
    ]
    widget = adapter.validate_python(_choices(options=with_group))
    assert widget.options[0].departure.kind == "city_group"  # type: ignore[union-attr,index]
    # Some with a departure and some without is a half-finished departure question.
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(options=[with_group[0], OPTION_B]))


def _departure_option(value: str, kind: str, codes: list[str]) -> dict[str, Any]:
    label = "Any London airport" if kind == "city_group" else f"Airport {codes[0]}"
    return {
        "label": label,
        "value": value,
        "departure": {"kind": kind, "codes": codes, "label": label},
    }


def test_airport_option_value_is_its_code() -> None:
    """An airport option's value is the code of the departure it carries."""
    adapter = TypeAdapter(Widget)
    ok = [
        _departure_option("LHR", "airport", ["LHR"]),
        _departure_option("LGW", "airport", ["LGW"]),
    ]
    adapter.validate_python(_choices(options=ok))
    bad = [_departure_option("LHR", "airport", ["LGW"]), ok[1]]
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(options=bad))


def test_group_option_value_is_a_key_not_an_iata_code() -> None:
    """A group's value is a key such as "any-london"; three capitals read as an airport."""
    adapter = TypeAdapter(Widget)
    airport = _departure_option("LHR", "airport", ["LHR"])
    group = _departure_option("any-london", "city_group", ["LHR", "LGW"])
    adapter.validate_python(_choices(options=[group, airport]))
    clash = _departure_option("LON", "city_group", ["LHR", "LGW"])
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(options=[clash, airport]))


@pytest.mark.parametrize("state", ["empty", "error", "not_known", "partial", "chosen"])
def test_choices_allows_only_filled_and_loading(state: str) -> None:
    """docs/design/brief.md (the `choices` row of the state table): the other states are "Not
    applicable". A pick is `chosen` on a filled widget, not a state of its own."""
    adapter = TypeAdapter(Widget)
    over: dict[str, Any] = {"state": state}
    if state == "not_known":
        over["missing"] = "Nothing found."
    with pytest.raises(ValidationError):
        adapter.validate_python(_choices(**over))
    adapter.validate_python(_choices(state="loading"))


# WIDGET-15 and decision 0017: web results are labelled Web search, never Live or Cached.
_WEB = {
    "kind": "web_results",
    "state": "filled",
    "question": "Can I take a pushchair on Lisbon trams?",
    "retrieved_at": "2026-11-18T09:00:00Z",
    "results": [{"title": "T", "url": "https://example.org/a", "quote": "Q"}],
}


@pytest.mark.parametrize(
    "label",
    [
        {"status": "live", "source": "Tavily web search"},
        {"status": "cached", "source": "Tavily web search", "captured_at": "2026-11-18T09:00:00Z"},
        {"status": "fallback", "source": "Tavily web search"},
    ],
)
def test_web_results_are_never_live_cached_or_fallback(label: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match="Web search"):
        WebResults.model_validate({**_WEB, "sources": [label]})


def test_web_results_take_the_web_search_label() -> None:
    label = {
        "status": "web_search",
        "source": "Tavily web search",
        "captured_at": "2026-11-18T09:00:00Z",
    }
    assert WebResults.model_validate({**_WEB, "sources": [label]}).sources[0].status == "web_search"


def test_web_results_error_names_its_source() -> None:
    """A failed search has no results, so it is labelled Unavailable with the search's own source
    name (decision 0017), the one the adapter uses. A stored error saved without a label still
    loads (the website then says the source is not known)."""
    from app.tools.web_search import SOURCE

    samples = Path(__file__).resolve().parents[3] / "schemas/samples/widgets"
    sample = json.loads((samples / "web_results" / "error.json").read_text(encoding="utf-8"))
    label = WebResults.model_validate(sample).sources[0]
    assert (label.status, label.source) == ("unavailable", SOURCE)
    unlabelled = {**sample, "sources": []}
    assert WebResults.model_validate(unlabelled).sources == []


def test_a_failed_search_never_takes_the_web_search_label() -> None:
    """Decision 0017: a failed search is labelled Unavailable; the Web search label is for results
    (and an empty search, which did run). So an error with it is refused."""
    web_search = {
        "status": "web_search",
        "source": "Tavily web search",
        "captured_at": "2026-11-18T09:00:00Z",
    }
    unavailable = {"status": "unavailable", "source": "Tavily web search"}
    error = {"kind": "web_results", "state": "error", "question": "Q"}
    with pytest.raises(ValidationError, match="Unavailable"):
        WebResults.model_validate({**error, "sources": [web_search]})
    assert WebResults.model_validate({**error, "sources": [unavailable]}).state == "error"
    empty = {"kind": "web_results", "state": "empty", "question": "Q"}
    assert WebResults.model_validate({**empty, "sources": [web_search]}).state == "empty"


def test_an_old_web_results_label_is_read_as_web_search() -> None:
    """Trips saved before decision 0017 hold `live` on their web results (the sample runs saved
    them); they are read as Web search, so they still load."""
    source = {
        "status": "live",
        "source": "Tavily web search",
        "captured_at": "2026-11-18T09:00:00Z",
    }
    old: dict[str, Any] = {**_WEB, "sources": [source]}
    upgraded = upgrade_stored_widget(old)
    assert WebResults.model_validate(upgraded).sources[0].status == "web_search"
    assert source["status"] == "live"  # the stored value is not changed in place
    other = {"kind": "fare_card", "sources": [{"status": "live", "source": "X"}]}
    assert upgrade_stored_widget(other) is other


# --- Map fields (#239): routes and positions, null when unknown ---------------------------------

LIS_POINT = {"lat": 38.7813, "lon": -9.1359}  # OurAirports, LIS, rounded to 4 places
MAN_POINT = {"lat": 53.3494, "lon": -2.2795}
LIS = {"iata": "LIS", "name": "Lisbon Humberto Delgado Airport", "position": LIS_POINT}
MAN = {"iata": "MAN", "name": "Manchester Airport", "position": MAN_POINT}
ROUTE = {"origin": MAN, "destination": LIS}


OSM = {"status": "live", "source": "OpenStreetMap, through Overpass"}
OURAIRPORTS = {"status": "cached", "source": "OurAirports", "data_date": "2026-12-11"}


def _hotels(*hotels: dict[str, Any]) -> dict[str, Any]:
    return {**_payload("hotel_list"), "sources": [OSM], "hotels": list(hotels)}


def _fare_with(**extra: Any) -> dict[str, Any]:
    return {**_payload("fare_card"), "sources": [OURAIRPORTS], **extra}


def _card(**extra: Any) -> dict[str, Any]:
    return {"place": "Lisbon", "card_state": "ready", **extra}


def test_map_fields_default_to_null() -> None:
    """Each of the five map fields is optional and null when it is not sent."""
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    fare = adapter.validate_python(_payload("fare_card"))
    assert fare.route is None  # type: ignore[union-attr]
    table = adapter.validate_python({**_payload("comparison_table"), "cards": [_card()]})
    assert table.cards[0].route is None  # type: ignore[union-attr]
    assert table.cards[0].position is None  # type: ignore[union-attr]
    day = adapter.validate_python(
        {**_payload("itinerary_day"), "stops": [{"name": "Castelo de São Jorge"}]}
    )
    assert day.stops[0].position is None  # type: ignore[union-attr]
    hotels = adapter.validate_python({**_payload("hotel_list"), "hotels": [{"name": "Sample"}]})
    assert hotels.hotels[0].position is None  # type: ignore[union-attr]
    # An explicit null is the same thing.
    adapter.validate_python({**_payload("fare_card"), "route": None})
    adapter.validate_python({**_payload("hotel_list"), "hotels": [{"name": "S", "position": None}]})


@pytest.mark.parametrize(
    ("lat", "lon", "ok"),
    [
        (90, 180, True),  # the edges are allowed
        (-90, -180, True),
        (90.0001, 0.5, False),
        (-90.0001, 0.5, False),
        (10, 180.0001, False),
        (10, -180.0001, False),
    ],
)
def test_geo_point_ranges(lat: float, lon: float, ok: bool) -> None:
    """Working: latitude runs -90 (south pole) to 90 (north pole); longitude -180 to 180."""
    payload = _hotels({"name": "S", "position": {"lat": lat, "lon": lon}})
    if ok:
        TypeAdapter(Widget).validate_python(payload)
    else:
        with pytest.raises(ValidationError):
            TypeAdapter(Widget).validate_python(payload)


def test_geo_point_refuses_zero_zero() -> None:
    """Working: 0, 0 lies in the sea off West Africa, so no airport or place has it. It would be
    a missing value shown as a place (decision 0011, rule 4); the way to say "unknown" is null."""
    payload = _hotels({"name": "S", "position": {"lat": 0, "lon": 0}})
    with pytest.raises(ValidationError, match="0, 0"):
        TypeAdapter(Widget).validate_python(payload)
    # A real place on the equator or the Greenwich meridian is fine: only both zero is refused.
    for point in ({"lat": 0, "lon": 32.5}, {"lat": 51.4769, "lon": 0}):
        TypeAdapter(Widget).validate_python(_hotels({"name": "S", "position": point}))


def test_geo_point_needs_both_numbers() -> None:
    for point in ({"lat": 38.7}, {"lon": -9.1}, {}):
        with pytest.raises(ValidationError):
            TypeAdapter(Widget).validate_python(_hotels({"name": "S", "position": point}))


def test_airport_needs_iata_name_and_position() -> None:
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    ok = _fare_with(route=ROUTE)
    adapter.validate_python(ok)
    for bad_iata in ("lis", "LISB", "LI", "L1S", ""):
        with pytest.raises(ValidationError):
            adapter.validate_python(
                {**ok, "route": {"origin": MAN, "destination": {**LIS, "iata": bad_iata}}}
            )
    for missing in ("iata", "name", "position"):
        airport = {k: v for k, v in LIS.items() if k != missing}
        with pytest.raises(ValidationError):
            adapter.validate_python({**ok, "route": {"origin": MAN, "destination": airport}})
    # An airport with a null position is not an airport we can place: not sent at all.
    with pytest.raises(ValidationError):
        adapter.validate_python(
            {**ok, "route": {"origin": MAN, "destination": {**LIS, "position": None}}}
        )


def test_route_needs_both_ends() -> None:
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base = _fare_with()
    for route in ({"origin": MAN}, {"destination": LIS}, {"origin": MAN, "destination": None}):
        with pytest.raises(ValidationError):
            adapter.validate_python({**base, "route": route})
    with pytest.raises(ValidationError):  # the two ends differ
        adapter.validate_python({**base, "route": {"origin": MAN, "destination": MAN}})


def test_walk_stops_have_no_position() -> None:
    """A walk has no single position, so a position on a walk stop is refused."""
    base = {**_payload("itinerary_day"), "starts_from_centre": True, "sources": [OSM]}
    walk = {"name": "A walk through Alfama", "kind": "walk"}
    TypeAdapter(Widget).validate_python({**base, "stops": [walk]})
    with pytest.raises(ValidationError, match="walk"):
        TypeAdapter(Widget).validate_python({**base, "stops": [{**walk, "position": LIS_POINT}]})
    TypeAdapter(Widget).validate_python(
        {**base, "stops": [{"name": "Castelo", "kind": "place", "position": LIS_POINT}]}
    )


WIKIDATA_CACHED = {
    "status": "cached",
    "source": "Wikidata",
    "source_url": "https://www.wikidata.org/wiki/Property:P38",
    "data_date": "2026-12-09",
}


def test_money_currency_needs_its_source() -> None:
    """A currency name with no label is an unsourced fact (decision 0011 rules 1 and 2)."""
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base: dict[str, Any] = {
        "kind": "money",
        "state": "filled",
        "country": "Portugal",
        "currency_name": "euro",
        "sources": [{"status": "live", "source": "Frankfurter"}],
    }
    with pytest.raises(ValidationError, match="currency_source"):
        adapter.validate_python(base)
    ok = adapter.validate_python({**base, "currency_source": WIKIDATA_CACHED})
    assert ok.currency_name == "euro"  # type: ignore[union-attr]
    # A source with no currency name says nothing, and is rejected.
    with pytest.raises(ValidationError, match="currency_name"):
        adapter.validate_python({**base, "currency_name": None, "currency_source": WIKIDATA_CACHED})


def test_money_currency_source_is_live_or_cached() -> None:
    """Only a Live or Cached label can stand behind the currency line (decision 0011 rule 2): a web
    search label belongs to `web_results` only (0017), and an Unavailable or Fallback label vouches
    for nothing, so a stated fact with one is refused. Codex on #268."""
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base: dict[str, Any] = {
        "kind": "money",
        "state": "filled",
        "country": "Portugal",
        "currency_name": "euro",
        "sources": [{"status": "live", "source": "Frankfurter"}],
    }
    refused = [
        {
            "status": "web_search",
            "source": "Tavily web search",
            "captured_at": "2026-11-18T09:00:00Z",
        },
        {"status": "unavailable", "source": "Wikidata"},
        {"status": "fallback", "source": "Wikidata"},
    ]
    for label in refused:
        with pytest.raises(ValidationError, match="currency_source"):
            adapter.validate_python({**base, "currency_source": label})
    assert adapter.validate_python({**base, "currency_source": WIKIDATA_CACHED})


def test_money_currency_line_needs_its_country() -> None:
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    with pytest.raises(ValidationError, match="country"):
        adapter.validate_python(
            {
                "kind": "money",
                "state": "filled",
                "currency_name": "euro",
                "currency_source": WIKIDATA_CACHED,
                "sources": [{"status": "live", "source": "Frankfurter"}],
            }
        )


def test_money_new_fields_default_to_null() -> None:
    money = TypeAdapter(Widget).validate_python(
        {"kind": "money", "state": "loading", "sources": []}
    )
    assert money.country is None  # type: ignore[union-attr]
    assert money.currency_name is None  # type: ignore[union-attr]
    assert money.currency_source is None  # type: ignore[union-attr]
    assert money.rate_publisher is None  # type: ignore[union-attr]


def test_money_rate_publisher_is_not_blank() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(
            {"kind": "money", "state": "loading", "sources": [], "rate_publisher": " "}
        )


@pytest.mark.parametrize("field", ["country", "currency_name"])
def test_money_currency_text_is_not_blank(field: str) -> None:
    payload: dict[str, Any] = {
        "kind": "money",
        "state": "filled",
        "country": "Portugal",
        "currency_name": "euro",
        "currency_source": WIKIDATA_CACHED,
        "sources": [{"status": "live", "source": "Frankfurter"}],
        field: "  ",
    }
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(payload)


def test_money_pounds_has_no_rate() -> None:
    """A place that uses pounds has no exchange rate: a rate, its date or a conversion with GBP as
    the place's currency is refused, so the card can never say "£1 = £1" (rule 4, #64).

    Source: backend/src/app/data/country_currencies.json (Wikidata, CC0): entry Q145.
    """
    data_file = Path(__file__).resolve().parents[2] / "src/app/data/country_currencies.json"
    entry = next(
        c for c in json.loads(data_file.read_text("utf-8"))["countries"] if c["wikidata"] == "Q145"
    )
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base: dict[str, Any] = {
        "kind": "money",
        "state": "filled",
        "from_currency": "GBP",
        "to_currency": entry["currencies"][0]["code"],
        "country": entry["name"],
        "currency_name": entry["currencies"][0]["name"],
        "currency_source": WIKIDATA_CACHED,
        "sources": [WIKIDATA_CACHED],
    }
    ok = adapter.validate_python(base)
    assert ok.rate is None  # type: ignore[union-attr]
    for extra in (
        {"rate": "1"},
        {"rate": "1.15"},
        {"rate_date": "2026-11-18"},
        {
            "conversion": {
                "amount": _money_value(50000, "GBP"),
                "converted": _money_value(50000, "GBP"),
            }
        },
    ):
        with pytest.raises(ValidationError, match="pounds"):
            adapter.validate_python({**base, **extra})
    # Another currency keeps its rate.
    other = {**base, "to_currency": "EUR", "rate": "1.15", "rate_date": "2026-11-18"}
    other["rate_kind"] = "official"
    assert adapter.validate_python(other)


def _pounds_base() -> dict[str, Any]:
    """A pounds card built from the recorded Q145 entry (United Kingdom, GBP)."""
    data_file = Path(__file__).resolve().parents[2] / "src/app/data/country_currencies.json"
    entry = next(
        c for c in json.loads(data_file.read_text("utf-8"))["countries"] if c["wikidata"] == "Q145"
    )
    return {
        "kind": "money",
        "state": "filled",
        "to_currency": entry["currencies"][0]["code"],
        "country": entry["name"],
        "currency_name": entry["currencies"][0]["name"],
        "currency_source": WIKIDATA_CACHED,
        "sources": [WIKIDATA_CACHED],
    }


def test_money_pounds_filled_carries_its_sourced_currency_line() -> None:
    """A filled pounds card states a fact (the place uses pounds), so it needs the country, the
    name and a currency source that is one of its own source labels (P2-1, P2-2 of #64)."""
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base = _pounds_base()
    assert adapter.validate_python(base)
    for field in ("currency_source", "country", "currency_name"):
        with pytest.raises(ValidationError, match="pounds"):
            adapter.validate_python({**base, field: None})
    other = {"status": "live", "source": "Frankfurter"}
    with pytest.raises(ValidationError, match="pounds"):
        adapter.validate_python({**base, "sources": [other]})


def test_money_pounds_is_never_not_known() -> None:
    """There is no rate to be unknown for a pounds place; loading and error stay allowed."""
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base = _pounds_base()
    with pytest.raises(ValidationError, match="pounds"):
        adapter.validate_python({**base, "state": "not_known", "missing": "the exchange rate"})
    assert adapter.validate_python(
        {"kind": "money", "state": "loading", "to_currency": "GBP", "sources": []}
    )
    assert adapter.validate_python(
        {
            "kind": "money",
            "state": "error",
            "to_currency": "GBP",
            "sources": [{"status": "unavailable", "source": "Frankfurter"}],
        }
    )


def test_money_same_currency_has_no_rate() -> None:
    """A rate or conversion from a currency to itself says nothing (EUR to EUR)."""
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base: dict[str, Any] = {
        "kind": "money",
        "state": "filled",
        "from_currency": "EUR",
        "to_currency": "EUR",
        "sources": [{"status": "live", "source": "Frankfurter"}],
    }
    assert adapter.validate_python(base)
    with pytest.raises(ValidationError, match="same currency"):
        adapter.validate_python({**base, "rate": "1"})
    with pytest.raises(ValidationError, match="same currency"):
        adapter.validate_python(
            {
                **base,
                "conversion": {
                    "amount": _money_value(100, "EUR"),
                    "converted": _money_value(100, "EUR"),
                },
            }
        )


def _money_value(minor: int, currency: str) -> dict[str, Any]:
    return {"amount_minor": minor, "currency": currency}


def test_daylight_without_dates_uses_the_middle_of_the_month() -> None:
    """The card says "the middle of the month" as fact, so the day must be the 15th.

    Source: docs/design/boards/sample-data.md (dates rule, register 20 Nov 2026): 15 May 2027.
    """
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base: dict[str, Any] = {
        "kind": "daylight",
        "state": "filled",
        "place": "Lisbon",
        "dates_set": False,
        "sources": [{"status": "live", "source": "sunrise-sunset.org"}],
    }
    adapter.validate_python({**base, "day": "2027-05-15"})
    with pytest.raises(ValidationError, match="15"):
        adapter.validate_python({**base, "day": "2027-05-20"})
    # With dates set, any day is allowed; with no day, nothing is claimed.
    adapter.validate_python({**base, "dates_set": True, "day": "2027-05-20"})
    adapter.validate_python({**base, "day": None})


def test_time_difference_without_dates_uses_the_middle_of_the_month() -> None:
    """Like `daylight`: the card says "the middle of the month" as fact, so the day is the 15th.

    Working: dates_set false means no dates were given, so the card shows the 15th (15 May 2027).
    Source: docs/design/boards/sample-data.md (dates rule, register 20 Nov 2026).
    """
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    base: dict[str, Any] = {
        "kind": "time_difference",
        "state": "filled",
        "place": "Lisbon",
        "dates_set": False,
        "sources": [{"status": "live", "source": "IANA tz database"}],
    }
    adapter.validate_python({**base, "on_date": "2027-05-15"})
    with pytest.raises(ValidationError, match="15"):
        adapter.validate_python({**base, "on_date": "2027-05-20"})
    adapter.validate_python({**base, "dates_set": True, "on_date": "2027-05-20"})
    adapter.validate_python({**base, "on_date": None})


def test_unloadable_has_only_an_error_state() -> None:
    """`unloadable` is Layover's own failure to show a stored card: only `error`, one Layover
    Unavailable label, and the stored kind as text (it may be a kind that no longer exists)."""
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    good: dict[str, Any] = {
        "kind": "unloadable",
        "state": "error",
        "original_kind": "daylight",
        "sources": [{"status": "unavailable", "source": "Layover"}],
    }
    adapter.validate_python(good)
    adapter.validate_python({**good, "original_kind": "a_kind_that_no_longer_exists"})
    for state in ("filled", "loading", "empty", "not_known"):
        with pytest.raises(ValidationError):
            adapter.validate_python({**good, "state": state, "missing": "x"})
    with pytest.raises(ValidationError):
        adapter.validate_python({**good, "sources": []})
    with pytest.raises(ValidationError):
        adapter.validate_python({**good, "sources": [{"status": "live", "source": "Layover"}]})
    with pytest.raises(ValidationError):
        adapter.validate_python({k: v for k, v in good.items() if k != "original_kind"})


PHOTO = {
    "url": "/samples/lisbon.jpg",
    "alt": "Red roofs of Alfama and the river Tagus",
    "credit": "João Reguengos",
    "credit_url": "https://unsplash.com/@yey_eye",
    "licence": "Unsplash Licence",
    "licence_url": "https://unsplash.com/license",
}


def _intro(photo: object) -> dict[str, Any]:
    return {**_payload("place_intro"), "photo": photo}


def test_place_intro_photo_is_null_or_complete() -> None:
    """A photo is either absent (null) or has every field: no photo without its credit and licence.

    Expected failure before the change: `photo` is an extra field, so every case below is rejected.
    """
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    assert adapter.validate_python(_intro(None)).photo is None  # type: ignore[union-attr]
    assert adapter.validate_python(_intro(PHOTO)).photo.credit == "João Reguengos"  # type: ignore[union-attr]
    assert adapter.validate_python(_payload("place_intro")).photo is None  # type: ignore[union-attr]
    for field in PHOTO:
        partial = {k: v for k, v in PHOTO.items() if k != field}
        with pytest.raises(ValidationError):
            adapter.validate_python(_intro(partial))
    with pytest.raises(ValidationError):
        adapter.validate_python(_intro({**PHOTO, "alt": ""}))
    with pytest.raises(ValidationError):
        adapter.validate_python(_intro({**PHOTO, "licence_url": "javascript:alert(1)"}))


def test_only_the_sample_trip_fills_photo() -> None:
    """Only the filled intro, the sample trip's own, carries a photo (N1, 14 Dec 2026)."""
    root = Path(__file__).resolve().parents[3] / "schemas" / "samples"
    for path in sorted((root / "widgets" / "place_intro").glob("*.json")):
        photo = json.loads(path.read_text("utf-8")).get("photo")
        assert (photo is not None) == (path.stem == "filled"), path.name
    trip = json.loads((root / "trip" / "sample-lisbon.json").read_text("utf-8"))
    intros = [w for w in trip["place_widgets"] if w["kind"] == "place_intro"]
    assert len(intros) == 1
    assert intros[0]["photo"]["url"] == "/samples/lisbon.jpg"
    assert intros[0]["photo"]["credit"] == "João Reguengos"


def _rejected(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python(payload)


def _accepted(payload: dict[str, Any]) -> None:
    TypeAdapter(Widget).validate_python(payload)


def test_a_sea_temperature_needs_its_period() -> None:
    sea = {**_payload("sea_conditions"), "sea_temp_c": 17.0}
    _rejected(sea)
    _accepted({**sea, "averages_period": "December 2022 to October 2026"})
    _accepted(_payload("sea_conditions"))


def test_a_rate_needs_its_kind() -> None:
    money = {**_payload("money"), "to_currency": "EUR", "rate": "1.15"}
    _rejected(money)
    _rejected({**money, "rate_kind": "guess"})
    _accepted({**money, "rate_kind": "official"})
    _accepted({**money, "rate_kind": "average"})


@pytest.mark.parametrize("sun", ["always_up", "always_down"])
@pytest.mark.parametrize(
    "time_field", [{"sunrise": "06:20"}, {"sunset": "20:40"}, {"day_length_minutes": 860}]
)
def test_no_times_when_the_sun_stays_up_or_down(sun: str, time_field: dict[str, Any]) -> None:
    daylight = {**_payload("daylight"), "sun": sun}
    _accepted(daylight)
    _rejected({**daylight, **time_field})
    _accepted({**_payload("daylight"), **time_field})


@pytest.mark.parametrize(("only", "other"), [("sunrise", "sunset"), ("sunset", "sunrise")])
def test_a_daylight_card_can_say_it_has_only_one_of_the_two(only: str, other: str) -> None:
    card = {**_payload("daylight"), "only": only, only: "01:00"}
    _accepted(card)
    # The other one has no value, and neither has the day length.
    _rejected({**card, other: "23:00"})
    _rejected({**card, "day_length_minutes": 860})
    # With neither time the sun stays up or down: `sun` says that.
    _rejected({**card, only: None})
    _rejected({**card, "sun": "always_up"})
    _rejected({**card, "only": "noon"})


def test_a_daylight_card_saved_without_the_field_still_reads() -> None:
    card = {**_payload("daylight"), "sunrise": "01:00"}
    stored = read_stored_widget(card)
    assert isinstance(stored, Daylight)
    assert stored.only is None


def test_daylight_no_longer_carries_a_credit_link() -> None:
    _rejected({**_payload("daylight"), "credit_url": "https://sunrise-sunset.org/"})


@pytest.mark.parametrize("kind", ["climate_chart", "sea_conditions", "daylight", "time_difference"])
def test_a_card_can_name_the_point_it_was_measured_at(kind: str) -> None:
    _accepted({**_payload(kind), "measured_at": "Santa Cruz de Tenerife"})


def test_holidays_that_run_into_a_later_month_give_both_ends() -> None:
    holidays = {**_payload("public_holidays"), "year": 2026, "month": 12}
    _accepted({**holidays, "end_year": 2027, "end_month": 1})
    _rejected({**holidays, "end_year": 2027})
    _rejected({**holidays, "end_month": 1})
    _rejected({**holidays, "end_year": 2026, "end_month": 12})
    _rejected({**_payload("public_holidays"), "end_year": 2027, "end_month": 1})


def _place(name: str, kind: str = "town") -> dict[str, Any]:
    return {
        "id": f"Q-{name}",
        "name": name,
        "country": "Spain",
        "country_code": "ES",
        "kind": kind,
        "position": None,
        "facts_at": None,
    }


def _which(*labels: str, without: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    return [
        {"label": label, "value": label, **({} if label in without else {"place": _place(label)})}
        for label in labels
    ]


def test_place_choices_all_carry_a_place() -> None:
    base = _payload("choices")
    _accepted({**base, "options": _which("A", "B")})
    _rejected({**base, "options": _which("A", "B", without=("B",))})


def test_a_pick_that_is_the_yes_has_seven_places_at_most_and_one_not_yet() -> None:
    base = {**_payload("choices"), "sets_place": True}
    seven = tuple(f"P{n}" for n in range(7))
    _accepted({**base, "options": _which(*seven, "Not yet", without=("Not yet",))})
    _accepted({**base, "options": _which("A", "Not yet", without=("Not yet",))})
    # No "Not yet", two options without a place, a placeless option by another name.
    _rejected({**base, "options": _which("A", "B")})
    _rejected({**base, "options": _which("A", "Not yet", "No", without=("Not yet", "No"))})
    _rejected({**base, "options": _which("A", "No", without=("No",))})
    _rejected({**base, "options": _which("A", "Not yet")})
    eight = tuple(f"P{n}" for n in range(8))
    _rejected({**base, "options": _which(*eight)})


def test_a_pick_that_is_the_yes_offers_only_towns_and_islands() -> None:
    base = {**_payload("choices"), "sets_place": True}
    options = _which("A", "Not yet", without=("Not yet",))
    options[0]["place"] = _place("A", "country")
    _rejected({**base, "options": options})
    _accepted({**base, "sets_place": False, "options": [options[0], *_which("B")]})


def test_choice_labels_are_unique() -> None:
    base = _payload("choices")
    _accepted({**base, "options": [OPTION_A, OPTION_B]})
    _rejected({**base, "options": [OPTION_A, {**OPTION_B, "label": OPTION_A["label"]}]})


def test_not_known_links_only_to_travel_advice() -> None:
    base = _payload("not_known")
    _accepted({**base, "link": "https://www.gov.uk/foreign-travel-advice"})
    _rejected({**base, "link": "https://www.gov.uk/foreign-travel-advice/portugal"})
    _rejected({**base, "link": "https://example.com/foreign-travel-advice"})


PASSAGE: dict[str, Any] = {
    "id": "portugal#entry",
    "licence": "Open Government Licence v3.0",
    "licence_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
    "heading": "Entry requirements",
    "text": "Sample passage text.",
    "url": "https://www.gov.uk/foreign-travel-advice/portugal",
    "source_name": "GOV.UK",
    "updated_on": "2026-11-18",
}


@pytest.mark.parametrize("field", sorted(PASSAGE))
def test_a_passage_needs_its_link_and_date(field: str) -> None:
    base = {**_payload("passages"), "state": "filled", "sources": [SOURCE]}
    _accepted({**base, "passages": [PASSAGE]})
    _rejected({**base, "passages": [{k: v for k, v in PASSAGE.items() if k != field}]})


def test_filled_passages_are_not_an_empty_list() -> None:
    _rejected({**_payload("passages"), "state": "filled", "sources": [SOURCE], "passages": []})


def _quote() -> dict[str, Any]:
    return {
        "kind": "passages",
        "state": "filled",
        "place": "Lisbon",
        "passages": [
            {
                "id": "guide-1",
                "licence": "CC BY-SA 4.0",
                "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "heading": "Eat",
                "text": "Sample text.",
                "url": "https://en.wikivoyage.org/",
                "source_name": "Wikivoyage",
                "updated_on": "2026-11-02",
            }
        ],
        "sources": [{"status": "cached", "source": "Wikivoyage", "data_date": "2026-11-02"}],
    }


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("https://www.gov.uk/foreign-travel-advice", True),
        ("https://www.gov.uk/foreign-travel-advice/portugal", True),
        ("https://www.gov.uk/foreign-travel-advice-not", False),
        ("https://example.com/foreign-travel-advice/portugal", False),
    ],
)
def test_an_advice_link_is_only_govuks_travel_advice(url: str, allowed: bool) -> None:
    widget = {**_quote(), "advice_link": {"country": "Portugal", "url": url}}
    if allowed:
        TypeAdapter(Widget).validate_python(widget)
    else:
        with pytest.raises(ValidationError):
            TypeAdapter(Widget).validate_python(widget)


def test_a_hidden_card_quotes_nothing() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(Widget).validate_python({**_quote(), "hidden": True})
