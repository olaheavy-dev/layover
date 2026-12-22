"""Tests for the trip model."""

import pytest
from pydantic import ValidationError

from app.contract.trip import Pin, ShareSettings, Trip
from app.contract.widgets import FareCard


def test_share_hides_budget_by_default() -> None:
    assert ShareSettings().include_budget_and_travellers is False


def test_trip_sections_optional() -> None:
    trip = Trip(trip_id="t1", is_sample=True, name="Empty trip", share=ShareSettings())
    assert trip.brief is None
    assert trip.days == []


def test_days_are_itinerary_days() -> None:
    card = FareCard(
        kind="fare_card",
        state="not_known",
        sources=[],
        missing="no fare data",
        origin="LON",
        destination="LIS",
        month="2027-05",
    )
    with pytest.raises(ValidationError):
        Trip(trip_id="t1", is_sample=True, name="Bad", share=ShareSettings(), days=[card])


def test_a_pin_points_at_a_stored_widget_and_copies_nothing() -> None:
    pin = Pin(message_seq=2, widget_index=0, kind="daylight", pinned_at="2026-12-15T09:00:00Z")
    assert set(Pin.model_fields) == {
        "message_seq",
        "widget_index",
        "kind",
        "pinned_at",
        "place_id",
        "place_name",
    }
    assert (pin.place_id, pin.place_name) == (None, None)
    trip = Trip(trip_id="t1", is_sample=False, name="A trip", share=ShareSettings(), pinned=[pin])
    assert trip.pinned == [pin]


@pytest.mark.parametrize(
    "fields",
    [
        {"message_seq": 0, "widget_index": 0},
        {"message_seq": 1, "widget_index": -1},
        {"message_seq": 1, "widget_index": 0, "widget": {"kind": "daylight"}},
    ],
)
def test_a_pin_refuses_a_bad_position_or_a_copy(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Pin(kind="daylight", pinned_at="2026-12-15T09:00:00Z", **fields)
