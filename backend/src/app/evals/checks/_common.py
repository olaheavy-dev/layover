"""Helpers the checks share: read the replies, widgets and errors out of a run."""

from app.contract.chat import ActivitySnapshot, RunError, TextMessageContent, TripCreated
from app.contract.widgets import Widget
from app.contract.widgets.web_results import WebResults
from app.evals.checks._types import CheckResult, RunRecord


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


def web_results_problem(widget: WebResults) -> str | None:
    """Why a web results widget breaks the label rules (decision 0017), or None: filled with
    quotes, the retrieval date, and a Web search label with its date on every source. (A link per
    result is the contract's `HttpUrl`, which cannot be empty, so it is not checked here.)"""
    if widget.state != "filled" or not widget.results:
        return "web results with no quotes"
    if widget.retrieved_at is None:
        return "web results with no retrieval date"
    if not widget.sources or any(
        s.status != "web_search" or s.captured_at is None for s in widget.sources
    ):
        return "web results without the Web search label and its date"
    return None
