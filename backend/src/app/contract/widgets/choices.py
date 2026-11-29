"""`choices`: "which one?" with a few options, such as the airports of a city.

Every option comes from cited data: an airport, or a group from a cited source (chosen with the
owner when the airports data file is built, build step 2), never one typed by hand. A filled
widget carries a Cached source label (decision 0011, rule 2). Nothing is searched until the
traveller picks one.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.contract.common import WidgetBase
from app.contract.intent import Departure
from app.contract.widgets._parts import Part

_IATA = re.compile(r"[A-Z]{3}")


class ChoiceOption(Part):
    label: Annotated[str, Field(min_length=1)]  # shown, for example "London Heathrow (LHR)"
    value: Annotated[str, Field(min_length=1)]  # the stable key Layover reads back
    # For a departure question: the departure this option stands for (owner, 29 Nov 2026).
    departure: Departure | None = None


class Choices(WidgetBase):
    kind: Literal["choices"]
    question: str | None = None
    options: Annotated[list[ChoiceOption], Field(min_length=2, max_length=8)] | None = None
    chosen: str | None = None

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
