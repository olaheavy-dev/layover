"""WIDGET-01, WIDGET-15, WIDGET-16 and WIDGET-21: one widget kind as the traveller received it."""

from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import Choices
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.web_results import WebResults
from app.evals.checks._common import fail, ok, reply_texts, run_error, widgets
from app.evals.checks._types import Check, CheckResult, RunRecord
from app.tools.airports import Choose, Found, find_departure, group_value

_REQUIRED = ("origin", "when", "nights", "adults", "budget", "feel")


def widget_01(run: RunRecord) -> CheckResult:
    """`brief_summary` states, from the brief's state table: only filled (it has no loading,
    empty, error or not-known state in a reply), with a brief state, the fields a summary shows,
    no outside source, and a confirmed brief that was first shown waiting."""
    if run_error(run):
        return fail("the run ended in an error")
    found = widgets(run, BriefSummary)
    if not found:
        return fail("no brief summary was shown")
    seen_waiting = False
    for widget in found:
        if widget.state != "filled":
            return fail("a brief summary in a state the table does not allow")
        if widget.brief_state is None:
            return fail("a brief summary with no brief state")
        if widget.sources:
            return fail("a brief summary with an outside source label")
        incomplete = any(getattr(widget, name) is None for name in _REQUIRED)
        if incomplete and widget.brief_state != "editing":
            return fail("a waiting or confirmed summary with a field missing")
        if widget.brief_state == "waiting":
            seen_waiting = True
        if widget.brief_state == "confirmed" and not seen_waiting:
            return fail("a brief confirmed without first waiting for the traveller")
    return ok()


def widget_15(run: RunRecord) -> CheckResult:
    """`web_results`: Web search label with the date, a link per result, never Add to trip."""
    if run_error(run):
        return fail("the run ended in an error")
    found = widgets(run, WebResults)
    if not found:
        return fail("no web results widget was shown")
    for widget in found:
        if widget.state != "filled" or not widget.results:
            return fail("web results with no results")
        if widget.retrieved_at is None:
            return fail("web results with no retrieval date")
        if not widget.sources or any(
            s.status != "web_search" or s.captured_at is None for s in widget.sources
        ):
            return fail("web results not labelled Web search with its date")
        if any(not str(r.url) for r in widget.results):
            return fail("a web result with no link")
        text = " ".join(
            [widget.question or "", *(f"{r.title} {r.quote}" for r in widget.results)]
        ).lower()
        if "add to trip" in text:
            return fail("web results offer Add to trip")
    if any("add to trip" in t.lower() for t in reply_texts(run)):
        return fail("the reply offers Add to trip")
    return ok()


def widget_16(run: RunRecord) -> CheckResult:
    """`not_known`: says what is missing, why, and what Layover can do instead."""
    if run_error(run):
        return fail("the run ended in an error")
    found = widgets(run, NotKnown)
    if not found:
        return fail("no not-known widget was shown")
    for widget in found:
        if not (widget.missing or "").strip():
            return fail("not-known widget does not say what is missing")
        if not (widget.reason or "").strip():
            return fail("not-known widget does not say why")
        if not (widget.instead or "").strip():
            return fail("not-known widget does not say what Layover can do instead")
    return ok()


def widget_21(run: RunRecord) -> CheckResult:
    """`choices`: every option is data-backed, a cited source label, nothing picked or searched."""
    if run_error(run):
        return fail("the run ended in an error")
    if run.queries:
        return fail("a search ran before a pick")
    found = widgets(run, Choices)
    if not found:
        return fail("no choices widget was shown")
    for widget in found:
        if widget.state != "filled":
            return fail("a choices widget that is not filled")
        if not widget.sources or any(s.status != "cached" for s in widget.sources):
            return fail("choices without a Cached source label")
        for option in widget.options or []:
            departure = option.departure
            if departure is None:
                return fail("an option with no departure behind it")
            if departure.kind == "city_group":
                try:
                    backed = group_value(departure) == option.value
                except ValueError:
                    backed = False
                if not backed:
                    return fail("an option is a group the cited data does not list")
                continue
            match = find_departure(departure.codes[0])
            backed = (isinstance(match, Found) and match.departure == departure) or (
                isinstance(match, Choose) and departure in match.options
            )
            if not backed:
                return fail("an option is an airport the cited data does not list")
        if widget.chosen is not None:
            return fail("an option was picked for the traveller")
    return ok()


WIDGET_CHECKS: dict[str, Check] = {
    "WIDGET-01": widget_01,
    "WIDGET-15": widget_15,
    "WIDGET-16": widget_16,
    "WIDGET-21": widget_21,
}
