"""The place a trip is about, and the place a widget is about (build step 3).

A trip's place is a town or an island. A country or a region is described the same way so that a
question about it can be answered, but it never becomes a trip's place.
"""

from typing import Annotated, Literal

from pydantic import Field

from app.contract.common import GeoPoint, Part, WidgetBase

PlaceKind = Literal["town", "island", "country", "region"]
# The kinds that can be a trip's place. City-states have the kind "town".
TRIP_PLACE_KINDS: frozenset[PlaceKind] = frozenset({"town", "island"})

Text = Annotated[str, Field(min_length=1)]


class FactsPoint(Part):
    """The point the figures are for, when it is not the place itself (an island's main town)."""

    name: Text
    position: GeoPoint


class TripPlace(Part):
    """A place from Layover's place list. `id` is its Wikidata ID."""

    id: Text
    name: Text
    country: Text
    country_code: Annotated[str, Field(pattern=r"^[A-Z]{2}$")] | None  # ISO 3166-1 alpha-2
    kind: PlaceKind
    position: GeoPoint | None
    facts_at: FactsPoint | None


class PlaceRef(Part):
    """Which place a card is about, compared by ID and never by name."""

    id: Text
    country: Text


class PlaceWidget(WidgetBase):
    """A widget that states facts about one place."""

    about: PlaceRef | None = None
