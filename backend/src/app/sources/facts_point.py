"""Which point a place's figures are for, shared by the sources that use a position."""

from __future__ import annotations

from app.contract.common import GeoPoint
from app.contract.place import TripPlace

# Said on a card that needs a position when the place list has none (step 3 design, 6b.6).
NO_POSITION = "Layover has no position for this place"


def facts_point(place: TripPlace) -> tuple[GeoPoint | None, str | None]:
    """The position for weather, sea, daylight and time, and the name to show when it is not the
    place itself (an island's main town, `measured_at`)."""
    if place.facts_at is not None:
        return place.facts_at.position, place.facts_at.name
    return place.position, None
