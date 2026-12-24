"""`not_known`: Layover says what it does not know. What is missing goes in `missing`."""

from typing import Literal, Self

from pydantic import HttpUrl, field_validator, model_validator

from app.contract.common import WidgetBase
from app.contract.place import PlaceRef

TRAVEL_ADVICE = "https://www.gov.uk/foreign-travel-advice"


class NotKnown(WidgetBase):
    kind: Literal["not_known"]
    reason: str | None = None  # why no source has it
    instead: str | None = None  # what Layover can do instead
    link: HttpUrl | None = None  # only the official travel advice
    # The one place the question was about, so that what is said next is still about it. Not a
    # `PlaceWidget`: the card states no fact, so it is never a fact card.
    about: PlaceRef | None = None

    @field_validator("link")
    @classmethod
    def _is_the_travel_advice_page(cls, url: HttpUrl | None) -> HttpUrl | None:
        if url is not None and str(url) != TRAVEL_ADVICE:
            raise ValueError(f"a not_known link is {TRAVEL_ADVICE}")
        return url

    @model_validator(mode="after")
    def _always_not_known(self) -> Self:
        if self.state != "not_known":
            raise ValueError("a not_known widget is always in the not_known state")
        return self
