"""The supervisor: classify each message, then route it (build plan 2, Task 11; design 6b.2).

A MAF graph workflow (`app.llm.maf.graph.RoutingGraph`, MAF's `WorkflowBuilder` underneath):

    classify ──▶ brief      (plan_trip: the brief agent)
             ├─▶ search     (unsupported_travel: the checked web search, a tool step, Task 16)
             ├─▶ research   (destination_facts: the research agent, app/agents/research.py)
             ├─▶ decline    (not_travel: a polite no, and no web search, INTENT-02 and INTENT-04)
             ├─▶ not_yet    (itinerary, fares_and_transport: `not_known`)
             └─▶ clarify    (not confident: Layover's own question, and no tool runs, INTENT-06)
    (no model)   place      (an answer about the trip's place: yes, no, a pick, or a town)

A trip's place (build step 3, spec 6a): a message about planning or about a place that names one
brings the offer "Plan this trip around ...?" (app/agents/place_steps.py and app/chat/offer.py).
The place is saved only after the traveller's yes, which code reads.

Some answers skip the classifier, because tested code can read them exactly, checked in this
order: an answer to a waiting offer, a pick from "which place?", "use <place>" for a place offered
before, a reply to "which town?", a typed or tapped pick from a "which airport?" question
(BRIEF-04), and "Confirm" when the brief's summary is waiting.

The model calls are behind `Team` (the classifier, the brief agent's reading of a message and the
research agent), and so is the web search, so tests can run the graph with no model and no
Tavily call.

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

import re
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Literal

from mcp.server.mcpserver import MCPServer

from app.agents import brief as brief_agent
from app.agents.advice import AdviceFn, is_advice, linked
from app.agents.clarify import clarifying_question, places_in
from app.agents.classifier import Classified, TurnSummary, classify
from app.agents.models import AgentModels
from app.agents.place_steps import (
    NO_SUCH_PLACE_TEXT,
    WHICH_PLACE_TEXT,
    ExtractFn,
    PlaceAnswer,
    Reply,
    another_page,
    answer_reply,
    asked_place,
    brief_reply,
    destinations,
    question_about,
    reopened,
    same_advice,
    search_after_pick,
    search_for,
    town_answer,
    which_reply,
    with_answer,
    with_brief,
    without_departure,
)
from app.agents.questions import behind_its_question
from app.agents.research import (
    Looked,
    advised,
    asks_advice,
    asks_clear_advice,
    asks_what_it_is_like,
    research,
)
from app.agents.side_lines import (
    CANT_HELP_TEXT,
    DECLINE_TEXT,
    ONE_PLACE_TEXT,
    WHICH_COUNTRY_TEXT,
)
from app.brief.state import BriefState, Extracted, is_confirmation, match_choice
from app.brief.travel_time import TravelTime, travel_time
from app.chat.offer import (
    PLANNING,
    PlaceState,
    earlier_question,
    leads_with_yes,
    named_place,
    pick_place,
    read_answer,
)
from app.contract.intent import Departure, Intent
from app.contract.place import TripPlace
from app.contract.widgets.choices import Choices
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.web_results import WebResults
from app.llm.maf.graph import GraphEvent, RoutingGraph, Step
from app.tools.airports import Found
from app.tools.folding import fold
from app.tools.place_match import same_place
from app.tools.query_check import SearchRefused, bind_trip
from app.tools.search_query import NotSearchable, PlaceAsk, SearchQuery

__all__ = [  # `Reply` is made by the place steps too, and read from here
    "CANT_HELP_TEXT",
    "DECLINE_TEXT",
    "NOT_YET",
    "ONE_PLACE_TEXT",
    "STEP_NAMES",
    "WEB_TEXT",
    "WHICH_COUNTRY_TEXT",
    "Reply",
    "Route",
    "Supervisor",
    "Team",
    "Turn",
    "WebSearchFailed",
    "not_known",
]
from app.trips.store import StoredFact

Route = Literal["brief", "search", "research", "decline", "not_yet", "clarify", "place"]

ClassifyFn = Callable[[str, Sequence[TurnSummary]], Awaitable[Classified]]
SearchFn = Callable[[SearchQuery], Awaitable[WebResults | SearchRefused]]
# The research agent: the question, the place code chose, the trip's travel month, its saved
# facts for that place, the earlier turns, today, and where each fact looked up is noted.
ResearchFn = Callable[
    [
        str,
        TripPlace,
        TravelTime | None,
        Sequence[StoredFact],
        Sequence[TurnSummary],
        date,
        Callable[[Looked, bool], None],
    ],
    Awaitable[Reply],
]


@dataclass(frozen=True)
class Team:
    """The model-backed parts the graph calls."""

    classify: ClassifyFn
    extract: ExtractFn
    # The checked web search (`WebSearch`); None: the search step answers "I can't help with
    # that yet" and searches nothing.
    search: SearchFn | None = None
    # The research agent (questions about a place); None: that step answers "I can't help with
    # that yet".
    research: ResearchFn | None = None
    # The official page's answer to an entry or safety question the model named as one.
    advise: AdviceFn | None = None

    @classmethod
    def on(
        cls,
        models: AgentModels,
        *,
        server: MCPServer,
        advise: AdviceFn,
        search: SearchFn | None = None,
    ) -> Team:
        """The model-backed team. The brief agent reaches `find_departure` through Layover's MCP
        server (`server`); the search step calls the checked `search` directly (a tool step)."""

        async def classify_with(text: str, history: Sequence[TurnSummary]) -> Classified:
            return await classify(text, history, models=models)

        async def extract_with(text: str, state: BriefState, last: str | None) -> Extracted:
            return await brief_agent.extract(text, state, last, models=models, server=server)

        async def research_with(
            question: str,
            place: TripPlace,
            when: TravelTime | None,
            saved: Sequence[StoredFact],
            history: Sequence[TurnSummary],
            today: date,
            on_tool: Callable[[Looked, bool], None],
        ) -> Reply:
            return await research(
                question,
                place,
                when,
                models=models,
                server=server,
                on_tool=on_tool,
                saved=saved,
                history=history,
                today=today,
                advise=advise,
            )

        return cls(
            classify=classify_with,
            extract=extract_with,
            search=search,
            research=research_with,
            advise=advise,
        )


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
    # What the trip holds about its place, and today (the month of "May" depends on it).
    places: PlaceState = field(default_factory=PlaceState)
    today: date = field(default_factory=lambda: datetime.now(UTC).date())
    # The trip's saved facts for its place.
    saved: tuple[StoredFact, ...] = ()


@dataclass(frozen=True)
class Routed:
    turn: Turn
    route: Route
    intent: Intent | None = None
    picked: Departure | None = None
    confirm: bool = False
    # The places and topic the classifier read: what a search is built from, and what Layover's
    # place questions name. Never used as written: both are checked against Layover's lists.
    places: tuple[PlaceAsk, ...] = ()
    topic: str | None = None
    answer: PlaceAnswer | None = None  # the "place" route only
    # A misread advice question in which code reads no place.
    unnamed: bool = False


# Fixed wording (listed in the PR for the owner's copy review); the side lines are in
# app/agents/side_lines.py.
INSTEAD = "Plan a trip: tell Layover where you would fly from, when, and your budget"
NOT_YET: dict[Intent, tuple[str, str, str]] = {
    # intent: (the reply, what is missing, why)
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
# The web search's reply (listed in the PR for the owner's copy review).
WEB_TEXT = (
    "These results come from a web search. Layover has not checked them. "
    "Layover can also help you plan a trip."
)
STEP_NAMES: dict[str, str] = {
    "classify": "Sorts your message",
    "brief": "Gathers your brief",
    "search": "Searches the web for your question",
    "research": "Answers your question about a place",
    "decline": "Says what Layover can do",
    "not_yet": "Says what Layover can't do yet",
    "clarify": "Asks what you meant",
    "place": "Reads your answer about the place",
}


# Web topics whose questions often hold one of advice's words ("pharmacies", "women", "doctor"):
# they stay with the web search.
ADVICE_WORD_TOPICS = frozenset(
    {"tap_water", "dress_code", "opening_hours", "language", "plugs", "accessibility"}
)

# The web search's topics a travel guide also covers.
GUIDE_TOPICS = frozenset(
    {"food", "vegetarian", "nightlife", "areas", "beaches", "free_things", "with_children"}
)
# The intents an advice question may be misread as. From these it takes a clear phrase
# (`asks_clear_advice`, research.py) to go to GOV.UK.
MISREAD_INTENTS: frozenset[Intent] = frozenset({"fares_and_transport", "itinerary", "not_travel"})


def _says_there(text: str) -> bool:
    return re.search(r"\bthere\b", text, re.IGNORECASE) is not None


def advice_or_guide(
    text: str, intent: Intent | None, topic: str | None
) -> Literal["advice", "guide"] | None:
    """Whether a message the model read as `intent` is a question about a place after all, for
    the team and the baseline alike. None: the model's reading stands.

    An advice question is the official page's, whatever it was read as (owner, 26 Dec 2026: "Yes,
    always GOV.UK"), but never a message that plans a trip, which may use these words in
    passing. "What's Lisbon like
    for food?" asks what the place is like, which the travel guide answers, though its topic is
    also one the web search takes (#438) or none at all. Drinking water is the web search's
    (decision 0019), as are the other topics in ADVICE_WORD_TOPICS."""
    if intent is None or intent == "plan_trip" or topic in ADVICE_WORD_TOPICS:
        return None
    if intent in MISREAD_INTENTS:
        clear = asks_clear_advice(
            text,
            fares=intent == "fares_and_transport",
            plan=intent == "itinerary",
            somewhere=intent != "not_travel"
            or bool(places_in(text, any_case=True))
            or _says_there(text),
        )
        return "advice" if clear else None
    if asks_advice(text):
        return "advice"
    liked = asks_what_it_is_like(text) and (topic is None or topic in GUIDE_TOPICS)
    return "guide" if liked and intent == "unsupported_travel" else None


def question_asked(text: str, places: PlaceState) -> str:
    """The question a message asks: its own words, but for a pick from "which one do you mean?",
    the question that was waiting for it."""
    choices = places.choices
    if choices is None or choices.sets_place:
        return text
    option = pick_place(text, choices)
    if option is None or option.place is None:
        return text
    return places.asked_about or text


# What the trace says for each fact looked up, and for the travel guide.
CHECKED: dict[Looked, str] = {
    "map": "Checked the map of {name}",
    "place_intro": "Read about {name}",
    "climate_chart": "Checked typical weather for {name}",
    "sea_conditions": "Checked the sea near {name}",
    "daylight": "Checked daylight in {name}",
    "time_difference": "Checked the time difference for {name}",
    "public_holidays": "Checked public holidays in {name}",
    "money": "Checked money in {name}",
    "advice_card": "Checked travel advice for {name}",
    "guide": "Checked the travel guide to {name}",
}
COULD_NOT_GET: dict[Looked, str] = {
    "map": "Couldn't get the map of {name}",
    "place_intro": "Couldn't get an introduction to {name}",
    "climate_chart": "Couldn't get typical weather for {name}",
    "sea_conditions": "Couldn't get the sea temperature for {name}",
    "daylight": "Couldn't get daylight times for {name}",
    "time_difference": "Couldn't get the time difference for {name}",
    "public_holidays": "Couldn't get public holidays for {name}",
    "money": "Couldn't get an exchange rate for {name}",
    "advice_card": "Couldn't get travel advice for {name}",
    "guide": "Couldn't read the travel guide to {name}",
}


def checked_lines(asked: Sequence[tuple[Looked, bool]], place: TripPlace) -> tuple[str, ...]:
    """One line for each fact looked up: "Checked ..." only when it was found."""
    lines = (
        (CHECKED[kind] if got else COULD_NOT_GET[kind]).format(name=place.name)
        for kind, got in asked
    )
    return tuple(dict.fromkeys(lines))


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
                "research": Step("research", self._research),
                "decline": Step("decline", self._decline),
                "not_yet": Step("not_yet", self._not_yet),
                "clarify": Step("clarify", self._clarify),
                "place": Step("place", self._place),
            },
            route_of=lambda routed: routed.route,
            default="clarify",
        )

    async def run(self, turn: Turn) -> AsyncIterator[GraphEvent]:
        """The graph's events: each step starting and finishing, then the `Reply` as output."""
        async for event in self._graph.run(turn):
            if event.kind == "output":
                event = replace(event, value=behind_its_question(event.value, turn.brief))
            yield event

    async def _classify(self, turn: Turn) -> Routed:
        routed = await self._route(turn)
        if turn.routed is not None:
            await turn.routed(routed.route)
        return routed

    def _place_answer(self, turn: Turn) -> PlaceAnswer | None:
        """A message about the trip's place that code can read, or None."""
        places = turn.places
        if places.offer is not None and places.offer.place is not None:
            read = read_answer(turn.text, places.offer)
            if read is not None and read.kind == "yes":
                return PlaceAnswer("yes", places.offer.place, rest=read.rest)
            if read is not None:
                return PlaceAnswer("no", refused=(places.offer.place,))
        if places.choices is not None:
            option = pick_place(turn.text, places.choices)
            if option is not None and option.place is None:
                offered = tuple(o.place for o in places.choices.options or [] if o.place)
                return PlaceAnswer("no", refused=offered)
            if option is not None:
                return PlaceAnswer("yes" if places.choices.sets_place else "name", option.place)
        named = named_place(turn.text, places.offered)
        if named is not None:
            current = places.current
            if current is not None and same_place(current, named.place):
                return PlaceAnswer("yes", named.place)  # "already about", nothing written
            # Only "use <place>", on a trip with no place, sets it without a new offer.
            direct = named.use and not named.said_yes and current is None
            return PlaceAnswer("yes" if direct else "again", named.place)
        open_place = places.offer.place if places.offer is not None else None
        if open_place is not None and leads_with_yes(turn.text):
            return PlaceAnswer("again", open_place)
        if places.asked_town:
            return town_answer(turn.text, places, turn.today)
        return None

    async def _route(self, turn: Turn) -> Routed:
        answer = self._place_answer(turn)
        if answer is not None:
            return Routed(turn, "place", answer=answer)
        picked = match_choice(turn.text, turn.brief.pending_choices)
        if picked is not None:
            return Routed(turn, "brief", intent="plan_trip", picked=picked)
        if turn.brief.brief_state == "waiting" and is_confirmation(turn.text):
            return Routed(turn, "brief", intent="plan_trip", confirm=True)
        classified = await self._team.classify(turn.text, turn.history)
        result = classified.result
        if not result.confident or result.intent is None:
            return Routed(turn, "clarify")
        intent, topic = result.intent, classified.topic
        asks = classified.places
        unnamed = False
        read = advice_or_guide(turn.text, intent, topic)
        if read is not None:
            if intent in MISREAD_INTENTS:
                # Only a place code reads in the message is answered about, never the trip's:
                # "no place" and "a place code can't read" look the same.
                asks = tuple(PlaceAsk(name=name) for name in places_in(turn.text))
                unnamed = not destinations(asks, turn.text)
            intent, topic = "destination_facts", None
        route: Route = {  # type: ignore[assignment]
            "plan_trip": "brief",
            "not_travel": "decline",
            "unsupported_travel": "search",
            "destination_facts": "research",
        }.get(intent, "not_yet")
        return Routed(turn, route, intent=intent, places=asks, topic=topic, unnamed=unnamed)

    async def _brief(self, routed: Routed) -> Reply:
        turn = routed.turn
        # A bare name after "which town?" is that town, never a departure airport.
        a_town = turn.places.asked_town and any(
            fold(a.name) == fold(turn.text) for a in routed.places
        )
        if routed.picked is not None:
            extracted = Extracted(origin=Found(routed.picked))
        elif routed.confirm:
            extracted = Extracted(confirms=True)
        elif a_town:
            extracted = Extracted()
        else:
            asked = any(t.role == "layover" for t in turn.history)
            last = brief_agent.last_question(turn.brief, asked)
            if turn.places.offer is not None:
                last = turn.places.offer.question
            extracted = await self._team.extract(turn.text, turn.brief, last)
        asks = without_departure(routed.places, turn.text, extracted.origin)
        # After the places are read: a question asked again is no departure just said.
        if extracted.origin is None and routed.picked is None and not routed.confirm:
            extracted = replace(
                extracted, origin=reopened(turn.brief, turn.places, turn.text).origin
            )
        question = question_about(asks, turn.places, routed.intent or "plan_trip")
        if question is not None:
            return with_brief(question, turn.brief, extracted, turn.today, turn.places)
        return brief_reply(turn.brief, extracted, turn.places.current, turn.today)

    async def _place(self, routed: Routed) -> Reply:
        turn = routed.turn
        if routed.answer is None:
            raise ValueError("the place step needs an answer about the place")
        choices = turn.places.choices
        picked = routed.answer
        if picked.kind == "name" and choices and choices.search_topic and picked.place:
            # The place question came from a web search: the pick runs it, with no offer, as a
            # search that needs no question has none.
            query = search_after_pick(picked.place, choices.search_topic)
            return Reply(CANT_HELP_TEXT) if query is None else await self._run_search(turn, query)
        return await answer_reply(
            routed.answer,
            turn.brief,
            turn.places,
            turn.today,
            self._team.extract,
            lambda place: self._ask(turn, question_asked(turn.text, turn.places), place),
        )

    async def _ask(self, turn: Turn, question: str, place: TripPlace) -> Reply:
        """The research agent's answer about `place`."""
        if self._team.research is None:
            return Reply(CANT_HELP_TEXT)
        current = turn.places.current
        saved = turn.saved if current is not None and same_place(current, place) else ()
        asked: list[tuple[Looked, bool]] = []
        reply = await self._team.research(
            question,
            place,
            travel_time(turn.brief.when, turn.today),
            saved,
            turn.history,
            turn.today,
            lambda kind, got: asked.append((kind, got)),
        )
        return replace(reply, checked=checked_lines(asked, place))

    async def _advise(self, turn: Turn, question: str, place: TripPlace) -> Reply:
        """The official page's answer about `place`."""
        if self._team.advise is None:
            return Reply(CANT_HELP_TEXT)
        asked: list[tuple[Looked, bool]] = []
        reply = await advised(
            question,
            place,
            advise=self._team.advise,
            on_tool=lambda kind, got: asked.append((kind, got)),
        )
        return replace(reply, checked=checked_lines(asked, place))

    async def _research(self, routed: Routed) -> Reply:
        """A question about a place. Nothing about the trip changes; an offer of the place may
        follow the answer."""
        turn = routed.turn
        if routed.unnamed:
            return linked(which_reply(WHICH_PLACE_TEXT))
        asks = destinations(routed.places, turn.text)
        # A town named after "many places called ..." is asked the earlier question.
        # Only for a place the classifier read: "Nice" alone may be a word.
        text = (earlier_question(turn.text, turn.places) if asks else None) or turn.text
        # An entry or safety question is never answered for a guessed country.
        advice = asks_advice(text)
        target = asked_place(asks, turn.places, advice=advice, message=turn.text)
        reply = Reply("")
        if isinstance(target, TripPlace):
            reply = await self._ask(turn, text, target)
            if not advice and is_advice(reply):
                # The model said so where code did not: the name is read again as advice's.
                advice = True
                meant = asked_place(asks, turn.places, advice=True, message=turn.text)
                if isinstance(meant, Reply):
                    target = meant
                elif not same_advice(target, meant):
                    target, reply = meant, await self._advise(turn, text, meant)
        if isinstance(target, Reply):
            reply = linked(target) if advice else target
            if any(isinstance(widget, Choices) for widget in reply.widgets):
                # "Which one do you mean?": the answer follows the pick.
                return reply
        question = question_about(asks, turn.places, "destination_facts")
        if question is not None and advice and another_page(asks, turn.places.current, target):
            question = None
        if question is not None:
            return with_answer(reply, question, turn.brief)
        if not reply.text:
            return replace(reply, text=NO_SUCH_PLACE_TEXT)
        return reply

    async def _search(self, routed: Routed) -> Reply:
        turn = routed.turn
        if self._team.search is None or turn.trip_id is None:
            return Reply(CANT_HELP_TEXT)
        # Only a query built from the place and topic lists is searched (INTENT-05).
        query = search_for(routed.places, routed.topic, turn.places.current)
        if isinstance(query, Choices):
            return Reply("", [query])
        if isinstance(query, NotSearchable):
            if query.reason == "which_country":
                return Reply(WHICH_COUNTRY_TEXT.format(name=query.name))
            if query.reason == "two_places":
                return Reply(ONE_PLACE_TEXT)
            return Reply(CANT_HELP_TEXT)
        return await self._run_search(turn, query)

    async def _run_search(self, turn: Turn, query: SearchQuery) -> Reply:
        if self._team.search is None or turn.trip_id is None:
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
        turn = routed.turn
        intent = routed.intent or "itinerary"
        reply = not_known(intent)
        if intent not in PLANNING:
            return reply
        asks = destinations(routed.places, turn.text)
        question = question_about(asks, turn.places, intent)
        return reply if question is None else with_answer(reply, question, turn.brief)

    async def _clarify(self, routed: Routed) -> Reply:
        # Never the model's question: code writes it, from the traveller's own message.
        turn = routed.turn
        return Reply(clarifying_question(turn.text))
