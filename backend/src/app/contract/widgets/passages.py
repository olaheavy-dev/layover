"""`passages`: text from travel advice or a guide, quoted word for word by code (step 3)."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import Field, HttpUrl, field_validator, model_validator

from app.contract.common import Part
from app.contract.place import PlaceWidget
from app.contract.widgets.not_known import TRAVEL_ADVICE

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
    # A guide passage that warns about crime or safety, so GOV.UK's advice is linked under it.
    crime_warning: bool = False


class AdviceLink(Part):
    """GOV.UK's travel advice, linked under a quoted safety warning. `country` is the one the
    linked page is about; None on the general page, for a place with no page of its own."""

    country: Text | None = None
    url: HttpUrl

    @field_validator("url")
    @classmethod
    def _is_travel_advice(cls, url: HttpUrl) -> HttpUrl:
        if str(url) != TRAVEL_ADVICE and not str(url).startswith(f"{TRAVEL_ADVICE}/"):
            raise ValueError(f"an advice link is {TRAVEL_ADVICE} or a page under it")
        return url


class Passages(PlaceWidget):
    kind: Literal["passages"]
    place: str
    passages: list[Passage] = Field(default_factory=list)
    title: Text | None = None  # the card's heading; a card saved without one shows the place
    # Nothing is quoted and the reply's words say why, so no card is drawn. It is kept for its
    # source and its place.
    hidden: bool = False
    advice_link: AdviceLink | None = None

    @model_validator(mode="after")
    def _filled_quotes_something(self) -> Self:
        if self.state == "filled" and not self.passages:
            raise ValueError("filled passages need at least one passage")
        if self.hidden and self.passages:
            raise ValueError("a hidden card quotes nothing")
        return self
