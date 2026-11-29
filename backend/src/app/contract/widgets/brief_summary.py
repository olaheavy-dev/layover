"""`brief_summary`: the traveller's brief as chips."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.contract.common import MoneyValue, WidgetBase


class BriefSummary(WidgetBase):
    kind: Literal["brief_summary"]
    trip_name: str | None = None
    origin: str | None = None  # for example "Manchester (MAN)"
    when: str | None = None  # the traveller's words, for example "May 2027"
    nights: int | None = Field(default=None, ge=1)
    adults: int | None = Field(default=None, ge=1)
    children: int | None = Field(default=None, ge=0)  # their ages wait until booking needs them
    budget: MoneyValue | None = None
    feel: str | None = None
    brief_state: Literal["waiting", "editing", "confirmed"] | None = None

    @model_validator(mode="after")
    def _filled_has_a_state(self) -> Self:
        if self.state == "filled" and self.brief_state is None:
            raise ValueError("a filled brief needs brief_state")
        return self
