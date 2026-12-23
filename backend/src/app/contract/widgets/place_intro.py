"""`place_intro`: a short introduction to the place."""

from typing import Annotated, Literal

from pydantic import Field, HttpUrl, StringConstraints

from app.contract.place import PlaceWidget
from app.contract.widgets._parts import Part

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PlacePhoto(Part):
    """A photo of the place with its credit and licence. Every field is required, so a photo never
    appears without who took it and the terms it is used under. `url` is a path on this site (the
    sample trip's photo is a file in the website's public folder)."""

    url: Annotated[str, StringConstraints(pattern=r"^/[^/\\]\S*$")]
    alt: Text
    credit: Text
    credit_url: HttpUrl
    licence: Text
    licence_url: HttpUrl


class PlaceIntro(PlaceWidget):
    kind: Literal["place_intro"]
    place: str
    hero_line: str | None = None
    paragraphs: list[str] = Field(default_factory=list)
    intro_source: Literal["wikivoyage", "wikipedia"] | None = None
    # Wikipedia is quoted because Wikivoyage has no page that matches the place. False when the
    # guide was found but not quoted, and then the card gives no reason.
    guide_unmatched: bool = False
    # Only the sample trip fills this until the photo source is chosen (#342).
    photo: PlacePhoto | None = None
