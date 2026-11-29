"""`choices`: "which one?" with a few options, such as the airports of a city.

The options come from a dataset (in step 2, OurAirports), so a filled one carries a Cached source
label (decision 0011, rule 2). Nothing is searched until the traveller picks one.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.contract.common import WidgetBase
from app.contract.widgets._parts import Part


class ChoiceOption(Part):
    label: Annotated[str, Field(min_length=1)]  # shown, for example "London Heathrow (LHR)"
    value: Annotated[str, Field(min_length=1)]  # read back by Layover, for example "LHR"


class Choices(WidgetBase):
    kind: Literal["choices"]
    question: str | None = None
    options: Annotated[list[ChoiceOption], Field(min_length=2, max_length=8)] = Field(
        default_factory=list
    )
    chosen: str | None = None

    @model_validator(mode="after")
    def _check_options(self) -> Self:
        if self.state == "filled" and (not self.question or not self.options):
            raise ValueError("a filled choices widget needs its question and its options")
        values = [option.value for option in self.options]
        if len(values) != len(set(values)):
            raise ValueError("each option needs its own value")
        if self.chosen is not None and self.chosen not in values:
            raise ValueError("chosen must be the value of one of the options")
        return self
