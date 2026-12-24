"""The question Layover asks when the model is not sure what the traveller wants (`INTENT-06`).

Code writes it (owner, 24 Dec 2026: "Layover's own question"): the model only says that it is
not sure, so no word it writes reaches the traveller. A place is named only when it is on
Layover's list, by the list's own name.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.contract.widgets.choices import MAX_PLACES
from app.tools.place_match import PlaceAsk, listed_name

OPEN_QUESTION = "What would you like Layover to help with?"
ONE_PLACE_QUESTION = "Do you want to plan a trip to {name}, or ask a question about it?"
PLACES_QUESTION = "Do you want to plan a trip to {names}, or ask a question about one of them?"


def clarifying_question(asks: Sequence[PlaceAsk]) -> str:
    """The question for the places the message names, in the order it names them. With none on
    the list, or more than one question holds, it names none."""
    names = list(dict.fromkeys(name for ask in asks if (name := listed_name(ask))))
    if not names or len(names) > MAX_PLACES:
        return OPEN_QUESTION
    if len(names) == 1:
        return ONE_PLACE_QUESTION.format(name=names[0])
    return PLACES_QUESTION.format(names=f"{', '.join(names[:-1])} or {names[-1]}")
