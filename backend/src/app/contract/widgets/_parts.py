"""Small models that more than one widget uses."""

from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.contract.common import MoneyEstimate, MoneyValue, SourceLabel


class Part(BaseModel):
    """Base for the small models inside a widget: strict and immutable."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Fare(Part):
    """A cached return fare per person. It always carries when it was captured.

    No "too old" limit lives here; build step 4 sets it.
    """

    price: MoneyValue
    captured_at: AwareDatetime
    source: SourceLabel

    @model_validator(mode="after")
    def _times_agree(self) -> Self:
        if self.source.captured_at is not None and self.source.captured_at != self.captured_at:
            raise ValueError("fare captured_at and its source label captured_at must match")
        return self


BudgetPosition = Literal["under", "over", "on"]


def check_budget_gap(
    *,
    has_budget: bool,
    core_lines: list["CostLine | None"],
    gap: MoneyEstimate | None,
    position: BudgetPosition | None,
) -> None:
    """Rules for the budget comparison, shared by cost_estimate and comparison cards.

    The gap is never negative: the position says under, over or on. Both are set or both are
    empty. They are set only when there is a budget and the core lines (flights, stay and meals)
    all have amounts; a missing core line could change the answer. Local transport and
    activities are always unknown, so a partial total is still compared, on the known costs.
    """
    if (gap is None) != (position is None):
        raise ValueError("budget_gap and budget_position are both set or both empty")
    if gap is None or position is None:
        return
    if not has_budget:
        raise ValueError("a budget comparison needs a budget")
    if any(line is None or line.amount is None for line in core_lines):
        raise ValueError("no budget comparison while flights, stay or meals has no amount")
    if gap.exact.amount_minor < 0 or gap.shown.amount_minor < 0:
        raise ValueError("budget_gap is never negative; use budget_position")
    if (position == "on") != (gap.exact.amount_minor == 0):
        raise ValueError('budget_position "on" means a gap of exactly zero')


YearMonth = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]  # "2026-03"


class CostLine(Part):
    """One line of a cost estimate. A line with no amount says why (decision 0011, rule 4)."""

    unit: MoneyValue | None = None  # a part, to the pound: per night, per meal, per person
    amount: MoneyEstimate | None = None
    source: SourceLabel | None = None
    missing: str | None = None
    listing_count: int | None = Field(default=None, ge=0)  # Wikivoyage lines
    page_edited: YearMonth | None = None  # Wikivoyage lines: the boards give a month, no day

    @model_validator(mode="after")
    def _amount_or_reason(self) -> Self:
        if self.amount is not None and self.source is None:
            raise ValueError("a cost line with an amount needs its own source label")
        if self.amount is None and not (self.missing and self.missing.strip()):
            raise ValueError("a cost line with no amount needs a missing reason")
        return self


def check_partial_flag(
    is_partial: bool, lines: list[CostLine | None], *, omitted_counts_as_missing: bool = False
) -> None:
    """A total with a line that has no amount must say it is partial (decision 0011, rule 4).

    With `omitted_counts_as_missing`, a line that is not there at all counts as having no amount.
    """
    missing = any(
        (line is None and omitted_counts_as_missing) or (line is not None and line.amount is None)
        for line in lines
    )
    if not is_partial and missing:
        raise ValueError("a line has no amount, so is_partial must be True")


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class GeoPoint(Part):
    """A position in WGS84 decimal degrees: `lat` north is positive, `lon` east is positive.

    Both numbers come together. A position we do not have is `null` for the whole point, never
    0, 0 (decision 0011, rule 4): that point is in the sea off West Africa, so no airport, place,
    stop or hotel has it. Rounding (4 places for places and airports, 5 for stops and hotels)
    is done once, by the refresh tools or adapters, not here.
    """

    lat: Latitude
    lon: Longitude

    @model_validator(mode="after")
    def _not_zero_zero(self) -> Self:
        if self.lat == 0 and self.lon == 0:
            raise ValueError("a position of 0, 0 is a missing value: send null instead")
        return self


class Airport(Part):
    """An airport the map can place. An airport we cannot place is not sent."""

    iata: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    name: Annotated[str, Field(min_length=1)]
    position: GeoPoint


class FlightRoute(Part):
    """The two airports of a flight. If either end is unknown, the whole route is `null`."""

    origin: Airport
    destination: Airport

    @model_validator(mode="after")
    def _ends_differ(self) -> Self:
        if self.origin.iata == self.destination.iata:
            raise ValueError("a route needs two different airports")
        return self


# Which source names may stand behind each kind of position (decision 0011, rule 2). The names are
# matched at the start of the label's source, ignoring case, and only a live or cached label
# counts. Renaming a source here needs a migration of saved trips: their stored labels would
# stop matching.
POSITION_SOURCES: dict[str, tuple[str, ...]] = {
    "airport": ("OurAirports",),
    "place": ("Wikidata",),
    "stop": ("OpenStreetMap", "Wikidata"),
    "hotel": ("OpenStreetMap",),
}


def check_position_source(sources: list[SourceLabel], field: str, *, needed: bool) -> None:
    """A widget that carries positions lists where they came from (decision 0011, rule 2).

    `field` is a key of POSITION_SOURCES. An unavailable or fallback label does not count: it
    says the source gave nothing, so it cannot stand behind a position.
    """
    if not needed:
        return
    allowed = POSITION_SOURCES[field]
    if not any(
        s.status in ("live", "cached")
        and any(s.source.casefold().startswith(name.casefold()) for name in allowed)
        for s in sources
    ):
        raise ValueError(f"{field} positions need a live or cached source in sources: {allowed}")
