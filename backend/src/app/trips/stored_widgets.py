"""One stored widget, read as today's contract reads it (#267, #289).

Every read of a saved card goes through `read_stored_widget`: the trip route and the chat run. A
card saved under an older shape, of a kind that no longer exists, or not a card at all comes back
as `unloadable`, so one bad card never stops a trip from loading or a chat turn from running.
It lives here, not in `app/contract/widgets/`: that package's `__init__` builds the `Widget`
union, so a reader there would make an import cycle.
"""

from __future__ import annotations

import re
from typing import Any

import structlog
from pydantic import TypeAdapter, ValidationError

from app.contract.common import SourceLabel
from app.contract.widgets import Widget
from app.contract.widgets.unloadable import Unloadable
from app.contract.widgets.web_results import upgrade_stored_widget

log = structlog.get_logger()
_WIDGET: TypeAdapter[Widget] = TypeAdapter(Widget)

# A stored kind as the API may echo and log it: a short snake_case name, as every kind is. Anything
# else (not text, too long, odd characters) is logged and returned as "unknown".
_KIND_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")


def read_stored_widget(stored: Any) -> Widget:
    """One stored widget as today's contract reads it. A dict first gets the pre-0017 web results
    upgrade (it is idempotent, so the store's own upgrade stays). One that no longer validates, or
    that is not a dict at all, comes back as `unloadable`. Nothing is written back: the stored
    card stays as it was. The log line has the stored kind and the error's type only, never the
    trip's ID or any content."""
    try:
        return _WIDGET.validate_python(
            upgrade_stored_widget(stored) if isinstance(stored, dict) else stored
        )
    except ValidationError as error:
        kind = stored.get("kind") if isinstance(stored, dict) else None
        original_kind = kind if isinstance(kind, str) and _KIND_NAME.fullmatch(kind) else "unknown"
        log.warning(
            "stored_widget_unloadable", original_kind=original_kind, error=type(error).__name__
        )
        return Unloadable(
            kind="unloadable",
            state="error",
            original_kind=original_kind,
            sources=[SourceLabel(status="unavailable", source="Layover")],
        )
