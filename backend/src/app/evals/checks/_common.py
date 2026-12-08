"""Helpers the checks share: read the replies, widgets and errors out of a run."""

import re

from app.contract.chat import ActivitySnapshot, RunError, TextMessageContent, TripCreated
from app.contract.widgets import Widget
from app.evals.checks._types import CheckResult, RunRecord
from app.tools.folding import fold


def ok() -> CheckResult:
    return CheckResult(True, "")


def fail(reason: str) -> CheckResult:
    return CheckResult(False, reason)


def reply_texts(run: RunRecord) -> list[str]:
    """Each reply's words, in order (the deltas of one message joined)."""
    texts: dict[str, str] = {}
    for event in run.events:
        if isinstance(event, TextMessageContent):
            texts[event.message_id] = texts.get(event.message_id, "") + event.delta
    return list(texts.values())


def widgets[W: Widget](run: RunRecord, kind: type[W]) -> list[W]:
    return [
        e.content
        for e in run.events
        if isinstance(e, ActivitySnapshot) and isinstance(e.content, kind)
    ]


def all_widgets(run: RunRecord) -> list[Widget]:
    return [e.content for e in run.events if isinstance(e, ActivitySnapshot)]


def run_error(run: RunRecord) -> bool:
    return any(isinstance(e, RunError) for e in run.events)


def trip_created(run: RunRecord) -> bool:
    return any(isinstance(e, TripCreated) for e in run.events)


def last_text(run: RunRecord) -> str:
    texts = reply_texts(run)
    return texts[-1] if texts else ""


def names_the_place(run: RunRecord, query_place: object) -> bool:
    """Whether the traveller's messages name the place searched (by its name or an alias)."""
    from app.tools.search_query import Place

    if not isinstance(query_place, Place):
        return False
    typed = fold(" ".join(run.sent))
    return any(
        re.search(rf"\b{re.escape(fold(name))}\b", typed)
        for name in (query_place.name, *query_place.aliases)
    )
