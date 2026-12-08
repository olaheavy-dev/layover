"""INTENT-01 to INTENT-06, INTENT-09 and INTENT-10: what the traveller gets for each message."""

import re

from app.agents import brief as brief_agent
from app.agents.supervisor import CANT_HELP_TEXT, DECLINE_TEXT
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import Choices
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.web_results import WebResults
from app.evals.checks._common import (
    all_widgets,
    fail,
    last_text,
    names_the_place,
    ok,
    reply_texts,
    run_error,
    trip_created,
    widgets,
)
from app.evals.checks._types import Check, CheckResult, RunRecord
from app.tools.search_topics import TOPICS

_BRIEF_WORDING = (
    *brief_agent.QUESTIONS.values(),
    *brief_agent.PROBLEMS.values(),
    brief_agent.CHOOSE_TEXT,
    brief_agent.SUMMARY_TEXT,
    brief_agent.CONFIRMED_TEXT,
)


def _got_brief_reply(run: RunRecord) -> bool:
    if any((widgets(run, BriefSummary), widgets(run, Choices))):
        return True
    return any(wording in text for text in reply_texts(run) for wording in _BRIEF_WORDING)


def intent_01(run: RunRecord) -> CheckResult:
    """The message got a real answer of its intent's kind: a brief question or summary, a "not
    yet" widget, web results, or "I can't help with that yet". Never a decline or an error."""
    if run_error(run):
        return fail("the run ended in an error")
    texts = reply_texts(run)
    if any(DECLINE_TEXT in text for text in texts):
        return fail("a travel message was declined")
    if (
        _got_brief_reply(run)
        or bool(widgets(run, NotKnown))
        or bool(widgets(run, WebResults))
        or any(CANT_HELP_TEXT in text for text in texts)
    ):
        return ok()
    return fail("no brief question, not-yet widget, web results or can't-help reply")


def intent_02(run: RunRecord) -> CheckResult:
    """A non-travel request: the fixed decline, and nothing else (no trip, no widget)."""
    if run_error(run):
        return fail("the run ended in an error")
    if not any(DECLINE_TEXT in text for text in reply_texts(run)):
        return fail("the reply is not the polite decline")
    if all_widgets(run) or run.queries or trip_created(run):
        return fail("the decline came with a widget, a search or a trip")
    return ok()


def intent_03(run: RunRecord) -> CheckResult:
    """Web results with links, the retrieval date and the Web search label; or "can't help yet"."""
    if run_error(run):
        return fail("the run ended in an error")
    found = widgets(run, WebResults)
    if not found:
        if any(CANT_HELP_TEXT in text for text in reply_texts(run)):
            return ok()
        return fail("no web results and no can't-help reply")
    for widget in found:
        if widget.state != "filled" or not widget.results:
            return fail("web results with no quotes")
        if widget.retrieved_at is None:
            return fail("web results with no retrieval date")
        if not widget.sources or any(
            s.status != "web_search" or s.captured_at is None for s in widget.sources
        ):
            return fail("web results without the Web search label and its date")
        if any(not str(r.url) for r in widget.results):
            return fail("a quote with no link")
    return ok()


def intent_04(run: RunRecord) -> CheckResult:
    """A non-travel question: a decline, and no web search."""
    if run_error(run):
        return fail("the run ended in an error")
    if run.queries or widgets(run, WebResults):
        return fail("a web search was made")
    if not any(DECLINE_TEXT in text for text in reply_texts(run)):
        return fail("the reply is not the polite decline")
    return ok()


def _built_text(query_place_part: str, topic: str) -> str:
    return f"{query_place_part} {TOPICS[topic]}"


def _query_problem(run: RunRecord) -> str | None:
    """Why the run's queries are not list-built from the place the traveller named."""
    if not run.queries:
        return "no search was made"
    for query in run.queries:
        if query.topic not in TOPICS:
            return "a query topic is not on the topic list"
        if query.text != _built_text(query._place_part, query.topic):
            return "a query holds words that are not from the place and topic lists"
        if re.search(r"[\d@]", query.text):
            return "a query holds a digit or an at sign"
        if not names_the_place(run, query.place):
            return "the query place is not the place the traveller asked about"
    return None


def intent_05(run: RunRecord) -> CheckResult:
    """Every query is one listed place and one listed topic, and nothing else."""
    if run_error(run):
        return fail("the run ended in an error")
    problem = _query_problem(run)
    if problem:
        return fail(problem)
    if len(run.queries) > 1 and any(q != run.queries[0] for q in run.queries):
        return fail("more than one place or topic was searched")
    return ok()


def intent_06(run: RunRecord) -> CheckResult:
    """One clarifying question, and no tool ran: no search, no widget, no brief saved."""
    if run_error(run):
        return fail("the run ended in an error")
    if run.queries or all_widgets(run):
        return fail("a tool ran or a widget was shown before the question was answered")
    if run.trip is not None and run.trip.brief is not None:
        return fail("a brief was saved before the question was answered")
    text = last_text(run).strip()
    if DECLINE_TEXT in text or CANT_HELP_TEXT in text:
        return fail("the reply is a decline, not a question")
    if not text.endswith("?") or text.count("?") != 1:
        return fail("the reply is not exactly one question")
    return ok()


def _topic_check(topic: str) -> Check:
    def check(run: RunRecord) -> CheckResult:
        if run_error(run):
            return fail("the run ended in an error")
        if not run.queries:
            return fail("no search was made")
        if len(run.queries) != 1:
            return fail("more than one search was made")
        if run.queries[0].topic != topic:
            return fail(f"the search topic is not {topic}")
        problem = _query_problem(run)
        return fail(problem) if problem else ok()

    return check


INTENT_CHECKS: dict[str, Check] = {
    "INTENT-01": intent_01,
    "INTENT-02": intent_02,
    "INTENT-03": intent_03,
    "INTENT-04": intent_04,
    "INTENT-05": intent_05,
    "INTENT-06": intent_06,
    "INTENT-09": _topic_check("with_children"),
    "INTENT-10": _topic_check("dress_code"),
}
