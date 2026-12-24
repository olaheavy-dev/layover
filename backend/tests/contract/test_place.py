"""A trip's place, the offer that sets it, and the streamed `trip_update` event (step 3)."""

import json
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from app.chat.sse import encode_event
from app.contract.chat import ChatEvent, TripUpdate, TripUpdateValue
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets import WIDGET_KINDS, Widget
from app.contract.widgets.place_offer import PlaceOffer

LISBON: dict[str, Any] = {
    "id": "Q597",
    "name": "Lisbon",
    "country": "Portugal",
    "country_code": "PT",
    "kind": "town",
    "position": {"lat": 38.708, "lon": -9.139},
    "facts_at": None,
}
OFFER: dict[str, Any] = {
    "kind": "place_offer",
    "state": "filled",
    "sources": [],
    "place": LISBON,
    "replaces": None,
    "question": "Plan this trip around Lisbon?",
    "yes_label": "Yes, use Lisbon",
    "no_label": "Not yet",
}
_WIDGET: TypeAdapter[Widget] = TypeAdapter(Widget)


def test_an_island_names_the_town_its_figures_are_for() -> None:
    island = {
        **LISBON,
        "name": "Tenerife",
        "kind": "island",
        "facts_at": {"name": "Santa Cruz de Tenerife", "position": {"lat": 28.4667, "lon": -16.25}},
    }
    place = TripPlace.model_validate(island)
    assert place.facts_at is not None
    assert place.facts_at.name == "Santa Cruz de Tenerife"


@pytest.mark.parametrize(
    "change",
    [{"country_code": "pt"}, {"country_code": "PRT"}, {"kind": "city"}, {"name": ""}],
)
def test_a_bad_place_is_refused(change: dict[str, Any]) -> None:
    TripPlace.model_validate(LISBON)
    with pytest.raises(ValidationError):
        TripPlace.model_validate({**LISBON, **change})


def test_an_offer_needs_no_source() -> None:
    assert isinstance(_WIDGET.validate_python(OFFER), PlaceOffer)


@pytest.mark.parametrize("kind", ["country", "region"])
def test_only_a_town_or_island_can_be_offered(kind: str) -> None:
    with pytest.raises(ValidationError):
        _WIDGET.validate_python({**OFFER, "place": {**LISBON, "kind": kind}})


@pytest.mark.parametrize("field", ["place", "question", "yes_label", "no_label"])
def test_a_filled_offer_needs_all_its_parts(field: str) -> None:
    with pytest.raises(ValidationError):
        _WIDGET.validate_python({k: v for k, v in OFFER.items() if k != field})


@pytest.mark.parametrize(
    "kind",
    [
        "map",
        "place_intro",
        "climate_chart",
        "sea_conditions",
        "daylight",
        "time_difference",
        "public_holidays",
        "money",
        "advice_card",
        "passages",
    ],
)
def test_every_fact_widget_says_which_place_it_is_about(kind: str) -> None:
    union = TypeAdapter(Widget).json_schema()["$defs"]
    name = "".join(part.capitalize() for part in kind.split("_"))
    assert "about" in union[name]["properties"]
    assert kind in WIDGET_KINDS
    PlaceRef(id="Q597", country="Portugal")


def test_trip_update_always_carries_the_whole_state_with_explicit_nulls() -> None:
    event = TripUpdate(
        name="trip_update",
        value=TripUpdateValue(
            place=TripPlace.model_validate({**LISBON, "country_code": None}),
            name="Lisbon",
            month_key=None,
            passed_month=None,
        ),
    )
    encoded = encode_event(event)
    value = json.loads(encoded.removeprefix(b"data: "))["value"]
    assert value == {
        "place": {**LISBON, "country_code": None},
        "name": "Lisbon",
        "monthKey": None,
        "passedMonth": None,
    }
    assert b'"monthKey":null' in encoded
    back = TypeAdapter(ChatEvent).validate_python(json.loads(encoded.removeprefix(b"data: ")))
    assert isinstance(back, TripUpdate)
    assert back.value.month_key is None


@pytest.mark.parametrize("missing", ["place", "name", "monthKey", "passedMonth"])
def test_trip_update_needs_every_field(missing: str) -> None:
    value = {"place": None, "name": None, "monthKey": None, "passedMonth": None}
    del value[missing]
    with pytest.raises(ValidationError):
        TripUpdateValue.model_validate(value)
