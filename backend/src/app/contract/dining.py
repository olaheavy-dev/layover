"""`DiningResult`: places to eat near a place, a source-level contract (issue #304).

It sits outside the `Widget` union until the dining card is designed (owner, 13 Dec 2026:
"Source contract for now (Recommended)"); a `dining` widget will later wrap these fields.
Venues come from OpenStreetMap; UK hygiene ratings come from the Food Standards Agency and are
joined only through OpenStreetMap's own `fhrs:id` tag. Decision 0011 rule 4: a missing value is
`None`, never "", "closed" or 0, and a real FHRS rating of 0 stays "0".
"""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, HttpUrl, model_validator

from app.contract.common import SourceLabel
from app.contract.widgets._parts import GeoPoint, Part

DietTag = Literal["vegetarian", "vegan", "halal", "gluten_free"]
DietValue = Literal["yes", "only", "limited", "no"]  # OSM `diet:*` values, as tagged
OSM_SOURCE = "OpenStreetMap"
FSA_SOURCE = "Food Standards Agency"


class HygieneRating(Part):
    """One Food Standards Agency rating, as the FSA gives it."""

    fhrs_id: int
    scheme: Literal["FHRS", "FHIS"]  # England, Wales and NI / Scotland
    value: str  # RatingValue verbatim: "0" to "5", "Pass", "Exempt", ...
    rating_date: date | None  # None when the FSA gives no date: shown "Not known"
    source: SourceLabel

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.value.strip():
            raise ValueError("a rating value is never blank")
        if self.source.status not in ("live", "cached"):
            raise ValueError("a rating's label is live or cached")
        return self


class DiningVenue(Part):
    """A restaurant, cafe or pub from OpenStreetMap."""

    osm_id: str  # "node/123", "way/456"
    name: str
    venue_type: Literal["restaurant", "cafe", "pub"]
    position: GeoPoint
    cuisine: list[str] | None  # None: not tagged
    diet: dict[DietTag, DietValue]  # only the tags OSM has; a missing tag is not "no"
    opening_hours: str | None  # OSM `opening_hours` verbatim; None: not tagged
    opening_hours_checked: date | None  # `check_date:opening_hours`
    website: HttpUrl | None
    hygiene_status: Literal["rated", "not_known", "not_in_scheme", "unavailable"]
    hygiene: HygieneRating | None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.hygiene is not None) != (self.hygiene_status == "rated"):
            raise ValueError("hygiene is set exactly when hygiene_status is rated")
        if self.cuisine is not None and not self.cuisine:
            raise ValueError("an untagged cuisine is None, never an empty list")
        return self


class DiningResult(BaseModel):
    """What the dining adapter returns for one place."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    place: str
    state: Literal["filled", "empty", "error"]
    venues: list[DiningVenue]
    sources: list[SourceLabel]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if any(s.status in ("fallback", "web_search") for s in self.sources):
            raise ValueError(
                "dining sources are live, cached or unavailable, never fallback or web search"
            )
        osm = [s for s in self.sources if s.source == OSM_SOURCE]
        osm_answered = any(s.status in ("live", "cached") for s in osm)
        if self.state in ("filled", "empty") and not osm_answered:
            raise ValueError(f"a {self.state} result needs a live or cached OpenStreetMap label")
        if self.state == "empty" and any(s.status == "unavailable" for s in self.sources):
            raise ValueError("an empty result has no unavailable label: that is the error state")
        if self.state == "filled" and not self.venues:
            raise ValueError("a filled result needs at least one venue")
        if self.state != "filled" and self.venues:
            raise ValueError(f"a {self.state} result has no venues")
        if self.state == "error" and not any(s.status == "unavailable" for s in osm):
            raise ValueError("an error result needs an unavailable OpenStreetMap label")
        if any(v.hygiene_status == "unavailable" for v in self.venues) and not any(
            s.source == FSA_SOURCE and s.status == "unavailable" for s in self.sources
        ):
            raise ValueError(
                "an unavailable rating needs an unavailable Food Standards Agency label"
            )
        return self
