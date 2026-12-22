"""The facts route's request and events (step 3, contract only)."""

from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from app.contract.facts import (
    DATED_KINDS,
    FactAbsent,
    FactEvent,
    FactReady,
    FactsDone,
    FactsRequest,
    FactsStart,
)

_EVENT: TypeAdapter[FactEvent] = TypeAdapter(FactEvent)
LOADING = {
    "kind": "daylight",
    "state": "loading",
    "sources": [],
    "place": "Lisbon",
    "dates_set": True,
    "about": {"id": "Q597", "country": "Portugal"},
}


@pytest.mark.parametrize(
    ("payload", "model"),
    [
        (
            {"type": "start", "place_id": "Q597", "month_key": None, "kinds": ["map", "money"]},
            FactsStart,
        ),
        ({"type": "fact", "place_id": "Q597", "widget": LOADING}, FactReady),
        ({"type": "absent", "place_id": "Q597", "kind": "sea_conditions"}, FactAbsent),
        ({"type": "done", "place_id": "Q597"}, FactsDone),
    ],
)
def test_events_are_told_apart_by_type(payload: dict[str, Any], model: type) -> None:
    assert isinstance(_EVENT.validate_python(payload), model)


def test_a_fact_is_one_of_the_fact_cards() -> None:
    brief = {"kind": "brief_summary", "state": "loading", "sources": []}
    with pytest.raises(ValidationError, match="not a fact"):
        _EVENT.validate_python({"type": "fact", "place_id": "Q597", "widget": brief})


@pytest.mark.parametrize(
    "about",
    [None, {"id": "Q36433", "country": "Portugal"}],
    ids=["no_place_said", "about_another_place"],
)
def test_a_fact_card_is_about_the_events_place(about: dict[str, str] | None) -> None:
    with pytest.raises(ValidationError, match="about"):
        _EVENT.validate_python(
            {"type": "fact", "place_id": "Q597", "widget": {**LOADING, "about": about}}
        )


def test_the_first_event_never_promises_a_sea_card() -> None:
    with pytest.raises(ValidationError, match="sea card"):
        _EVENT.validate_python(
            {"type": "start", "place_id": "Q597", "month_key": None, "kinds": ["sea_conditions"]}
        )


def test_the_first_event_always_says_which_month_it_is_for() -> None:
    with pytest.raises(ValidationError, match="month_key"):
        _EVENT.validate_python({"type": "start", "place_id": "Q597", "kinds": ["map"]})


def test_a_request_retries_one_known_fact_or_none() -> None:
    assert FactsRequest().retry is None
    assert FactsRequest.model_validate({"retry": "money"}).retry == "money"
    with pytest.raises(ValidationError):
        FactsRequest.model_validate({"retry": "fare_card"})


def test_the_dated_facts_are_the_ones_that_need_a_month() -> None:
    # Spec 6b.5: without a month the panel has the introduction, map, money and travel advice.
    assert {
        "climate_chart",
        "sea_conditions",
        "daylight",
        "time_difference",
        "public_holidays",
    } == DATED_KINDS
