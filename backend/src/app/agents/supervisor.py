"""The supervisor: classify each message, then route it (build plan 2, Task 11; design 6b.2).

A MAF graph workflow (`app.llm.maf.graph.RoutingGraph`, MAF's `WorkflowBuilder` underneath):

    classify ──▶ brief      (plan_trip: the brief agent)
             ├─▶ search     (unsupported_travel: the checked web search, a tool step, Task 16)
             ├─▶ decline    (not_travel: a polite no, and no web search, INTENT-02 and INTENT-04)
             ├─▶ not_yet    (destination_facts, itinerary, fares_and_transport: `not_known`)
             └─▶ clarify    (not confident: one question, and no tool runs, INTENT-06)

Two answers skip the classifier, because tested code can read them exactly: a typed or tapped pick
from a "which one?" question (BRIEF-04), and "Confirm" when the brief's summary is waiting.

The model calls are behind `Team` (the classifier and the brief agent's reading of a message), and
so is the web search, so tests can run the graph with no model and no Tavily call.

The search step never sends the traveller's words. It builds a `SearchQuery` from the place and
topic the classifier read (`build_query`, app/tools/search_query.py: each must be on Layover's own
lists) and sends that through the checked `web_search` (app/tools/query_check.py), with the trip
bound on the server from `Turn.trip_id` (never a value a model gives). If no query can be built,
nothing is searched and the reply asks for the country, asks for one place, or says "I can't help
with that yet". A failed search
(Tavily timed out or answered with an error) raises `WebSearchFailed`, so the run ends with
RUN_ERROR, nothing is saved, and "Try again" searches again; nothing usable found is a normal
reply.

The trip's state is loaded and saved by the caller (app/chat/run.py), never kept in the graph.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from mcp.server.mcpserver import MCPServer

from app.agents import brief as brief_agent
from app.agents.classifier import Classified, TurnSummary, classify
from app.agents.models import AgentModels
from app.brief.state import BriefState, Extracted, is_confirmation, match_choice, next_step
from app.contract.intent import Departure, Intent
from app.contract.widgets import Widget
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.web_results import WebResults
from app.llm.maf.graph import GraphEvent, RoutingGraph, Step
from app.tools.airports import Found
from app.tools.query_check import SearchRefused, bind_trip
from app.tools.search_query import NotSearchable, PlaceAsk, SearchQuery, build_query

Route = Literal["brief", "search", "decline", "not_yet", "clarify"]

ClassifyFn = Callable[[str, Sequence[TurnSummary]], Awaitable[Classified]]
ExtractFn = Callable[[str, BriefState, str | None], Awaitable[Extracted]]
SearchFn = Callable[[SearchQuery], Awaitable[WebResults | SearchRefused]]


@dataclass(frozen=True)
class Team:
    """The model-backed parts the graph calls."""

    classify: ClassifyFn
    extract: ExtractFn
    # The checked web search (`WebSearch`); None: the search step answers "I can't help with
    # that yet" and searches nothing.
    search: SearchFn | None = None

    @classmethod
    def on(cls, models: AgentModels, *, server: MCPServer, search: SearchFn | None = None) -> Team:
        """The model-backed team. The brief agent reaches `find_departure` through Layover's MCP
        server (`server`); the search step calls the checked `search` directly (a tool step)."""

        async def classify_with(text: str, history: Sequence[TurnSummary]) -> Classified:
            return await classify(text, history, models=models)

        async def extract_with(text: str, state: BriefState, last: str | None) -> Extracted:
            return await brief_agent.extract(text, state, last, models=models, server=server)

        return cls(classify=classify_with, extract=extract_with, search=search)


@dataclass(frozen=True)
class Turn:
    """One traveller message and what the trip holds so far."""

    text: str
    history: list[TurnSummary]
    brief: BriefState
    # Called once the route is known, before any route step runs: the chat run creates the trip
    # and saves the traveller's message here (a `not_travel` first message creates nothing).
    routed: Callable[[Route], Awaitable[None]] | None = None
    # The trip this message belongs to, set by the server: the web search checks against it.
    trip_id: str | None = None


@dataclass(frozen=True)
class Routed:
    turn: Turn
    route: Route
    intent: Intent | None = None
    question: str | None = None
    picked: Departure | None = None
    confirm: bool = False
    # What a search is built from (`unsupported_travel` only): the places and topic the classifier
    # read. Never used as written: `build_query` checks both against Layover's lists.
    places: tuple[PlaceAsk, ...] = ()
    topic: str | None = None


@dataclass(frozen=True)
class Reply:
    """Layover's answer: its words, its widgets, and the brief to keep (None: unchanged)."""

    text: str
    widgets: list[Widget] = field(default_factory=list)
    brief: BriefState | None = None


# Fixed wording (listed in the PR for the owner's copy review). The decline is the approved sample
# wording (schemas/samples/chat/declined.json).
DECLINE_TEXT = 'I can\'t help with that. I plan trips: try "Three days in Porto".'
INSTEAD = "Plan a trip: tell Layover where you would fly from, when, and your budget"
NOT_YET: dict[Intent, tuple[str, str, str]] = {
    # intent: (the reply, what is missing, why)
    "destination_facts": (
        "Layover can't answer questions about a place yet. It can help you plan a trip.",
        "Facts about places",
        "Layover can't look up facts about places yet",
    ),
    "itinerary": (
        "Layover can't make day-by-day plans yet. It can help you plan a trip.",
        "A day-by-day plan",
        "Layover can't make day-by-day plans yet",
    ),
    "fares_and_transport": (
        "Layover can't look up fares or transport yet. It can help you plan a trip.",
        "Fares and transport",
        "Layover can't look up fares or transport yet",
    ),
}
# The web search's replies (listed in the PR for the owner's copy review). "I can't help with that
# yet" is the approved wording (information architecture, "Web search").
WEB_TEXT = (
    "These results come from a web search. Layover has not checked them. "
    "Layover can also help you plan a trip."
)
CANT_HELP_TEXT = "I can't help with that yet."
WHICH_COUNTRY_TEXT = "Which country is {name} in? Tell Layover, and it will search for it."
ONE_PLACE_TEXT = "Ask about one place at a time, and Layover will search for it."
STEP_NAMES: dict[str, str] = {
    "classify": "Sorts your message",
    "brief": "Gathers your brief",
    "search": "Searches the web for your question",
    "decline": "Says what Layover can do",
    "not_yet": "Says what Layover can't do yet",
    "clarify": "Asks what you meant",
}


def not_known(intent: Intent) -> Reply:
    text, missing, reason = NOT_YET[intent]
    widget = NotKnown(
        kind="not_known",
        state="not_known",
        sources=[],
        missing=missing,
        reason=reason,
        instead=INSTEAD,
    )
    return Reply(text, [widget])


class WebSearchFailed(Exception):
    """The web search failed (Tavily timed out or answered with an error): a retryable run
    error, never a saved reply."""


class Supervisor:
    def __init__(self, team: Team) -> None:
        self._team = team
        self._graph = RoutingGraph(
            start=Step("classify", self._classify),
            routes={
                "brief": Step("brief", self._brief),
                "search": Step("search", self._search),
                "decline": Step("decline", self._decline),
                "not_yet": Step("not_yet", self._not_yet),
                "clarify": Step("clarify", self._clarify),
            },
            route_of=lambda routed: routed.route,
            default="clarify",
        )

    def run(self, turn: Turn) -> AsyncIterator[GraphEvent]:
        """The graph's events: each step starting and finishing, then the `Reply` as output."""
        return self._graph.run(turn)

    async def _classify(self, turn: Turn) -> Routed:
        routed = await self._route(turn)
        if turn.routed is not None:
            await turn.routed(routed.route)
        return routed

    async def _route(self, turn: Turn) -> Routed:
        picked = match_choice(turn.text, turn.brief.pending_choices)
        if picked is not None:
            return Routed(turn, "brief", intent="plan_trip", picked=picked)
        if turn.brief.brief_state == "waiting" and is_confirmation(turn.text):
            return Routed(turn, "brief", intent="plan_trip", confirm=True)
        classified = await self._team.classify(turn.text, turn.history)
        result = classified.result
        if not result.confident or result.intent is None:
            return Routed(turn, "clarify", question=result.clarifying_question)
        route: Route = {  # type: ignore[assignment]
            "plan_trip": "brief",
            "not_travel": "decline",
            "unsupported_travel": "search",
        }.get(result.intent, "not_yet")
        return Routed(
            turn, route, intent=result.intent, places=classified.places, topic=classified.topic
        )

    async def _brief(self, routed: Routed) -> Reply:
        turn = routed.turn
        if routed.picked is not None:
            extracted = Extracted(origin=Found(routed.picked))
        elif routed.confirm:
            extracted = Extracted(confirms=True)
        else:
            asked = any(t.role == "layover" for t in turn.history)
            extracted = await self._team.extract(
                turn.text, turn.brief, brief_agent.last_question(turn.brief, asked)
            )
        reply = brief_agent.reply_for(next_step(turn.brief, extracted))
        return Reply(reply.text, reply.widgets, reply.state)

    async def _search(self, routed: Routed) -> Reply:
        turn = routed.turn
        if self._team.search is None or turn.trip_id is None:
            return Reply(CANT_HELP_TEXT)
        # Only a query built from the place and topic lists is searched (INTENT-05).
        query = build_query(routed.places, routed.topic)
        if isinstance(query, NotSearchable):
            if query.reason == "which_country":
                return Reply(WHICH_COUNTRY_TEXT.format(name=query.name))
            if query.reason == "two_places":
                return Reply(ONE_PLACE_TEXT)
            return Reply(CANT_HELP_TEXT)
        with bind_trip(turn.trip_id):
            answer = await self._team.search(query)
        if isinstance(answer, SearchRefused):
            return Reply(CANT_HELP_TEXT)
        if answer.state == "filled":
            return Reply(WEB_TEXT, [answer])
        if answer.state == "error":
            # Tavily timed out or failed: nothing to answer with. The run fails, so the chat run
            # sends RUN_ERROR and saves no reply, and "Try again" searches again (Codex round 4).
            raise WebSearchFailed

        return Reply(CANT_HELP_TEXT)  # nothing usable: no widget (information architecture)

    async def _decline(self, routed: Routed) -> Reply:
        return Reply(DECLINE_TEXT)

    async def _not_yet(self, routed: Routed) -> Reply:
        return not_known(routed.intent or "destination_facts")

    async def _clarify(self, routed: Routed) -> Reply:
        # The classifier's contract (IntentResult) requires the question when it is unsure.
        return Reply(routed.question or "What would you like Layover to help with?")
