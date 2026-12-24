"""The facts route (`POST /v1/trips/{trip_id}/facts`): its request body and streamed events."""

from typing import Annotated, Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.contract.place import PlaceWidget
from app.contract.widgets import Widget

FactKind = Literal[
    "map",
    "place_intro",
    "climate_chart",
    "sea_conditions",
    "daylight",
    "time_difference",
    "public_holidays",
    "money",
    "advice_card",
]
# The facts that need the traveller's month (spec 6b.5). Their stored `params` start with the month
# key, so a new month leaves the old answer out.
DATED_KINDS: frozenset[FactKind] = frozenset(
    {"climate_chart", "sea_conditions", "daylight", "time_difference", "public_holidays"}
)


def params_month(params: str) -> str:
    """The month key of a dated fact's stored params. The releases of the data a fact was
    calculated from may follow it, after a space."""
    return params.partition(" ")[0]


class _Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    place_id: Annotated[str, Field(min_length=1)]


class FactsStart(_Event):
    """The cards to expect. Never `sea_conditions`: Layover learns that a place is by the sea only
    when the source answers."""

    type: Literal["start"]
    # The trip's month this run is for (`app.brief.travel_time.month_key`), so the page can refuse
    # cards for another month. Always sent; null when no month can be read.
    month_key: str | None
    kinds: list[FactKind]

    @field_validator("kinds")
    @classmethod
    def _no_sea_card(cls, kinds: list[FactKind]) -> list[FactKind]:
        if "sea_conditions" in kinds:
            raise ValueError("the sea card is never promised: it may not apply to the place")
        return kinds


class FactReady(_Event):
    type: Literal["fact"]
    widget: Widget

    @model_validator(mode="after")
    def _is_a_fact_card(self) -> Self:
        if self.widget.kind not in get_args(FactKind):
            raise ValueError(f"{self.widget.kind} is not a fact card")
        about = self.widget.about if isinstance(self.widget, PlaceWidget) else None
        if about is None or about.id != self.place_id:
            raise ValueError("a fact card must say it is about the event's place")
        return self


class FactAbsent(_Event):
    """This fact does not apply to this place (no sea, or a UK place's time difference)."""

    type: Literal["absent"]
    kind: FactKind


class FactsDone(_Event):
    type: Literal["done"]


FactEvent = Annotated[FactsStart | FactReady | FactAbsent | FactsDone, Field(discriminator="type")]


class FactsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    retry: FactKind | None = None
