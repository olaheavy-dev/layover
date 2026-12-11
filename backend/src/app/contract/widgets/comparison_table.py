"""`comparison_table`: the places side by side."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.contract.common import MoneyEstimate, SourceLabel, WidgetBase
from app.contract.widgets._parts import (
    BudgetPosition,
    CostLine,
    Fare,
    FlightRoute,
    GeoPoint,
    Part,
    check_budget_gap,
    check_partial_flag,
    check_position_source,
)


class Weather(Part):
    """Typical weather for the trip month, with its own label (sample-data.md)."""

    high_c: float | None = None
    low_c: float | None = None
    rainy_days: int | None = Field(default=None, ge=0)
    averages_period: str  # "1991-2020"
    source: SourceLabel


class PlaceCard(Part):
    place: str
    card_state: Literal["loading", "ready", "failed", "swapped"]
    fare: Fare | None = None
    flights: CostLine | None = None
    stay: CostLine | None = None
    meals: CostLine | None = None
    known_costs: CostLine | None = None
    is_partial: bool = True  # a card has no local transport or activities lines: always partial
    budget_gap: MoneyEstimate | None = None  # how far from the budget; never negative
    budget_position: BudgetPosition | None = None
    weather: Weather | None = None
    route: FlightRoute | None = None  # the arc for this place; null draws no arc
    position: GeoPoint | None = None  # the pin for this place; null means "Not on the map"

    @model_validator(mode="after")
    def _partial_and_budget(self) -> Self:
        check_partial_flag(self.is_partial, [self.flights, self.stay, self.meals, self.known_costs])
        if self.known_costs is not None and not self.is_partial:
            raise ValueError("a card has no local transport or activities, so is_partial is True")
        check_budget_gap(
            has_budget=True,  # the brief holds the budget; the card only holds the gap
            core_lines=[self.flights, self.stay, self.meals],
            gap=self.budget_gap,
            position=self.budget_position,
        )
        return self


class ComparisonTable(WidgetBase):
    kind: Literal["comparison_table"]
    cards: list[PlaceCard] = Field(default_factory=list)
    chosen_place: str | None = None
    rules_out: str | None = None  # empty state: the part of the brief that rules places out

    @model_validator(mode="after")
    def _positions_name_their_sources(self) -> Self:
        check_position_source(
            self.sources,
            "OurAirports",
            "airport positions",
            needed=any(c.route is not None for c in self.cards),
        )
        check_position_source(
            self.sources,
            "Wikidata",
            "place positions",
            needed=any(c.position is not None for c in self.cards),
        )
        return self
