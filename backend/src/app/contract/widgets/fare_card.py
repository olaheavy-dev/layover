"""`fare_card`: one cached return fare for a route and month."""

from typing import Literal, Self

from pydantic import HttpUrl, model_validator

from app.contract.common import WidgetBase
from app.contract.widgets._parts import Fare, FlightRoute, YearMonth, check_position_source


class FareCard(WidgetBase):
    kind: Literal["fare_card"]
    origin: str
    destination: str
    month: YearMonth  # "2027-05"
    fare: Fare | None = None
    search_url: HttpUrl | None = None  # the plain Aviasales search link
    route: FlightRoute | None = None  # the two airports for the map arc; null draws no arc

    @model_validator(mode="after")
    def _route_names_its_source(self) -> Self:
        check_position_source(
            self.sources, "OurAirports", "airport positions", needed=self.route is not None
        )
        return self
