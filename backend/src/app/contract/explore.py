"""The Explore contract: what is in a place, from dining, sights and (later) events (issue #326).

`ExploreResult` joins three source-level results, each with its own state, so one failing source
never hides the others. Decision 0011: a missing value is `None` (never "", 0 or "closed"), every
outside value carries its label, and a source that cannot answer is the `error` state with an
Unavailable label, never an empty list. Dining is #304's `DiningResult`, unchanged.
"""

from datetime import date, time
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.contract.common import SourceLabel
from app.contract.dining import OSM_SOURCE, DiningResult
from app.contract.widgets._parts import GeoPoint, Part

WIKIVOYAGE_SOURCE = "Wikivoyage"
TICKETMASTER_SOURCE = "Ticketmaster"
NO_POSITION_REASON = "Layover has no map position for this place"
Qid = Annotated[str, Field(pattern=r"^Q[0-9]+$")]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]


class ExplorePlace(BaseModel):
    """A place from `backend/src/app/data/places.json`, as Explore addresses it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: Qid
    name: str
    country: str
    slug: Slug
    # None for a place the list has no position for: never 0, 0 (decision 0011, rule 4).
    position: GeoPoint | None


class PlaceChoices(BaseModel):
    """The body of a 409: the name is shared by places in several countries."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    type: str
    title: str
    status: int
    detail: str | None = None
    choices: list[ExplorePlace]


def _checked_sources(sources: list[SourceLabel], state: str, answerer: str, what: str) -> None:
    """The label rules shared by sights and events: live or cached, never fallback or web search."""
    if any(s.status in ("fallback", "web_search") for s in sources):
        raise ValueError(f"{what} sources are live, cached or unavailable, never fallback")
    main = [s for s in sources if s.source == answerer]
    answered = any(s.status in ("live", "cached") for s in main)
    if state in ("filled", "empty") and not answered:
        raise ValueError(f"a {state} result needs a live or cached {answerer} label")
    if state == "empty" and any(s.status == "unavailable" for s in sources):
        raise ValueError("an empty result has no unavailable label: that is the error state")
    if state == "error" and not any(s.status == "unavailable" for s in main):
        raise ValueError(f"an error result needs an unavailable {answerer} label")


class Sight(Part):
    """An attraction, museum, gallery, viewpoint, castle or monument from OpenStreetMap."""

    osm_id: str  # "node/123", "way/456"
    name: str
    kind: Literal["attraction", "museum", "gallery", "viewpoint", "castle", "monument"]
    position: GeoPoint
    wikidata: Qid | None
    opening_hours: str | None  # OSM verbatim, never read as "open now"; None: shown "Not known"
    website: HttpUrl | None
    # Wikivoyage listing text, joined only when its Wikidata ID matches (never by name).
    summary: str | None
    summary_source: SourceLabel | None  # set exactly when `summary` is set

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.summary is None) != (self.summary_source is None):
            raise ValueError("summary and summary_source are set together")
        if self.summary is not None and not self.summary.strip():
            raise ValueError("a summary is never blank: use None")
        if self.summary_source is not None and not (
            self.summary_source.source == WIKIVOYAGE_SOURCE
            and self.summary_source.status in ("live", "cached")
        ):
            raise ValueError("a summary's label is Wikivoyage, live or cached")
        return self


class SightsResult(BaseModel):
    """What the sights adapter returns for one place."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    place: str
    state: Literal["filled", "empty", "error"]
    sights: list[Sight]
    sources: list[SourceLabel]

    @model_validator(mode="after")
    def _check(self) -> Self:
        _checked_sources(self.sources, self.state, OSM_SOURCE, "sights")
        if self.state == "filled" and not self.sights:
            raise ValueError("a filled result needs at least one sight")
        if self.state != "filled" and self.sights:
            raise ValueError(f"a {self.state} result has no sights")
        return self


class EventPrice(Part):
    """A price range in the event's own currency, as the seller gives it. Never converted."""

    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    min: Annotated[Decimal, Field(ge=0)]
    max: Annotated[Decimal, Field(ge=0)] | None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.max is not None and self.min > self.max:
            raise ValueError("the lowest price is never above the highest")
        return self


class Event(Part):
    """One event from Ticketmaster (P6c). A value the seller does not give is None."""

    id: str
    name: str
    start_date: date
    start_time: time | None  # local time as given; None: not given
    venue: str | None
    position: GeoPoint | None
    url: HttpUrl
    price: EventPrice | None  # None: no price given, never 0
    category: str | None


class EventsResult(BaseModel):
    """What the events adapter returns for one place and date range (filled in P6c)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    state: Literal["filled", "empty", "error"]
    events: list[Event]
    sources: list[SourceLabel]

    @model_validator(mode="after")
    def _check(self) -> Self:
        _checked_sources(self.sources, self.state, TICKETMASTER_SOURCE, "events")
        if self.state == "filled" and not self.events:
            raise ValueError("a filled result needs at least one event")
        if self.state != "filled" and self.events:
            raise ValueError(f"a {self.state} result has no events")
        return self


class ExploreResult(BaseModel):
    """Everything Explore knows about one place for one date range."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    place: ExplorePlace
    date_from: date
    date_to: date
    dining: DiningResult
    sights: SightsResult
    events: EventsResult | None  # None: events are not offered (no key, or before P6c)
    # Set exactly when the place has no position: why every section is in its error state.
    unavailable_reason: str | None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.date_to < self.date_from:
            raise ValueError("date_to is never before date_from")
        if (self.unavailable_reason is not None) != (self.place.position is None):
            raise ValueError("unavailable_reason is set exactly when the place has no position")
        if self.place.position is None:
            sections = [self.dining.state, self.sights.state]
            if self.events is not None:
                sections.append(self.events.state)
            if any(state != "error" for state in sections):
                raise ValueError("a place with no position has every section in the error state")
        return self
