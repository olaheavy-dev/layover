"""What each kind of widget is to Layover, in one table: whether it only comes with the answer to
a question about a place, whether it can be pinned to a trip, and whether it counts as an answer
about a place in the evaluations.

A new kind of the contract's `Widget` union needs a row: `tests/test_widget_roles.py` fails
without one. It was three hand-written lists that each missed a newer kind (#503).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.contract.widgets import Widget
from app.contract.widgets.choices import Choices
from app.contract.widgets.passages import Passages

# Yes, no, or it depends on what the widget holds.
Rule = bool | Callable[[Widget], bool]


def _asks_which_place(widget: Widget) -> bool:
    return isinstance(widget, Choices) and any(o.place for o in widget.options or [])


def _asks_which_place_to_answer(widget: Widget) -> bool:
    """ "Which one do you mean?", not "Which should this trip be about?", which is planning's."""
    return isinstance(widget, Choices) and _asks_which_place(widget) and not widget.sets_place


def _shown(widget: Widget) -> bool:
    """A hidden `passages` card (the source had nothing) draws nothing."""
    return not (isinstance(widget, Passages) and widget.hidden)


@dataclass(frozen=True)
class Role:
    with_an_answer_only: Rule  # only comes with the answer to a question about a place
    pinnable: Rule  # may go to the trip's place (decision 0011, 0017)
    answers_in_evals: Rule  # counts as an answer about a place (INTENT-01)


_FACT = Role(with_an_answer_only=True, pinnable=True, answers_in_evals=True)
# A card of the trip's own, or of a later step.
_TRIP = Role(with_an_answer_only=False, pinnable=True, answers_in_evals=False)
# The chat's own questions and the trip's own sections: never facts about the place.
_CHAT = Role(with_an_answer_only=False, pinnable=False, answers_in_evals=False)

ROLES: dict[str, Role] = {
    "map": _FACT,
    "place_intro": _FACT,
    "climate_chart": _FACT,
    "sea_conditions": _FACT,
    "daylight": _FACT,
    "time_difference": _FACT,
    "public_holidays": _FACT,
    "money": _FACT,
    "advice_card": _FACT,
    "passages": Role(with_an_answer_only=True, pinnable=_shown, answers_in_evals=_shown),
    # Never pinned: it holds nothing to keep.
    "not_known": Role(with_an_answer_only=True, pinnable=False, answers_in_evals=True),
    # Web results stay in the chat (decision 0011, 0017).
    "web_results": Role(with_an_answer_only=True, pinnable=False, answers_in_evals=False),
    "choices": Role(
        with_an_answer_only=_asks_which_place_to_answer,
        pinnable=False,
        answers_in_evals=_asks_which_place,
    ),
    "place_offer": _CHAT,
    "brief_summary": _CHAT,
    "booking_approval": _CHAT,
    "unloadable": _CHAT,  # a card that failed to load has nothing to show
    "comparison_table": _TRIP,
    "fare_card": _TRIP,
    "fare_list": _TRIP,
    "transport_route": _TRIP,
    "hotel_list": _TRIP,
    "itinerary_day": _TRIP,
    "cost_estimate": _TRIP,
}


def _holds(rule: Rule, widget: Widget) -> bool:
    return rule if isinstance(rule, bool) else rule(widget)


def answers_a_question(widget: Widget) -> bool:
    """Whether a widget only comes with the answer to a question about a place."""
    return _holds(ROLES[widget.kind].with_an_answer_only, widget)


def can_be_pinned(widget: Widget) -> bool:
    """Whether a widget of this kind may be pinned. Its state and its place are checked apart."""
    return _holds(ROLES[widget.kind].pinnable, widget)


def counts_as_answer(widget: Widget) -> bool:
    """Whether the evaluations count a widget as an answer about a place."""
    return _holds(ROLES[widget.kind].answers_in_evals, widget)
