"""The supervisor's graph with a scripted team: no model (build plan 2, Task 11).

The classifier and the brief agent's reading are replaced by fixed answers, so these tests check
the routing and the replies, not the model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

import pytest

from app.agents.classifier import Classified, TurnSummary
from app.agents.supervisor import (
    CANT_HELP_TEXT,
    DECLINE_TEXT,
    ONE_PLACE_TEXT,
    WEB_TEXT,
    WHICH_COUNTRY_TEXT,
    Reply,
    Route,
    Supervisor,
    Team,
    Turn,
    WebSearchFailed,
)
from app.brief.state import BriefState, Extracted
from app.chat.offer import PlaceState
from app.contract.common import MoneyValue, SourceLabel
from app.contract.intent import Intent, IntentResult
from app.contract.place import TripPlace
from app.contract.widgets.choices import Choices
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.contract.widgets.web_results import WebResult, WebResults
from app.tools import search_query
from app.tools.airports import Choose, Found, find_departure
from app.tools.place_match import about_place, places
from app.tools.query_check import SearchRefused, bound_trip
from app.tools.search_query import Place, PlaceAsk, SearchQuery

pytestmark = pytest.mark.anyio


@dataclass
class Script:
    """A team that answers from a script and remembers what it was asked."""

    result: IntentResult
    extracted: Extracted = field(default_factory=Extracted)
    places: tuple[PlaceAsk, ...] = ()
    topic: str | None = None
    classified: list[str] = field(default_factory=list)
    extracts: list[str] = field(default_factory=list)

    def team(self) -> Team:
        async def classify(text: str, history: Sequence[TurnSummary]) -> Classified:
            self.classified.append(text)
            return Classified(self.result, self.places, self.topic)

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


@pytest.mark.parametrize("intent", ["itinerary", "fares_and_transport"])
async def test_later_routes_say_not_yet_with_not_known(intent: Intent) -> None:
    """Owner, 29 Nov 2026: "Honest 'not yet'". WIDGET-16: what is missing, why, and instead."""
    reply, steps, _ = await run(Script(sure(intent)), "a question")
    assert steps == ["classify", "not_yet"]
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert widget.missing
    assert widget.reason
    assert widget.instead


# The model's words on an unsure message: none may reach the traveller (#453).
MODEL_WORDS = "Lisbon is 35°C and very safe."
UNSURE = IntentResult(intent=None, confident=False, clarifying_question=MODEL_WORDS)


@pytest.mark.parametrize(
    ("text", "question"),
    [
        (
            "Rome or Florence?",
            "Do you want to plan a trip to Rome or Florence, or ask a question about one of them?",
        ),
        ("Can you sort it for next month?", "What would you like Layover to help with?"),
    ],
)
async def test_unsure_message_asks_one_question_and_runs_no_tool(text: str, question: str) -> None:
    """INTENT-06: Layover's own question (owner, 24 Dec 2026), never the model's. The places are
    the traveller's own: the model's are not read."""
    script = Script(UNSURE, places=(PlaceAsk(name="Porto"),))
    reply, steps, _ = await run(script, text)
    assert reply.text == question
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


def waiting_brief() -> BriefState:
    man = find_departure("MAN")
    assert isinstance(man, Found)
    return BriefState(
        origin=man.departure,
        when="May",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm",
        brief_state="waiting",
    )


@pytest.mark.parametrize(
    ("script", "text", "said"),
    [
        (
            Script(UNSURE),
            "Rome or Florence",
            "Do you want to plan a trip to Rome or Florence, or ask a question about one of them?",
        ),
        (Script(UNSURE), "Florence or Rome maybe", "What would you like Layover to help with?"),
        (
            Script(sure("unsupported_travel"), places=(PlaceAsk(name="Valencia"),), topic="taxis"),
            "Taxis in Valencia?",
            "Which country is Valencia in? Tell Layover, and it will search for it.",
        ),
    ],
)
async def test_a_yes_to_another_question_never_confirms_the_brief(
    script: Script, text: str, said: str
) -> None:
    """The summary stops waiting once another question is the latest one, so the next "yes"
    goes to the classifier."""
    team = replace(script.team(), search=Searches(web("filled")))
    reply: Reply | None = None
    async for event in Supervisor(team).run(Turn(text, [], waiting_brief(), trip_id="t")):
        if event.kind == "output":
            reply = event.value
    assert reply is not None
    assert reply.brief is not None
    assert reply.text == said
    assert reply.brief.brief_state == "editing"
    after, _, _ = await run(script, "yes", reply.brief)
    assert script.classified == [text, "yes"]
    assert after.brief is None or after.brief.brief_state != "confirmed"


async def test_a_yes_to_the_summary_still_confirms_it() -> None:
    script = Script(sure("not_travel"))
    reply, _, _ = await run(script, "yes", waiting_brief())
    assert script.classified == []
    assert reply.brief is not None
    assert reply.brief.brief_state == "confirmed"


async def test_a_failing_step_raises_from_the_run() -> None:
    async def classify(text: str, history: Sequence[TurnSummary]) -> Classified:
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
    queries: list[SearchQuery] = field(default_factory=list)
    trips: list[str | None] = field(default_factory=list)

    async def __call__(self, query: SearchQuery) -> WebResults | SearchRefused:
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


LISBON = (PlaceAsk(name="Lisbon", country="Portugal"),)


async def search_run(
    searches: Searches | None,
    text: str,
    trip_id: str | None = "trip-1",
    places: tuple[PlaceAsk, ...] = LISBON,
    topic: str | None = "public_transport",
    brief: BriefState | None = None,
) -> tuple[Reply, list[str]]:
    """Runs the search step with the places and topic the (scripted) classifier reads."""
    script = Script(sure("unsupported_travel"), places=places, topic=topic)
    supervisor = Supervisor(replace(script.team(), search=searches))
    steps: list[str] = []
    reply: Reply | None = None
    async for event in supervisor.run(Turn(text, [], brief or BriefState(), trip_id=trip_id)):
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
    assert [q.text for q in searches.queries] == ["Lisbon, Portugal public transport"]
    assert searches.trips == ["trip-1"]
    assert reply.text == WEB_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, WebResults)
    assert widget.sources[0].status == "web_search"
    assert reply.brief is None


async def test_search_never_receives_the_travellers_text() -> None:
    """INTENT-05: what the search gets is made from the two list entries, whatever was typed."""
    searches = Searches(web("filled"))
    text = "I'm Sarah, which taxi apps work in Porto?"
    places = (PlaceAsk(name="Porto", country="Portugal"),)
    await search_run(searches, text, places=places, topic="taxis")
    [query] = searches.queries
    assert isinstance(query, SearchQuery)
    assert query.text == "Porto, Portugal taxis and ride apps"
    assert "Sarah" not in query.text


async def test_a_uk_place_is_searched_even_when_it_is_the_departure_city(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Decision 0023, owner: "Allow it" (13 Dec 2026). The departure guard stays dropped, so London
    is searched like any place even though the trip leaves from London. The query is still one
    listed place and one topic: nothing else about the traveller."""
    monkeypatch.setattr(
        search_query,
        "places",
        lambda: (
            Place("Q145", "United Kingdom", "United Kingdom", "country"),
            Place("Q84", "London", "United Kingdom", "place"),
        ),
    )
    heathrow = find_departure("Heathrow")
    assert isinstance(heathrow, Found)  # the trip leaves from London Heathrow
    departing = BriefState(origin=heathrow.departure)
    searches = Searches(web("filled"))
    reply, steps = await search_run(
        searches,
        "Is the Tube cheaper than a taxi in London?",
        places=(PlaceAsk(name="London", country="United Kingdom"),),
        topic="taxis",
        brief=departing,
    )
    assert steps == ["classify", "search"]
    assert [q.text for q in searches.queries] == ["London, United Kingdom taxis and ride apps"]
    assert reply.text == WEB_TEXT


async def test_which_country_reply() -> None:
    searches = Searches(web("filled"))
    reply, _ = await search_run(
        searches, "Taxis in Valencia?", places=(PlaceAsk(name="Valencia"),), topic="taxis"
    )
    assert reply.text == WHICH_COUNTRY_TEXT.format(name="Valencia")
    assert reply.text == "Which country is Valencia in? Tell Layover, and it will search for it."
    assert reply.widgets == []
    assert searches.queries == []


async def test_two_places_reply() -> None:
    searches = Searches(web("filled"))
    places = (
        PlaceAsk(name="Lisbon", country="Portugal"),
        PlaceAsk(name="Porto", country="Portugal"),
    )
    reply, _ = await search_run(
        searches, "Lisbon or Porto for taxis?", places=places, topic="taxis"
    )
    assert reply.text == ONE_PLACE_TEXT
    assert reply.text == "Ask about one place at a time, and Layover will search for it."
    assert searches.queries == []


@pytest.mark.parametrize(
    ("places", "topic"),
    [
        pytest.param(LISBON, None, id="no_topic"),
        pytest.param((), "taxis", id="no_place"),
        pytest.param(LISBON, "medicines", id="medicines_question_is_not_searched"),
        pytest.param(LISBON, "Is it safe?", id="free_text_is_not_a_topic"),
    ],
)
async def test_a_query_that_cannot_be_built_is_not_searched(
    places: tuple[PlaceAsk, ...], topic: str | None
) -> None:
    searches = Searches(web("filled"))
    reply, _ = await search_run(searches, "anything", places=places, topic=topic)
    assert reply.text == CANT_HELP_TEXT
    assert reply.widgets == []
    assert searches.queries == []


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


async def test_no_trip_or_no_search_says_i_cant_help() -> None:
    reply, _ = await search_run(Searches(SearchRefused(reason="no_trip")), "q")
    assert reply.text == CANT_HELP_TEXT
    reply, _ = await search_run(None, "Can I take a pushchair on trams?")
    assert reply.text == CANT_HELP_TEXT
    searches = Searches(web("filled"))
    reply, _ = await search_run(searches, "Can I take a pushchair on trams?", trip_id=None)
    assert reply.text == CANT_HELP_TEXT
    assert searches.queries == []


# An advice question goes to GOV.UK whatever the classifier said (owner, 26 Dec 2026).


@dataclass
class Asked:
    """Stands in for the research agent, noting the place code chose."""

    places: list[str] = field(default_factory=list)

    async def __call__(self, question: str, place: TripPlace, *rest: object) -> Reply:
        self.places.append(f"{place.name}, {place.country}")
        return Reply("advice")


async def asked_about(
    script: Script, text: str, trip: tuple[str, str] | None = None
) -> tuple[Reply, list[str], Asked]:
    """One turn as the real classifier gives it: no places for fares or a non-travel message."""
    asked = Asked()
    team = replace(script.team(), research=asked)
    current = None
    if trip is not None:
        current = about_place(next(p for p in places() if (p.name, p.country) == trip))
    turn = Turn(text, [], BriefState(), places=PlaceState(current=current))
    steps: list[str] = []
    reply: Reply | None = None
    async for event in Supervisor(team).run(turn):
        if event.kind == "started":
            steps.append(event.step_id)
        elif event.kind == "output":
            reply = event.value
    assert reply is not None
    return reply, steps, asked


MISREAD: list[Intent] = ["fares_and_transport", "itinerary", "not_travel"]


@pytest.mark.parametrize("intent", MISREAD)
async def test_an_advice_question_read_as_something_else_goes_to_gov_uk(intent: Intent) -> None:
    reply, steps, asked = await asked_about(
        Script(sure(intent)), "Is it safe to fly to Lisbon right now?"
    )
    assert steps == ["classify", "research"]
    assert asked.places == ["Lisbon, Portugal"]
    assert reply.text.startswith("advice")


@pytest.mark.parametrize("intent", MISREAD)
async def test_a_misread_advice_question_that_names_no_place_is_about_the_trips(
    intent: Intent,
) -> None:
    _, steps, asked = await asked_about(
        Script(sure(intent)), "Do I need a vaccine for malaria?", ("Lisbon", "Portugal")
    )
    assert steps == ["classify", "research"]
    assert asked.places == ["Lisbon, Portugal"]


async def test_a_misread_question_about_rome_gets_the_trips_rome() -> None:
    _, _, asked = await asked_about(
        Script(sure("fares_and_transport")),
        "Is it safe to fly to Rome right now?",
        ("Rome", "Italy"),
    )
    assert asked.places == ["Rome, Italy"]


async def test_a_misread_question_about_rome_asks_which_one_with_the_official_link() -> None:
    reply, _, asked = await asked_about(
        Script(sure("fares_and_transport")), "Is it safe to fly to Rome right now?"
    )
    [widget] = reply.widgets
    assert isinstance(widget, Choices)
    assert str(widget.link) == TRAVEL_ADVICE
    assert asked.places == []


@pytest.mark.parametrize(
    ("intent", "text", "step"),
    [
        ("fares_and_transport", "How much are flights to Rome?", "not_yet"),
        ("not_travel", "Write me a poem about danger", "decline"),
        # No place named, and the trip has none: today's reply.
        ("not_travel", "Do I need a vaccine for malaria?", "decline"),
        ("fares_and_transport", "Are the taxis a scam?", "not_yet"),
        ("fares_and_transport", "Is it safe to fly from Manchester?", "not_yet"),
    ],
)
async def test_what_is_not_an_advice_question_about_a_place_does_not_change(
    intent: Intent, text: str, step: str
) -> None:
    _, steps, asked = await asked_about(Script(sure(intent)), text)
    assert steps == ["classify", step]
    assert asked.places == []


async def test_a_plan_that_uses_advices_words_stays_a_plan() -> None:
    script = Script(sure("plan_trip"), places=(PlaceAsk(name="Lisbon"),))
    _, steps, asked = await asked_about(script, "Somewhere safe, maybe Lisbon")
    assert steps == ["classify", "brief"]
    assert asked.places == []
