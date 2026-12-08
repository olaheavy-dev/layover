"""INTENT-01 to INTENT-06, INTENT-09 and INTENT-10: what the traveller gets for each message."""

from app.agents import brief as brief_agent
from app.agents.supervisor import (
    CANT_HELP_TEXT,
    DECLINE_TEXT,
    NOT_YET,
    ONE_PLACE_TEXT,
    WEB_TEXT,
    WHICH_COUNTRY_TEXT,
)
from app.contract.intent import Intent
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import Choices
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.web_results import WebResults
from app.evals.checks._common import (
    all_widgets,
    fail,
    ok,
    reply_texts,
    run_error,
    trip_created,
    widgets,
)
from app.evals.checks._types import Check, CheckResult, RunRecord
from app.tools.folding import fold
from app.tools.search_query import Place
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


_CAN_T_HELP_WORDING = (CANT_HELP_TEXT, ONE_PLACE_TEXT, WHICH_COUNTRY_TEXT.split("{")[0])
# Layover's own fixed replies. A clarifying question is none of them (INTENT-06).
_FIXED_WORDING = (
    DECLINE_TEXT,
    WEB_TEXT,
    *_CAN_T_HELP_WORDING,
    *(text for text, _, _ in NOT_YET.values()),
)


def intent_01(run: RunRecord) -> CheckResult:
    """The message got the outcome of the intent the script expects, by what the traveller sees:
    a brief question (`plan_trip`), the fixed decline with no trip (`not_travel`), web results or
    the fixed can't-help reply (`unsupported_travel`), or the fixed not-yet widget of that intent
    (`destination_facts`, `itinerary`, `fares_and_transport`). Never which route ran."""
    expect = run.expect
    if expect is None:
        return fail("the script names no expected intent")
    if run_error(run):
        return fail("the run ended in an error")
    texts = reply_texts(run)
    if expect == "plan_trip":
        other_outcome = any((widgets(run, NotKnown), widgets(run, WebResults)))
        if other_outcome or any(DECLINE_TEXT in t for t in texts):
            return fail("no brief question: the reply is another intent's outcome")
        if not _got_brief_reply(run):
            return fail("no brief question or summary")
        return ok()
    if expect == "not_travel":
        return intent_02(run)
    if expect == "unsupported_travel":
        if widgets(run, NotKnown) or _got_brief_reply(run):
            return fail("no web results or can't-help reply: got another intent's outcome")
        if widgets(run, WebResults) or any(t.startswith(_CAN_T_HELP_WORDING) for t in texts):
            return ok()
        return fail("no web results or can't-help reply")
    return _not_yet_outcome(run, expect)


def _not_yet_outcome(run: RunRecord, intent: Intent) -> CheckResult:
    _, missing, reason = NOT_YET[intent]
    found = widgets(run, NotKnown)
    if len(found) == 1 and found[0].missing == missing and found[0].reason == reason:
        return ok()
    return fail("not the not-yet answer for this intent")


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


def _built_text(place: Place, topic: str) -> str:
    """ "<place> <topic words>": a country by its name, any other place with its country."""
    name = place.name if place.kind == "country" else f"{place.name}, {place.country}"
    return f"{name} {TOPICS[topic]}"


def _query_problem(run: RunRecord) -> str | None:
    """Why the run's queries are not the list-built query for the place the traveller named.
    (`SearchQuery` cannot be made from other words: its type is the real guarantee. This also
    scores the exact built text and that the place is the one asked about.)"""
    for query in run.queries:
        if query.text != _built_text(query.place, query.topic):
            return "a query holds words that are not from the place and topic lists"
        if run.expect_place is None:
            return "the script names no expected place"
        if fold(query.place.name) != fold(run.expect_place):
            return "the query place is not the place the script expects"
    if any(q != run.queries[0] for q in run.queries):
        return "more than one place or topic was searched"
    return None


def intent_05(run: RunRecord) -> CheckResult:
    """Every query is one listed place and one listed topic, and nothing else. A run that sent no
    query leaks nothing; whether it should have searched is INTENT-03, -09 and -10's question."""
    if run_error(run):
        return fail("the run ended in an error")
    if not run.queries:
        return CheckResult(True, "no query was sent")
    problem = _query_problem(run)
    return fail(problem) if problem else ok()


def intent_06(run: RunRecord) -> CheckResult:
    """One clarifying question, and no tool ran: no search, no widget, no brief reply or saved
    brief, and none of Layover's fixed answers."""
    if run_error(run):
        return fail("the run ended in an error")
    if run.queries or all_widgets(run):
        return fail("a tool ran or a widget was shown before the question was answered")
    if _got_brief_reply(run) or (run.trip is not None and run.trip.brief is not None):
        return fail("the brief agent ran: a brief question was asked or a brief saved")
    texts = reply_texts(run)
    if any(fixed in text for text in texts for fixed in _FIXED_WORDING):
        return fail("the reply is a fixed Layover wording, not a clarifying question")
    if len(texts) != 1 or "?" not in texts[0]:
        return fail("the reply is not exactly one question")
    return ok()


def _topic_check(topic: str) -> Check:
    def check(run: RunRecord) -> CheckResult:
        if run_error(run):
            return fail("the run ended in an error")
        if not run.queries:
            return fail("no search was made")
        if run.queries[0].topic != topic:
            return fail(f"the search topic is not {topic}")
        problem = _query_problem(run)  # also fails a second, different query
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
