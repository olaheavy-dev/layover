"""The single-agent baseline (PR E2; decision 0012, design "The single-agent baseline").

One agent, with the same tested code the team reaches, decides what to do with each message: the
baseline measures orchestration (one agent choosing the next step) against the team's supervisor
graph, not code against no code. It exists only for the evaluations: `AGENT_DESIGN=baseline`
selects it and production refuses that setting (app/settings.py).

Its tools:

- through Layover's MCP server: `find_departure`, `web_search` (place, topic and country from
  Layover's lists; the server builds the query, so the agent can't send free text), and
  `place_fact` and `search_guides`, the research agent's tools;
- as functions: `update_brief`, a thin wrapper over the brief's `next_step`, `parse_budget`, and
  `ask_about`, which has Layover's code choose the place that `place_fact` answers about.

It gives the same events as the team's graph (`app.llm.maf.graph.GraphEvent`), so `run_chat` saves
the same trip and sends the same `ChatEvent`s. The agent's answer only names an outcome; the
replies are the same fixed wording and widgets the team uses, built by the same code from what the
tools returned (the brief step, the search result). `clarify` shows Layover's own question, as
the team's does (app/agents/clarify.py). A `facts` reply is written by the same code
as the research agent's. A travel guide's passages are picked by the research agent's picker
(app/agents/guides.py): this agent, which can change the trip and search the web, never reads
them. The baseline offers no place for the trip.

The team's routing guards are shared (`advice_or_guide` and `question_asked`, supervisor.py): an
advice question goes to the official page whatever the outcome, a question about what a place is
like goes to the travel guide, and a pick from "which one do you mean?" answers the question that
was waiting. A place is only ever one the model named; with none, the reply asks which place.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import nullcontext
from dataclasses import dataclass, replace
from typing import Literal

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict

from app.agents import brief as brief_agent
from app.agents.advice import AdviceFn, linked
from app.agents.brief import BriefExtraction
from app.agents.clarify import clarifying_question, places_in
from app.agents.classifier import conversation
from app.agents.guides import Quoted, quoted
from app.agents.models import ANONYMOUS, AgentModels
from app.agents.place_steps import (
    NO_SUCH_PLACE_TEXT,
    WHICH_PLACE_TEXT,
    asked_place,
    destinations,
    which_reply,
)
from app.agents.questions import behind_its_question
from app.agents.research import (
    PLACE_TOOLS,
    Looked,
    ResearchReply,
    advised,
    asks_advice,
    compose,
    guide_looked_up,
)
from app.agents.supervisor import (
    CANT_HELP_TEXT,
    DECLINE_TEXT,
    MISREAD_INTENTS,
    NOT_YET,
    ONE_PLACE_TEXT,
    WEB_TEXT,
    WHICH_COUNTRY_TEXT,
    Reply,
    Route,
    SearchFn,
    Turn,
    WebSearchFailed,
    advice_or_guide,
    checked_lines,
    not_known,
    question_asked,
)
from app.brief.state import (
    BriefState,
    BriefStep,
    Extracted,
    is_confirmation,
    match_choice,
    next_step,
)
from app.brief.travel_time import travel_time
from app.chat.offer import earlier_question, month_text
from app.contract.facts import FactKind
from app.contract.intent import Intent
from app.contract.place import TripPlace
from app.contract.widgets.web_results import WebResults
from app.facts.asking import PlaceBinding, bind_place
from app.llm.core.errors import SchemaMismatch
from app.llm.maf.graph import GraphEvent
from app.llm.maf.mcp import mcp_tools
from app.llm.maf.prompts import load_prompt
from app.mcp.server import build_server
from app.tools.airports import Found
from app.tools.place_match import same_place
from app.tools.query_check import SearchRefused, bind_trip
from app.tools.search_query import NotSearchable, PlaceAsk, SearchQuery
from mcp import Client

FEATURE = "baseline"
Outcome = Literal["brief", "web_search", "facts", "decline", "not_yet", "clarify"]
ROUTE_OF: dict[Outcome, Route] = {
    "brief": "brief",
    "web_search": "search",
    "facts": "research",
    "decline": "decline",
    "not_yet": "not_yet",
    "clarify": "clarify",
}


class BaselineAnswer(BaseModel):
    """What the agent decided. Only the outcome, the intent for `not_yet`, the question for
    `clarify` and, for `facts`, which facts answer are read: every other word is Layover's own."""

    model_config = ConfigDict(extra="forbid")

    outcome: Outcome
    intent: Intent | None
    question: str | None  # never read: a clarifying question is Layover's own
    show: list[FactKind]  # "facts" only
    about: Literal["facts", "entry_or_safety", "other"] | None


class PlaceChosen(BaseModel):
    """What `ask_about` tells the agent."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["chosen", "unclear"]
    name: str | None
    country: str | None


class BaselineError(Exception):
    """The agent's answer can't be used."""


class BriefStepView(BaseModel):
    """What `update_brief` tells the agent: the next step, as plain facts."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["ask", "choose", "summary", "confirmed"]
    ask: str | None
    problem: str | None
    options: list[str]
    missing: list[str]


# The brief agent's `check_budget` tool under another name: the baseline's prompt calls it
# `parse_budget`, the brief agent's prompt `check_budget`, and both run the same code. (The
# docstring below is the tool's description to the model, so the note stays out of it.)
def parse_budget(text: str) -> str:
    """Check whether the traveller's words are a clear total budget in pounds.

    Returns "clear amount in pounds", "another currency" or "unclear"."""
    return brief_agent.check_budget(text)


class _Run:
    """What one run's tools saw: the brief's latest step, the search result, and whether the
    route is known yet (the chat run creates the trip once, when it is)."""

    def __init__(self, turn: Turn, search: SearchFn | None) -> None:
        self.turn = turn
        self.question = question_asked(turn.text, turn.places)
        # Whether the guard read the outcome as one an advice question may be misread as.
        self.misread = False
        # The place and topic `web_search` was given, when the agent called it.
        self.searched: PlaceAsk | None = None
        self.topic: str | None = None
        self._search = search
        self.step: BriefStep | None = None
        self.web: WebResults | SearchRefused | None = None
        self.not_searchable: NotSearchable | None = None
        self._routed = False
        # What `place_fact` answers about. Bound before the MCP client connects and filled in by
        # `ask_about`; with no name given it stays the trip's place.
        current = turn.places.current
        start = turn.places.answered or current
        held = current is not None and start is not None and same_place(current, start)
        self.facts = PlaceBinding(
            place=start,
            when=travel_time(turn.brief.when, turn.today),
            today=turn.today,
            saved=turn.saved if held else (),
            question=self.question,
        )
        self.unclear: Reply | None = None  # why `ask_about` could choose no place
        self.asks: list[PlaceAsk] = []  # every place `ask_about` was given, each once

    async def route(self, route: Route) -> None:
        if self._routed:
            return
        self._routed = True
        if self.turn.routed is not None:
            await self.turn.routed(route)

    def choose(self, name: str, country: str | None) -> PlaceChosen:
        # As the team: a bare place after "Which place do you mean?" asks the waiting question, for
        # the tools (its month, its pounds) and the guards alike.
        if earlier := earlier_question(self.turn.text, self.turn.places):
            self.question = self.facts.question = earlier
        # A new place starts again: the reply never mixes two places' facts.
        self.facts.cards.clear()
        self.facts.asked.clear()
        self.facts.missing.clear()
        self.facts.needs_month = self.facts.needs_year = self.facts.needs_town = False
        self.facts.month_passed = False
        previous = self.facts.place
        ask = PlaceAsk(name=name, country=country)
        if ask not in self.asks:
            self.asks.append(ask)
        target = asked_place([ask], self.turn.places, advice=asks_advice(self.question))
        # The guide searched for this place still answers; another place's does not.
        same = isinstance(target, TripPlace) and previous is not None and previous.id == target.id
        if not same:
            self.facts.guides, self.facts.guide_asked = None, False
        if not isinstance(target, TripPlace):
            self.unclear, self.facts.place = target, None
            return PlaceChosen(status="unclear", name=None, country=None)
        current = self.turn.places.current
        held = current is not None and same_place(current, target)
        self.unclear, self.facts.place = None, target
        self.facts.saved = self.turn.saved if held else ()
        return PlaceChosen(status="chosen", name=target.name, country=target.country)

    def observe(self, refused: NotSearchable, topic: str) -> None:
        self.not_searchable, self.topic = refused, topic
        if refused.name:
            self.searched = PlaceAsk(name=refused.name)

    @property
    def named(self) -> list[PlaceAsk]:
        """Every place the model named: to `ask_about`, else to `web_search`."""
        if self.asks:
            return self.asks
        return [] if self.searched is None else [self.searched]

    def guard(self, answer: BaselineAnswer) -> Literal["advice", "guide"] | None:
        """The team's guard on the agent's outcome, for an outcome that is not `facts`."""
        if answer.outcome == "facts":
            return None
        intent = _INTENT_OF.get(answer.outcome, answer.intent)
        if answer.outcome == "clarify":
            # Nothing was searched for want of a country: the question was a web search's.
            intent = None if self.not_searchable is None else "unsupported_travel"
        self.misread = intent in MISREAD_INTENTS
        return advice_or_guide(self.question, intent, self.topic)

    async def search(self, query: SearchQuery) -> WebResults | SearchRefused:
        # The trip is made before the search, as the team's search route does: the checked search
        # runs only against a trip that exists.
        await self.route("search")
        self.searched = PlaceAsk(name=query.place.name, country=query.place.country)
        self.topic = query.topic
        if self._search is None:  # the server is built with a search only when there is one
            raise BaselineError("no search")
        self.web = await self._search(query)
        return self.web

    def _extracted(self, state: BriefState, extraction: BriefExtraction) -> Extracted:
        """The team's tested code settles an airport pick and "Confirm" (`match_choice`,
        `is_confirmation`); anything else is read as the brief agent's is (`checked`)."""
        picked = None
        for words in (extraction.origin_text, self.turn.text):
            picked = picked or (match_choice(words, state.pending_choices) if words else None)
        if picked is not None:
            return Extracted(origin=Found(picked), confirms=extraction.confirms)
        extracted = brief_agent.checked(extraction)
        if state.brief_state == "waiting" and is_confirmation(self.turn.text):
            return replace(extracted, confirms=True)
        return extracted

    async def apply(self, extraction: BriefExtraction) -> BriefStepView:
        await self.route("brief")
        state = self.step.state if self.step is not None else self.turn.brief
        extracted = self._extracted(state, extraction)
        step = next_step(state, extracted)
        self.step = step
        return BriefStepView(
            action=step.action,
            ask=step.ask,
            problem=step.problem,
            options=[o.label for o in step.options],
            missing=list(step.state.missing),
        )


def update_brief_tool(run: _Run) -> Callable[[BriefExtraction], Awaitable[BriefStepView]]:
    async def update_brief(extraction: BriefExtraction) -> BriefStepView:
        """Record what the traveller's latest message says about their trip and get the next
        step. Fill in only what the latest message says; leave the rest null. Layover's code
        checks the departure and the budget again and decides what happens next."""
        # MAF may hand the nested arguments over as a plain dict: read them into the model.
        return await run.apply(BriefExtraction.model_validate(extraction))

    return update_brief


def ask_about_tool(run: _Run) -> Callable[[str, str | None], Awaitable[PlaceChosen]]:
    async def ask_about(place: str, country: str | None) -> PlaceChosen:
        """Choose the place a question is about: the place as the traveller wrote it (when they
        name none, as the lines above their message give it), and its country only when they, a
        recent turn or those lines say it. Call it before `place_fact` or `search_guides`; for an
        entry or safety question call it once for each place, and call nothing else."""
        await run.route("research")
        return run.choose(place, country)

    return ask_about


def _facts_reply(run: _Run, answer: BaselineAnswer, guide: Quoted | None) -> Reply:
    """The research agent's replies, from the same tested code."""
    if run.unclear is not None:
        return run.unclear if run.unclear.text else replace(run.unclear, text=NO_SUCH_PLACE_TEXT)
    place = run.facts.place
    if place is None:
        return which_reply(WHICH_PLACE_TEXT)
    said = ResearchReply(show=answer.show, about=answer.about or "facts")
    reply = compose(said, run.facts, place, guide)
    asked: list[tuple[Looked, bool]] = list(run.facts.asked)
    noted = None if guide is None else guide_looked_up(guide.card)
    if noted is not None:
        asked.append(("guide", noted))
    return replace(reply, checked=checked_lines(asked, place))


async def _advice_reply(run: _Run, advise: AdviceFn) -> Reply:
    """An entry or safety question, answered as the research agent's are. The baseline's prompt
    calls `ask_about` for one and no other tool. Code never guesses the place: a question the
    agent named no place for asks which place, with the official link.

    Every place the agent named is read together, as advice's, and as the team reads them: two
    places on different pages are one question too many, never an answer about the last. Where
    the traveller leaves from ("from London to Japan") is not one of them."""
    named = run.named
    if run.misread:
        # As the team: the place code reads in the message, whatever the model named.
        named = [PlaceAsk(name=name) for name in places_in(run.question)]
    asks = destinations(named, run.question)
    if not asks:
        return linked(which_reply(WHICH_PLACE_TEXT))
    place = asked_place(asks, run.turn.places, advice=True, message=run.question)
    if isinstance(place, Reply):
        return linked(place if place.text else replace(place, text=NO_SUCH_PLACE_TEXT))
    asked: list[tuple[Looked, bool]] = []
    reply = await advised(
        run.question,
        place,
        advise=advise,
        on_tool=lambda kind, got: asked.append((kind, got)),
    )
    return replace(reply, checked=checked_lines(asked, place))


# The intent each outcome stands for, for the team's guard; `not_yet` names its own.
_INTENT_OF: dict[Outcome, Intent] = {
    "brief": "plan_trip",
    "web_search": "unsupported_travel",
    "decline": "not_travel",
}


# A `not_yet` that names one of these gets the route and the fixed reply the team gives it.
_NOT_YET_ELSEWHERE: dict[Intent, tuple[Route, str]] = {
    "unsupported_travel": ("search", CANT_HELP_TEXT),
    "not_travel": ("decline", DECLINE_TEXT),
}


def _route_of(answer: BaselineAnswer) -> Route:
    if answer.outcome == "not_yet" and answer.intent in _NOT_YET_ELSEWHERE:
        return _NOT_YET_ELSEWHERE[answer.intent][0]
    if answer.outcome == "not_yet" and answer.intent not in NOT_YET:
        return "clarify"  # nothing says which "not yet" it is, so it asks
    return ROUTE_OF[answer.outcome]


def _message(turn: Turn) -> str:
    asked = any(t.role == "layover" for t in turn.history)
    lines = [
        f"Brief so far: {brief_agent.brief_so_far(turn.brief)}",
        f"Layover asked last: {brief_agent.last_question(turn.brief, asked) or '(nothing yet)'}",
    ]
    if turn.brief.pending_choices:
        labels = ", ".join(o.label for o in turn.brief.pending_choices)
        lines.append(f"Airports offered for the traveller to pick from: {labels}")
    place, when = turn.places.current, travel_time(turn.brief.when, turn.today)
    # What "there" means, as the team reads it: the last answer's place before the trip's.
    last = turn.places.answered
    if last is not None:
        lines.append(f"Last answer was about: {last.name}, {last.country}")
    lines.append(f"Trip's place: {f'{place.name}, {place.country}' if place else '(none)'}")
    lines.append(f"Trip's travel month: {month_text(when) if when else 'not set'}")
    lines.append(conversation(turn.text, turn.history))
    return "\n".join(lines)


@dataclass(frozen=True)
class Baseline:
    """One agent that does what the team does, behind the same events."""

    models: AgentModels
    server: MCPServer
    advise: AdviceFn
    search: SearchFn | None = None

    @classmethod
    def on(
        cls,
        models: AgentModels,
        *,
        server: MCPServer,
        advise: AdviceFn,
        search: SearchFn | None = None,
    ) -> Baseline:
        return cls(models, server, advise, search)

    async def run(self, turn: Turn) -> AsyncIterator[GraphEvent]:
        """The graph's events: `classify` while the agent decides (the trip is made inside it, at
        the first tool that shows the route), then the route's step, then the `Reply`."""
        yield GraphEvent("started", "classify")
        run = _Run(turn, self.search)
        answer = await self._decide(run)
        guard = run.guard(answer)
        route = "research" if guard else _route_of(answer)
        await run.route(route)
        yield GraphEvent("finished", "classify")
        yield GraphEvent("started", route)
        about_entry = answer.about == "entry_or_safety" or asks_advice(run.question)
        if guard == "advice" or (answer.outcome == "facts" and about_entry):
            reply = await _advice_reply(run, self.advise)
        elif guard == "guide":
            reply = await self._guide_reply(run, answer)
        else:
            reply = Baseline._reply(run, answer, await self._guide(run, answer))
        yield GraphEvent("finished", route)
        yield GraphEvent("output", route, behind_its_question(reply, turn.brief))

    async def _guide(self, run: _Run, answer: BaselineAnswer) -> Quoted | None:
        """The guide card for a `facts` reply, with the passages the picker chose."""
        place, card = run.facts.place, run.facts.guides
        if answer.outcome != "facts" or run.unclear is not None or place is None or card is None:
            return None
        return await quoted(run.question, place, card, models=self.models)

    async def _guide_reply(self, run: _Run, answer: BaselineAnswer) -> Reply:
        """What the place is like, from its travel guide, when the agent searched the web."""
        asks = destinations(run.named, run.question)
        if not asks:
            return which_reply(WHICH_PLACE_TEXT)
        place = asked_place(asks, run.turn.places)
        if isinstance(place, Reply):
            return place if place.text else replace(place, text=NO_SUCH_PLACE_TEXT)
        run.unclear, run.facts.place = None, place
        run.facts.guides, run.facts.guide_asked = None, False
        with bind_place(run.facts):
            async with Client(self.server) as client:
                await client.call_tool("search_guides", {})
        said = answer.model_copy(update={"outcome": "facts", "show": [], "about": "facts"})
        return _facts_reply(run, said, await self._guide(run, said))

    async def _decide(self, run: _Run) -> BaselineAnswer:
        gateway = await self.models.gateway("brief")
        prompt = load_prompt("baseline")
        # With a search, the agent's server is built here around it, so what `web_search` finds is
        # kept for the reply. Either way the only search tool is the MCP `web_search`.
        server = (
            build_server(run.search, on_not_searchable=run.observe)
            if self.search is not None
            else self.server
        )
        allowed = ["find_departure"]
        if self.search is not None:
            allowed.append("web_search")
        try:
            with (
                bind_trip(run.turn.trip_id) if run.turn.trip_id else nullcontext(),
                bind_place(run.facts),
            ):
                # `place_fact` and `search_guides` are on the app's server, which holds their
                # sources; the search may be on a server built for this run.
                async with (
                    mcp_tools(server, allowed=allowed) as tools,
                    mcp_tools(self.server, allowed=list(PLACE_TOOLS)) as facts,
                ):
                    agent = gateway.agent(
                        [tools, facts, update_brief_tool(run), ask_about_tool(run), parse_budget],
                        instructions=prompt.text,
                        name="baseline",
                    )
                    with gateway.call_options(ANONYMOUS, FEATURE, prompt):
                        response = await agent.run(
                            _message(run.turn), options={"response_format": BaselineAnswer}
                        )
            value = response.value
        except* SchemaMismatch:  # the MCP client's task group wraps what is raised inside it
            raise BaselineError("SchemaMismatch") from None
        if not isinstance(value, BaselineAnswer):
            raise BaselineError("no structured answer")
        return value

    @staticmethod
    def _reply(run: _Run, answer: BaselineAnswer, guide: Quoted | None = None) -> Reply:
        outcome = answer.outcome
        refused = run.not_searchable
        if refused is not None and run.web is None and outcome in ("web_search", "clarify"):
            # The search tool said why nothing was searched: the team's fixed wording, not the
            # model's own (`Supervisor._search`).
            if refused.reason == "which_country":
                return Reply(WHICH_COUNTRY_TEXT.format(name=refused.name))
            if refused.reason == "two_places":
                return Reply(ONE_PLACE_TEXT)
            return Reply(CANT_HELP_TEXT)
        if outcome == "brief":
            if run.step is None:
                raise BaselineError("no brief step")
            reply = brief_agent.reply_for(run.step)
            return Reply(reply.text, reply.widgets, reply.state)
        if outcome == "web_search":
            result = run.web
            if result is None or isinstance(result, SearchRefused):
                return Reply(CANT_HELP_TEXT)
            if result.state == "filled":
                return Reply(WEB_TEXT, [result])
            if result.state == "error":
                raise WebSearchFailed
            return Reply(CANT_HELP_TEXT)
        if outcome == "facts":
            return _facts_reply(run, answer, guide)
        if outcome == "decline":
            return Reply(DECLINE_TEXT)
        if outcome == "not_yet" and answer.intent in NOT_YET:
            return not_known(answer.intent)
        if outcome == "not_yet" and answer.intent in _NOT_YET_ELSEWHERE:
            return Reply(_NOT_YET_ELSEWHERE[answer.intent][1])
        return Reply(clarifying_question(run.turn.text))
