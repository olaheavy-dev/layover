"""`place_offer`: "Plan this trip around Lisbon?", with a yes and a no. Layover's own question."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.contract.common import WidgetBase
from app.contract.place import TRIP_PLACE_KINDS, TripPlace

Text = Annotated[str, Field(min_length=1)]


class PlaceOffer(WidgetBase):
    kind: Literal["place_offer"]
    place: TripPlace | None = None
    replaces: Text | None = None  # the name of the trip's place now, when this is a swap
    question: Text | None = None
    yes_label: Text | None = None
    no_label: Text | None = None

    @model_validator(mode="after")
    def _check_offer(self) -> Self:
        if self.state not in ("filled", "loading"):
            raise ValueError("a place offer is either filled or loading")
        parts = (self.place, self.question, self.yes_label, self.no_label)
        if self.state == "filled" and any(part is None for part in parts):
            raise ValueError("a filled place offer needs its place, question and both labels")
        if self.place is not None and self.place.kind not in TRIP_PLACE_KINDS:
            raise ValueError("only a town or an island can be a trip's place")
        return self
