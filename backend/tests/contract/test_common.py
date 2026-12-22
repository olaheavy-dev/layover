"""Tests for the source labels and the widget base."""

from datetime import UTC, date, datetime

import pytest
from pydantic import TypeAdapter, ValidationError

from app.contract.common import (
    NO_OUTSIDE_SOURCE,
    MoneyEstimate,
    MoneyValue,
    SourceLabel,
    WidgetBase,
)
from app.contract.samples import load_sample_widgets
from app.contract.widgets import Widget
from app.settings import DEFAULT_SAMPLES_DIR


class _Widget(WidgetBase):
    """Test-only widget that adds the `kind` field later widgets carry."""

    kind: str


def _label() -> SourceLabel:
    return SourceLabel(status="live", source="Open-Meteo")


def test_cached_label_needs_a_date() -> None:
    with pytest.raises(ValidationError):
        SourceLabel(status="cached", source="Open-Meteo")


def test_cached_label_with_release_date_only() -> None:
    label = SourceLabel(status="cached", source="FCDO", data_date=date(2026, 11, 4))
    assert label.captured_at is None


def test_cached_label_with_captured_at_only() -> None:
    label = SourceLabel(
        status="cached", source="Open-Meteo", captured_at=datetime(2026, 11, 1, tzinfo=UTC)
    )
    assert label.data_date is None


def test_unavailable_label_needs_no_time() -> None:
    label = SourceLabel(status="unavailable", source="Duffel")
    assert label.captured_at is None
    assert label.data_date is None


def test_source_name_is_never_empty() -> None:
    with pytest.raises(ValidationError):
        SourceLabel(status="live", source="")


def test_naive_captured_at_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SourceLabel(status="live", source="Duffel", captured_at=datetime(2026, 11, 1))


def test_not_known_needs_missing_reason() -> None:
    with pytest.raises(ValidationError):
        _Widget(kind="visa", state="not_known", sources=[], missing=None)
    ok = _Widget(kind="visa", state="not_known", sources=[], missing="No source covers it.")
    assert ok.missing == "No source covers it."


def test_filled_widget_needs_a_source() -> None:
    with pytest.raises(ValidationError):
        _Widget(kind="weather", state="filled", sources=[])
    assert _Widget(kind="weather", state="filled", sources=[_label()]).state == "filled"


def test_filled_widget_without_source_allowed_for_own_content_kinds() -> None:
    assert frozenset({"brief_summary", "not_known", "place_offer"}) == NO_OUTSIDE_SOURCE
    for kind in NO_OUTSIDE_SOURCE:
        assert _Widget(kind=kind, state="filled", sources=[]).sources == []


def test_widget_base_is_frozen_and_forbids_extra() -> None:
    widget = _Widget(kind="weather", state="empty", sources=[])
    with pytest.raises(ValidationError):
        widget.state = "error"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        _Widget(kind="weather", state="empty", sources=[], surprise=1)  # type: ignore[call-arg]


def test_money_rejects_float() -> None:
    with pytest.raises(ValidationError):
        MoneyValue(amount_minor=19.5, currency="GBP")


def test_money_rejects_numeric_string() -> None:
    with pytest.raises(ValidationError):
        MoneyValue(amount_minor="1950", currency="GBP")


@pytest.mark.parametrize("code", ["gbp", "GBPX", "GB", "G1P"])
def test_currency_code_shape(code: str) -> None:
    with pytest.raises(ValidationError):
        MoneyValue(amount_minor=1, currency=code)


def test_estimate_is_marked() -> None:
    exact = MoneyValue(amount_minor=12345, currency="GBP")
    shown = MoneyValue(amount_minor=12000, currency="GBP")
    with pytest.raises(ValidationError):
        MoneyEstimate(exact=exact, shown=shown)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        MoneyEstimate(exact=exact, shown=shown, is_estimate=False)  # an exact value shows as is
    assert MoneyEstimate(exact=exact, shown=shown, is_estimate=True).is_estimate is True
    same = MoneyEstimate(exact=exact, shown=exact, is_estimate=False)
    assert same.is_estimate is False
    other_currency = MoneyValue(amount_minor=12345, currency="EUR")
    with pytest.raises(ValidationError):
        MoneyEstimate(exact=exact, shown=other_currency, is_estimate=False)


def test_estimate_currencies_must_match() -> None:
    with pytest.raises(ValidationError):
        MoneyEstimate(
            exact=MoneyValue(amount_minor=100, currency="GBP"),
            shown=MoneyValue(amount_minor=100, currency="EUR"),
            is_estimate=True,
        )


@pytest.mark.parametrize("state", ["loading", "filled", "empty", "error", "not_known"])
def test_missing_is_never_an_empty_string(state: str) -> None:
    with pytest.raises(ValidationError):
        _Widget(kind="x", state=state, sources=[_label()], missing="")


# Decision 0017 (amends 0011 rule 2): a fifth label, Web search, used only by `web_results`.


def _web_label(**extra: object) -> SourceLabel:
    return SourceLabel.model_validate(
        {
            "status": "web_search",
            "source": "Tavily web search",
            "captured_at": "2026-11-18T09:00:00Z",
            **extra,
        }
    )


def test_web_search_label_carries_its_retrieval_date() -> None:
    assert _web_label().captured_at == datetime(2026, 11, 18, 9, tzinfo=UTC)
    with pytest.raises(ValidationError, match="retrieval"):
        SourceLabel(status="web_search", source="Tavily web search")


def test_web_search_label_is_only_for_web_results() -> None:
    with pytest.raises(ValidationError, match="web_results"):
        _Widget(kind="weather", state="filled", sources=[_web_label()])
    assert _Widget(kind="web_results", state="filled", sources=[_web_label()]).sources


# --- Map fields (#239): a widget that carries positions names where they came from --------------

_MAN = {"iata": "MAN", "name": "Manchester Airport", "position": {"lat": 53.3494, "lon": -2.2795}}
_LIS = {
    "iata": "LIS",
    "name": "Lisbon Humberto Delgado Airport",
    "position": {"lat": 38.7813, "lon": -9.1359},
}
_ROUTE = {"origin": _MAN, "destination": _LIS}
_POINT = {"lat": 38.7140, "lon": -9.1335}
_TRAVELPAYOUTS = {"status": "cached", "source": "Travelpayouts", "data_date": "2026-11-15"}
_OURAIRPORTS = {"status": "cached", "source": "OurAirports", "data_date": "2026-12-11"}
_WIKIDATA = {"status": "cached", "source": "Wikidata", "data_date": "2026-12-11"}
_OSM = {
    "status": "live",
    "source": "OpenStreetMap, through Overpass",
    "captured_at": "2026-11-18T09:00:00Z",
}


def _widget(payload: dict[str, object]) -> object:
    return TypeAdapter(Widget).validate_python({"state": "filled", **payload})


def _refused(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="sources"):
        _widget(payload)


def test_widgets_with_positions_are_marked_samples() -> None:
    """The "Sample" marking is the loader's `is_sample` flag, not a source name: every shipped
    sample that carries a map field is marked as a sample, and still validates."""
    items = load_sample_widgets(DEFAULT_SAMPLES_DIR)

    def has_map_field(widget: object) -> bool:
        text = widget.model_dump_json(exclude_none=True)  # type: ignore[attr-defined]
        return '"route"' in text or '"position"' in text

    with_fields = [i for i in items if has_map_field(i.widget)]
    assert with_fields
    assert all(i.is_sample is True for i in with_fields)


def test_fare_card_route_lists_ourairports() -> None:
    base = {"kind": "fare_card", "origin": "MAN", "destination": "LIS", "month": "2027-05"}
    _widget({**base, "route": _ROUTE, "sources": [_TRAVELPAYOUTS, _OURAIRPORTS]})
    _refused({**base, "route": _ROUTE, "sources": [_TRAVELPAYOUTS]})
    _widget({**base, "route": None, "sources": [_TRAVELPAYOUTS]})  # no route: nothing to name


def test_comparison_table_positions_list_ourairports_and_wikidata() -> None:
    base = {"kind": "comparison_table", "sources": [_TRAVELPAYOUTS]}
    card = {"place": "Lisbon", "card_state": "ready"}
    _widget({**base, "cards": [{**card, "position": _POINT}], "sources": [_WIKIDATA]})
    _refused({**base, "cards": [{**card, "position": _POINT}]})  # no Wikidata
    _refused({**base, "cards": [{**card, "position": _POINT}], "sources": [_OURAIRPORTS]})
    _widget({**base, "cards": [{**card, "route": _ROUTE}], "sources": [_OURAIRPORTS]})
    _refused(
        {**base, "cards": [{**card, "route": _ROUTE}], "sources": [_WIKIDATA]}
    )  # no OurAirports
    _widget({**base, "cards": [{**card}], "sources": [_TRAVELPAYOUTS]})  # nothing placed


def test_itinerary_day_positions_list_openstreetmap() -> None:
    base = {"kind": "itinerary_day", "day_number": 1, "starts_from_centre": True}
    stop = {"name": "Castelo de São Jorge", "position": {"lat": 38.71393, "lon": -9.13348}}
    _widget({**base, "stops": [stop], "sources": [_OSM]})
    _refused({**base, "stops": [stop], "sources": [_TRAVELPAYOUTS]})
    _widget({**base, "stops": [{"name": "Castelo de São Jorge"}], "sources": [_WIKIDATA]})


def test_hotel_list_positions_list_openstreetmap() -> None:
    base = {"kind": "hotel_list", "place": "Lisbon"}
    hotel = {"name": "Sample Hotel Alfama", "position": {"lat": 38.71177, "lon": -9.12838}}
    _widget({**base, "hotels": [hotel], "sources": [_OSM]})
    _refused({**base, "hotels": [hotel], "sources": [_WIKIDATA]})
    _widget({**base, "hotels": [{"name": "Sample Hotel Alfama"}], "sources": [_WIKIDATA]})


def test_a_wikidata_stop_is_accepted() -> None:
    base = {"kind": "itinerary_day", "day_number": 1, "starts_from_centre": True}
    stop = {"name": "Castelo de São Jorge", "position": {"lat": 38.71389, "lon": -9.13333}}
    _widget({**base, "stops": [stop], "sources": [_WIKIDATA]})


def test_an_unavailable_source_label_does_not_stand_behind_a_position() -> None:
    """An unavailable or fallback label says the source gave nothing, so it is refused."""
    base = {"kind": "fare_card", "origin": "MAN", "destination": "LIS", "month": "2027-05"}
    for status in ("unavailable", "fallback"):
        _refused({**base, "route": _ROUTE, "sources": [{**_OURAIRPORTS, "status": status}]})
    day = {"kind": "itinerary_day", "day_number": 1, "starts_from_centre": True}
    stop = {"name": "Castelo", "position": {"lat": 38.71389, "lon": -9.13333}}
    _refused({**day, "stops": [stop], "sources": [{**_OSM, "status": "unavailable"}]})
    hotels = {
        "kind": "hotel_list",
        "place": "Lisbon",
        "hotels": [{"name": "S", "position": _POINT}],
    }
    _refused({**hotels, "sources": [{**_OSM, "status": "unavailable"}]})
    _refused({**hotels, "sources": [_WIKIDATA]})  # hotels take OpenStreetMap only


def test_date_kind_defaults_to_released() -> None:
    """A label saved before `date_kind` existed reads as a publisher's release date.

    Working: a label with only `data_date` has no `date_kind`, so it must read "released", the
    wording every saved trip used before this field (#263).
    """
    saved = {"status": "cached", "source": "FCDO", "data_date": "2026-11-04"}
    assert SourceLabel.model_validate(saved).date_kind == "released"
    downloaded = SourceLabel.model_validate({**saved, "date_kind": "downloaded"})
    assert downloaded.date_kind == "downloaded"
    with pytest.raises(ValidationError):
        SourceLabel.model_validate({**saved, "date_kind": "made"})
