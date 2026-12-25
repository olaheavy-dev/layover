"""`choices`: "which one?" with a few options, such as the airports of a city.

Every option comes from cited data: an airport, or a group from a cited source (chosen with the
owner when the airports data file is built, build step 2), never one typed by hand. A filled
widget carries a Cached source label (decision 0011, rule 2). Nothing is searched until the
traveller picks one.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import Field, HttpUrl, field_validator, model_validator

from app.contract.common import WidgetBase
from app.contract.intent import Departure
from app.contract.place import TRIP_PLACE_KINDS, TripPlace
from app.contract.widgets._parts import Part
from app.contract.widgets.not_known import TRAVEL_ADVICE

_IATA = re.compile(r"[A-Z]{3}")
NOT_YET = "Not yet"
# The widget holds 8 options at most: 7 places and "Not yet".
MAX_PLACES = 7


class ChoiceOption(Part):
    label: Annotated[str, Field(min_length=1)]  # shown, for example "London Heathrow (LHR)"
    value: Annotated[str, Field(min_length=1)]  # the stable key Layover reads back
    # For a departure question: the departure this option stands for (owner, 29 Nov 2026).
    departure: Departure | None = None
    # For a place question: the place this option stands for.
    place: TripPlace | None = None


class Choices(WidgetBase):
    kind: Literal["choices"]
    question: str | None = None
    options: Annotated[list[ChoiceOption], Field(min_length=2, max_length=8)] | None = None
    chosen: str | None = None
    # True when a pick is also the yes: it sets the trip's place (step 3, spec 6a.2).
    sets_place: bool = False
    # The topic ID of the web search waiting on this place question: a pick then searches.
    search_topic: str | None = None
    # For an entry or safety question: the official travel advice, while the place is unknown.
    link: HttpUrl | None = None

    @field_validator("link")
    @classmethod
    def _is_the_travel_advice_page(cls, url: HttpUrl | None) -> HttpUrl | None:
        if url is not None and str(url) != TRAVEL_ADVICE:
            raise ValueError(f"a choices link is {TRAVEL_ADVICE}")
        return url

    @model_validator(mode="after")
    def _check_options(self) -> Self:
        # docs/design/brief.md: only these two states apply (a pick is `chosen`, not a state).
        if self.state not in ("filled", "loading"):
            raise ValueError("a choices widget is either filled or loading")
        options = self.options or []
        if self.state == "filled" and (not self.question or not options):
            raise ValueError("a filled choices widget needs its question and its options")
        values = [option.value for option in options]
        if len(values) != len(set(values)):
            raise ValueError("each option needs its own value")
        if self.chosen is not None and self.chosen not in values:
            raise ValueError("chosen must be the value of one of the options")
        labels = [option.label for option in options]
        if len(labels) != len(set(labels)):
            raise ValueError("each option needs its own label")
        if options:
            self._check_places(options)
        with_departure = [option.departure is not None for option in options]
        if any(with_departure) and not all(with_departure):
            raise ValueError("either every option carries a departure or none does")
        for option in options:
            departure = option.departure
            if departure is None:
                continue
            if departure.kind == "airport" and option.value != departure.codes[0]:
                raise ValueError("an airport option's value is its airport code")
            if departure.kind == "city_group" and _IATA.fullmatch(option.value):
                raise ValueError("a group option's value is a key, not an airport code")
        return self

    def _check_places(self, options: list[ChoiceOption]) -> None:
        places = [option.place for option in options if option.place is not None]
        without = [option.label for option in options if option.place is None]
        if not self.sets_place:
            if places and without:
                raise ValueError("either every option carries a place or none does")
            return
        if without != [NOT_YET]:
            raise ValueError(
                f'a pick that sets the place needs one option without a place: "{NOT_YET}"'
            )
        if len(places) > MAX_PLACES:
            raise ValueError(f"at most {MAX_PLACES} places")
        if any(place.kind not in TRIP_PLACE_KINDS for place in places):
            raise ValueError("only a town or an island can be a trip's place")
