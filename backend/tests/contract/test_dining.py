"""Tests for the dining source contract (`DiningResult`), issue #304.

Expected failure before `app.contract.dining` exists: the import fails. A source-level contract
sits outside the `Widget` union until the card is designed (owner, 13 Dec 2026: "Source contract
for now (Recommended)"). Decision 0011 rule 4: a missing rating is never shown as 0, and a real
FHRS 0 stays "0".
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from app.contract.common import SourceLabel
from app.contract.dining import DiningResult, DiningVenue, HygieneRating
from app.contract.widgets._parts import GeoPoint

NOW = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)
OSM = SourceLabel(
    status="live",
    source="OpenStreetMap",
    source_url="https://www.openstreetmap.org/copyright",
    captured_at=NOW,
)
FSA = SourceLabel(
    status="live",
    source="Food Standards Agency",
    source_url="https://ratings.food.gov.uk/",
    captured_at=NOW,
)


def rating(value: str = "5", label: SourceLabel = FSA) -> HygieneRating:
    return HygieneRating(
        fhrs_id=1, scheme="FHRS", value=value, rating_date=date(2026, 1, 2), source=label
    )


def venue(**changes: Any) -> DiningVenue:
    fields: dict[str, Any] = {
        "osm_id": "node/1",
        "name": "Sample Cafe",
        "venue_type": "cafe",
        "position": GeoPoint(lat=53.96, lon=-1.08),
        "cuisine": None,
        "diet": {},
        "opening_hours": None,
        "opening_hours_checked": None,
        "website": None,
        "hygiene_status": "not_known",
        "hygiene": None,
    }
    fields.update(changes)
    return DiningVenue(**fields)


def test_a_rated_venue_needs_its_rating() -> None:
    with pytest.raises(ValidationError):
        venue(hygiene_status="rated", hygiene=None)
    assert venue(hygiene_status="rated", hygiene=rating()).hygiene is not None


def test_an_unrated_venue_has_no_rating() -> None:
    for status in ("not_known", "not_in_scheme", "unavailable"):
        with pytest.raises(ValidationError):
            venue(hygiene_status=status, hygiene=rating())
        assert venue(hygiene_status=status).hygiene is None


def test_a_rating_keeps_its_value_as_given() -> None:
    """Working: the FSA's RatingValue is text, so "0", "Pass" and "AwaitingInspection" are kept.

    Source: https://api.ratings.food.gov.uk/help (RatingValue is a string), read 14 Dec 2026.
    """
    for value in ("0", "Pass", "AwaitingInspection"):
        assert rating(value).value == value
    with pytest.raises(ValidationError):
        rating("  ")


def test_a_rating_label_is_live_or_cached() -> None:
    cached = SourceLabel(
        status="cached", source="Food Standards Agency", data_date=date(2026, 12, 1)
    )
    assert rating(label=cached).source.status == "cached"
    for status in ("fallback", "unavailable"):
        with pytest.raises(ValidationError):
            rating(label=SourceLabel(status=status, source="Food Standards Agency"))


def test_an_untagged_cuisine_is_none_not_empty() -> None:
    assert venue(cuisine=None).cuisine is None
    assert venue(cuisine=["italian"]).cuisine == ["italian"]
    with pytest.raises(ValidationError):
        venue(cuisine=[])


def test_filled_needs_an_openstreetmap_label() -> None:
    result = DiningResult(place="York", state="filled", venues=[venue()], sources=[OSM])
    assert result.venues
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="filled", venues=[], sources=[OSM])
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="filled", venues=[venue()], sources=[FSA])
    with pytest.raises(ValidationError):
        DiningResult(
            place="York",
            state="filled",
            venues=[venue()],
            sources=[SourceLabel(status="unavailable", source="OpenStreetMap")],
        )


def test_error_has_no_venues() -> None:
    down = SourceLabel(status="unavailable", source="OpenStreetMap")
    assert DiningResult(place="York", state="error", venues=[], sources=[down]).venues == []
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="error", venues=[venue()], sources=[down])
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="error", venues=[], sources=[OSM])


def test_empty_has_no_venues() -> None:
    assert DiningResult(place="York", state="empty", venues=[], sources=[OSM]).state == "empty"
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="empty", venues=[venue()], sources=[OSM])


def test_empty_needs_a_live_or_cached_openstreetmap_label() -> None:
    """An empty result means OpenStreetMap answered and had nothing: its label is Live or Cached,
    and no label says Unavailable (that is the error state)."""
    down = SourceLabel(status="unavailable", source="OpenStreetMap")
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="empty", venues=[], sources=[down])
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="empty", venues=[], sources=[])
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="empty", venues=[], sources=[OSM, down])
    cached = SourceLabel(status="cached", source="OpenStreetMap", data_date=date(2026, 12, 1))
    assert DiningResult(place="York", state="empty", venues=[], sources=[cached]).sources


def test_sources_are_never_web_search_or_fallback() -> None:
    """Decision 0011 rule 2 and 0017: dining has no fallback source, and Web search is only for
    `web_results`."""
    for status in ("fallback", "web_search"):
        odd = SourceLabel(status=status, source="Other", captured_at=NOW)
        with pytest.raises(ValidationError):
            DiningResult(place="York", state="empty", venues=[], sources=[OSM, odd])


def test_an_unavailable_rating_needs_an_unavailable_fsa_label() -> None:
    """A venue whose hygiene is `unavailable` means the FSA failed, so the result says so."""
    unknown = venue(hygiene_status="unavailable")
    down = SourceLabel(status="unavailable", source="Food Standards Agency")
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="filled", venues=[unknown], sources=[OSM])
    with pytest.raises(ValidationError):
        DiningResult(place="York", state="filled", venues=[unknown], sources=[OSM, FSA])
    ok = DiningResult(place="York", state="filled", venues=[unknown], sources=[OSM, down])
    assert ok.venues
