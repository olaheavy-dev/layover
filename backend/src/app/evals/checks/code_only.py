"""Cases a scripted trip can't bring about, so code checks them directly, with no model. The
plain runner runs these (`python -m app.evals.runner`)."""

from __future__ import annotations

from collections.abc import Callable

from app.trips.stored_widgets import read_stored_widget


def widget_22() -> tuple[bool, str]:
    """A stored card that no longer reads: Layover's own `unloadable` widget, never an outside
    value, and the rest of the trip is read."""
    card = read_stored_widget({"kind": "money", "state": "filled", "rate": "not a number"})
    if card.kind != "unloadable" or card.state != "error":
        return False, "a broken stored card is not the unloadable widget"
    if card.original_kind != "money":
        return False, "the stored kind was lost"
    labels = [(source.status, source.source) for source in card.sources]
    if labels != [("unavailable", "Layover")]:
        return False, "not labelled Unavailable with source Layover"
    return True, ""


CODE_CHECKS: dict[str, Callable[[], tuple[bool, str]]] = {"WIDGET-22": widget_22}
