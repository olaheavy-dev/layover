"""Tests for the Explore contract (`ExploreResult`, `SightsResult`, `EventsResult`), issue #326.

Expected failure before `app.contract.explore` exists: the import fails. Decision 0011: a missing
value is None (never 0 or ""), every outside value carries its label, and a failed source is the
error state, never an empty list.
"""

from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.contract.common import SourceLabel
from app.contract.dining import DiningResult
from app.contract.explore import (
    Event,
    EventPrice,
    EventsResult,
    ExplorePlace,
    ExploreResult,
    Sight,
    SightsResult,
)
from app.contract.widgets._parts import GeoPoint

NOW = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
OSM = SourceLabel(
    status="live",
    source="OpenStreetMap",
    source_url="https://www.openstreetmap.org/copyright",
    captured_at=NOW,
)
WIKIVOYAGE = SourceLabel(
    status="live",
    source="Wikivoyage",
    source_url="https://en.wikivoyage.org/wiki/Lisbon",
    captured_at=NOW,
)
TICKETMASTER = SourceLabel(status="live", source="Ticketmaster", captured_at=NOW)
DOWN_OSM = SourceLabel(status="unavailable", source="OpenStreetMap")
POINT = GeoPoint(lat=38.71, lon=-9.13)


def sight(**changes: Any) -> Sight:
    fields: dict[str, Any] = {
        "osm_id": "node/1",
        "name": "Sample Castle",
        "kind": "castle",
        "position": POINT,
        "wikidata": None,
        "opening_hours": None,
        "website": None,
        "summary": None,
        "summary_source": None,
    }
    fields.update(changes)
    return Sight(**fields)


def event(**changes: Any) -> Event:
    fields: dict[str, Any] = {
        "id": "sample-1",
        "name": "Sample concert",
        "start_date": date(2026, 12, 20),
        "start_time": None,
        "venue": None,
        "position": None,
        "url": "https://example.com/e/1",
        "price": None,
        "category": None,
    }
    fields.update(changes)
    return Event(**fields)


def place(**changes: Any) -> ExplorePlace:
    fields: dict[str, Any] = {
        "qid": "Q597",
        "name": "Lisbon",
        "country": "Portugal",
        "slug": "lisbon",
        "position": POINT,
    }
    fields.update(changes)
    return ExplorePlace(**fields)


def test_summary_needs_its_source() -> None:
    with pytest.raises(ValidationError):
        sight(summary="A castle.", summary_source=None)
    with pytest.raises(ValidationError):
        sight(summary=None, summary_source=WIKIVOYAGE)
    with pytest.raises(ValidationError):  # the source must be Wikivoyage, live or cached
        sight(summary="A castle.", summary_source=OSM)
    assert sight(summary="A castle.", summary_source=WIKIVOYAGE).summary == "A castle."


def test_a_blank_summary_is_refused() -> None:
    with pytest.raises(ValidationError):
        sight(summary="  ", summary_source=WIKIVOYAGE)


def test_wikidata_must_look_like_a_qid() -> None:
    assert sight(wikidata="Q42").wikidata == "Q42"
    with pytest.raises(ValidationError):
        sight(wikidata="42")


def test_filled_sights_need_an_openstreetmap_label() -> None:
    with pytest.raises(ValidationError):
        SightsResult(place="Lisbon", state="filled", sights=[sight()], sources=[WIKIVOYAGE])
    with pytest.raises(ValidationError):  # an unavailable OSM label is not an answer
        SightsResult(place="Lisbon", state="filled", sights=[sight()], sources=[DOWN_OSM])
    ok = SightsResult(place="Lisbon", state="filled", sights=[sight()], sources=[OSM])
    assert ok.state == "filled"


def test_sights_states_match_their_lists() -> None:
    with pytest.raises(ValidationError):  # filled needs a sight
        SightsResult(place="Lisbon", state="filled", sights=[], sources=[OSM])
    with pytest.raises(ValidationError):  # empty holds none
        SightsResult(place="Lisbon", state="empty", sights=[sight()], sources=[OSM])
    with pytest.raises(ValidationError):  # empty is a real answer, so no unavailable label
        SightsResult(place="Lisbon", state="empty", sights=[], sources=[OSM, DOWN_OSM])
    with pytest.raises(ValidationError):  # an error needs the unavailable OSM label
        SightsResult(place="Lisbon", state="error", sights=[], sources=[OSM])
    assert SightsResult(place="Lisbon", state="error", sights=[], sources=[DOWN_OSM]).sights == []


def test_sights_never_take_a_fallback_or_web_search_label() -> None:
    fallback = SourceLabel(status="fallback", source="OpenStreetMap")
    with pytest.raises(ValidationError):
        SightsResult(place="Lisbon", state="empty", sights=[], sources=[OSM, fallback])


def test_events_price_min_is_never_above_max() -> None:
    with pytest.raises(ValidationError):
        EventPrice(currency="GBP", min=Decimal("30"), max=Decimal("20"))
    ok = EventPrice(currency="GBP", min=Decimal("20"), max=Decimal("20"))
    assert ok.max == Decimal("20")
    assert EventPrice(currency="GBP", min=Decimal("20"), max=None).max is None


def test_event_price_currency_is_a_code_and_never_negative() -> None:
    with pytest.raises(ValidationError):
        EventPrice(currency="pounds", min=Decimal("1"), max=None)
    with pytest.raises(ValidationError):
        EventPrice(currency="GBP", min=Decimal("-1"), max=None)


def test_a_missing_event_price_is_none_not_zero() -> None:
    assert event().price is None
    assert event(start_time=time(19, 30)).start_time == time(19, 30)


def test_filled_events_need_an_event_and_a_ticketmaster_label() -> None:
    with pytest.raises(ValidationError):
        EventsResult(state="filled", events=[], sources=[TICKETMASTER])
    with pytest.raises(ValidationError):
        EventsResult(state="filled", events=[event()], sources=[OSM])
    ok = EventsResult(state="filled", events=[event()], sources=[TICKETMASTER])
    assert ok.events[0].name == "Sample concert"


def test_events_states() -> None:
    with pytest.raises(ValidationError):  # empty holds none
        EventsResult(state="empty", events=[event()], sources=[TICKETMASTER])
    down = SourceLabel(status="unavailable", source="Ticketmaster")
    with pytest.raises(ValidationError):  # an error needs the unavailable label
        EventsResult(state="error", events=[], sources=[TICKETMASTER])
    assert EventsResult(state="error", events=[], sources=[down]).events == []
    assert EventsResult(state="empty", events=[], sources=[TICKETMASTER]).state == "empty"


def dining_error() -> DiningResult:
    return DiningResult(place="Lisbon", state="error", venues=[], sources=[DOWN_OSM])


def sights_error() -> SightsResult:
    return SightsResult(place="Lisbon", state="error", sights=[], sources=[DOWN_OSM])


def test_a_place_may_have_no_position() -> None:
    assert place(position=None).position is None


def test_an_explore_result_has_ordered_dates() -> None:
    with pytest.raises(ValidationError):
        ExploreResult(
            place=place(),
            date_from=date(2026, 12, 20),
            date_to=date(2026, 12, 19),
            dining=dining_error(),
            sights=sights_error(),
            events=None,
            unavailable_reason=None,
        )


def test_no_position_means_every_section_is_in_error_with_a_reason() -> None:
    nowhere = place(position=None)
    dates: dict[str, Any] = {"date_from": date(2026, 12, 14), "date_to": date(2026, 12, 21)}
    ok = ExploreResult(
        place=nowhere,
        dining=dining_error(),
        sights=sights_error(),
        events=None,
        unavailable_reason="Layover has no map position for this place",
        **dates,
    )
    assert ok.unavailable_reason
    with pytest.raises(ValidationError):  # no reason given
        ExploreResult(
            place=nowhere, dining=dining_error(), sights=sights_error(), events=None, **dates
        )
    empty_sights = SightsResult(place="Lisbon", state="empty", sights=[], sources=[OSM])
    with pytest.raises(ValidationError):  # an empty list would hide the missing position
        ExploreResult(
            place=nowhere,
            dining=dining_error(),
            sights=empty_sights,
            events=None,
            unavailable_reason="Layover has no map position for this place",
            **dates,
        )
    with pytest.raises(ValidationError):  # a reason on a place that has a position
        ExploreResult(
            place=place(),
            dining=dining_error(),
            sights=sights_error(),
            events=None,
            unavailable_reason="Layover has no map position for this place",
            **dates,
        )


def test_slug_is_lower_case_ascii() -> None:
    assert place(slug="sao-paulo").slug == "sao-paulo"
    with pytest.raises(ValidationError):
        place(slug="São Paulo")
