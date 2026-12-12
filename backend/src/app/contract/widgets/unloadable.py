"""`unloadable`: Layover's stand-in for one stored card that no longer loads (#267).

A card saved under an older shape, or of a kind that no longer exists, fails the contract when a
saved trip is read. The trip route returns this in its place, so the rest of the trip loads. It is
made on reading and never saved. `original_kind` is plain text because the stored kind may be one
the contract no longer knows.
"""

from typing import Literal, Self

from pydantic import model_validator

from app.contract.common import WidgetBase


class Unloadable(WidgetBase):
    kind: Literal["unloadable"]
    original_kind: str

    @model_validator(mode="after")
    def _layover_could_not_show_it(self) -> Self:
        # Layover itself failed to show the card: no outside value is shown, so the one label is
        # Unavailable, from Layover.
        if self.state != "error":
            raise ValueError("an unloadable widget is always in the error state")
        if [(s.status, s.source) for s in self.sources] != [("unavailable", "Layover")]:
            raise ValueError("an unloadable widget has one label: Unavailable, from Layover")
        return self
