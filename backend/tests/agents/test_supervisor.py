"""The supervisor's graph with a scripted team: no model (build plan 2, Task 11).

The classifier and the brief agent's reading are replaced by fixed answers, so these tests check
the routing and the replies, not the model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

import pytest

from app.agents.classifier import TurnSummary
from app.agents.supervisor import (
    CANT_HELP_TEXT,
    DECLINE_TEXT,
    REFUSED_TEXT,
    WEB_TEXT,
    Reply,
    Route,
    Supervisor,
    Team,
    Turn,
    WebSearchFailed,
)
from app.brief.state import BriefState, Extracted
from app.contract.common import SourceLabel
from app.contract.intent import Intent, IntentResult
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.web_results import WebResult, WebResults
from app.tools.airports import Choose, find_departure
from app.tools.query_check import SearchRefused, bound_trip

pytestmark = pytest.mark.anyio


@dataclass
class Script:
    """A team that answers from a script and remembers what it was asked."""

    result: IntentResult
    extracted: Extracted = field(default_factory=Extracted)
    classified: list[str] = field(default_factory=list)
    extracts: list[str] = field(default_factory=list)

    def team(self) -> Team:
        async def classify(text: str, history: Sequence[TurnSummary]) -> IntentResult:
            self.classified.append(text)
            return self.result

        async def extract(text: str, state: BriefState, last: str | None) -> Extracted:
            self.extracts.append(text)
            return self.extracted

        return Team(classify=classify, extract=extract)


def sure(intent: Intent) -> IntentResult:
    return IntentResult(intent=intent, confident=True)


async def run(
    script: Script, text: str, brief: BriefState | None = None
) -> tuple[Reply, list[str], list[Route]]:
    routes: list[Route] = []

    async def routed(route: Route) -> None:
        routes.append(route)

    steps: list[str] = []
    reply: Reply | None = None
    async for event in Supervisor(script.team()).run(
        Turn(text, [], brief or BriefState(), routed=routed)
    ):
        if event.kind == "started":
            steps.append(event.step_id)
        elif event.kind == "output":
            reply = event.value
    assert reply is not None
    return reply, steps, routes


async def test_not_travel_is_declined_without_a_tool() -> None:
    """INTENT-02 and INTENT-04: a polite decline, and the brief agent (a tool user) never runs."""
    script = Script(sure("not_travel"))
    reply, steps, routes = await run(script, "Should I buy shares?")
    assert reply.text == DECLINE_TEXT
    assert steps == ["classify", "decline"]
    assert routes == ["decline"]
    assert script.extracts == []


@pytest.mark.parametrize("intent", ["destination_facts", "itinerary", "fares_and_transport"])
async def test_later_routes_say_not_yet_with_not_known(intent: Intent) -> None:
    """Owner, 29 Nov 2026: "Honest 'not yet'". WIDGET-16: what is missing, why, and instead."""
    reply, steps, _ = await run(Script(sure(intent)), "a question")
    assert steps == ["classify", "not_yet"]
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert widget.missing
    assert widget.reason
    assert widget.instead


async def test_unsure_message_asks_one_question_and_runs_no_tool() -> None:
    """INTENT-06."""
    script = Script(IntentResult(intent=None, confident=False, clarifying_question="Which one?"))
    reply, steps, _ = await run(script, "Lisbon or Porto?")
    assert reply.text == "Which one?"
    assert reply.widgets == []
    assert steps == ["classify", "clarify"]
    assert script.extracts == []


async def test_plan_trip_starts_the_brief() -> None:
    script = Script(sure("plan_trip"), Extracted(when="May"))
    reply, steps, routes = await run(script, "A trip in May")
    assert steps == ["classify", "brief"]
    assert routes == ["brief"]
    assert reply.brief is not None
    assert reply.brief.when == "May"
    assert reply.text == "Which UK airport would you fly from?"


async def test_a_typed_pick_skips_the_models() -> None:
    """BRIEF-04: "Gatwick" answers the "which one?" question with no model call."""
    london = find_departure("London")
    assert isinstance(london, Choose)
    script = Script(sure("not_travel"))
    pending = BriefState(pending_choices=tuple(london.options))
    reply, steps, _ = await run(script, "Gatwick", pending)
    assert script.classified == []
    assert script.extracts == []
    assert steps == ["classify", "brief"]
    assert reply.brief is not None
    assert reply.brief.origin is not None
    assert reply.brief.origin.codes == ["LGW"]


async def test_confirm_on_a_waiting_summary_skips_the_models() -> None:
    man = find_departure("MAN")
    from app.contract.common import MoneyValue
    from app.tools.airports import Found

    assert isinstance(man, Found)
    waiting = BriefState(
        origin=man.departure,
        when="May",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm",
        brief_state="waiting",
    )
    script = Script(sure("not_travel"))
    reply, _, _ = await run(script, "Confirm", waiting)
    assert script.classified == []
    assert reply.brief is not None
    assert reply.brief.brief_state == "confirmed"


async def test_a_failing_step_raises_from_the_run() -> None:
    async def classify(text: str, history: Sequence[TurnSummary]) -> IntentResult:
        raise RuntimeError("model down")

    async def extract(text: str, state: BriefState, last: str | None) -> Extracted:
        raise AssertionError("never called")

    with pytest.raises(RuntimeError):
        async for _ in Supervisor(Team(classify, extract)).run(Turn("hi", [], BriefState())):
            pass


# The web-search step (build plan 2, Task 16): unsupported_travel runs the checked web_search.


@dataclass
class Searches:
    """Stands in for the checked `web_search`, answering what it is given."""

    answer: WebResults | SearchRefused
    queries: list[str] = field(default_factory=list)
    trips: list[str | None] = field(default_factory=list)

    async def __call__(self, query: str) -> WebResults | SearchRefused:
        self.queries.append(query)
        self.trips.append(bound_trip())
        return self.answer


NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)
LABEL = SourceLabel(status="web_search", source="Tavily web search", captured_at=NOW)


def web(state: str) -> WebResults:
    if state == "filled":
        return WebResults(
            kind="web_results",
            state="filled",
            question="q",
            retrieved_at=NOW,
            results=[WebResult(title="T", url="https://example.org/t", quote="Q")],
            sources=[LABEL],
        )
    if state == "error":
        return WebResults(
            kind="web_results",
            state="error",
            question="q",
            sources=[SourceLabel(status="unavailable", source="Tavily web search")],
        )
    return WebResults(kind="web_results", state="empty", question="q", sources=[LABEL])


async def search_run(
    searches: Searches | None, text: str, trip_id: str | None = "trip-1"
) -> tuple[Reply, list[str]]:
    script = Script(sure("unsupported_travel"))
    team = replace(script.team(), search=searches)
    steps: list[str] = []
    reply: Reply | None = None
    async for event in Supervisor(team).run(Turn(text, [], BriefState(), trip_id=trip_id)):
        if event.kind == "started":
            steps.append(event.step_id)
        elif event.kind == "output":
            reply = event.value
    assert reply is not None
    return reply, steps


async def test_unsupported_travel_shows_web_results() -> None:
    """INTENT-03: quotes with links, labelled as a web search, for the travel question only, on the
    trip the server bound."""
    searches = Searches(web("filled"))
    reply, steps = await search_run(searches, "Can I take a pushchair on Lisbon trams?")
    assert steps == ["classify", "search"]
    assert searches.queries == ["Can I take a pushchair on Lisbon trams?"]
    assert searches.trips == ["trip-1"]
    assert reply.text == WEB_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, WebResults)
    assert widget.sources[0].status == "web_search"
    assert reply.brief is None


async def test_nothing_usable_says_i_cant_help_with_no_widget() -> None:
    reply, _ = await search_run(Searches(web("empty")), "Can I take a pushchair on trams?")
    assert reply.text == CANT_HELP_TEXT
    assert reply.widgets == []


async def test_a_failed_search_ends_the_run_with_an_error() -> None:
    """Codex round 4 on #200: a Tavily timeout or error is not a reply. It fails the run, so the
    chat run sends RUN_ERROR and saves nothing, and the website's working Try again searches
    again."""
    with pytest.raises(WebSearchFailed):
        await search_run(Searches(web("error")), "Can I take a pushchair on trams?")


async def test_query_with_trip_details_is_rejected() -> None:
    """Review focus 5: the step never sends the details on; it answers "I can't help with that yet"
    and says why (the builder's choice of the plan's two options: no model rewrite)."""
    searches = Searches(SearchRefused(reason="trip_details", details=["name", "date"]))
    text = "I'm Sarah, is Lisbon rainy in May for 2 of us flying from Manchester?"
    reply, _ = await search_run(searches, text)
    assert reply.text == REFUSED_TEXT
    assert reply.widgets == []
    assert searches.queries == [text]  # one call, to the checked tool; no second try


async def test_no_trip_or_no_search_says_i_cant_help() -> None:
    reply, _ = await search_run(Searches(SearchRefused(reason="no_trip")), "q")
    assert reply.text == CANT_HELP_TEXT
    reply, _ = await search_run(None, "Can I take a pushchair on trams?")
    assert reply.text == CANT_HELP_TEXT
    searches = Searches(web("filled"))
    reply, _ = await search_run(searches, "Can I take a pushchair on trams?", trip_id=None)
    assert reply.text == CANT_HELP_TEXT
    assert searches.queries == []
