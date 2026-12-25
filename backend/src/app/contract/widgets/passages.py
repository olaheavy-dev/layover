"""`passages`: text from travel advice or a guide, quoted word for word by code (step 3)."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import Field, HttpUrl, model_validator

from app.contract.common import Part
from app.contract.place import PlaceWidget

Text = Annotated[str, Field(min_length=1)]


class Passage(Part):
    id: Text
    licence: Text
    licence_url: HttpUrl
    heading: Text
    text: Text  # quoted, never rewritten
    url: HttpUrl
    source_name: Text
    updated_on: date
    group: Text | None = None  # the part of the page it is in, as the page names it
    open: bool = False  # shown at once; the rest open on request


class Passages(PlaceWidget):
    kind: Literal["passages"]
    place: str
    passages: list[Passage] = Field(default_factory=list)

    @model_validator(mode="after")
    def _filled_quotes_something(self) -> Self:
        if self.state == "filled" and not self.passages:
            raise ValueError("filled passages need at least one passage")
        return self
