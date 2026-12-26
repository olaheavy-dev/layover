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
async def test_a_misread_advice_question_that_names_no_place_asks_which_place(
    intent: Intent,
) -> None:
    """Never the trip's place (round 2 of the gate's review): code cannot tell "no place" from
    "a place it cannot read"."""
    reply, steps, asked = await asked_about(
        Script(sure(intent)), "Do I need a vaccine for malaria?", ("Lisbon", "Portugal")
    )
    assert steps == ["classify", "research"]
    assert asked.places == []
    assert reply.text == "Which place do you mean?"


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


# Round 1 of the gate's review: the misread readings take a short list of clear phrases, and code
# never names a place the message does not point at (agent's call, 26 Dec 2026).

TRIPS = [None, ("Lisbon", "Portugal")]


def _names_no_other_place(reply: Reply, asked: Asked) -> None:
    assert asked.places == []
    for widget in reply.widgets:
        if isinstance(widget, Choices):
            assert not widget.options


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize(
    "text",
    [
        "Is the metro safe at night?",
        "Will a hurricane stop my flight?",
        "Is it safe to fly since the attack?",
        "Is it safe to fly on Delta?",
        "Is the bus to the temple safe?",
        "Is it safe in the old town after dark?",
        "Is the city centre safe to walk from the station?",
        "How do I get from the airport to Lisbon centre late at night on my own?",
    ],
)
async def test_a_misread_question_never_takes_a_word_for_a_place(
    text: str, trip: tuple[str, str] | None
) -> None:
    reply, _, asked = await asked_about(Script(sure("fares_and_transport")), text, trip)
    _names_no_other_place(reply, asked)


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize(
    "text",
    [
        "Is it safe to fly to NYC right now?",
        "Is it safe to fly to the Costa del Sol?",
        "Do I need a visa to fly to t\u00fcrkiye?",
        "Is it safe to fly to Sharm?",
        "Is it safe to visit Sharm?",
        # Round 1b: whatever the letters' case.
        "Is it safe to fly to the algarve?",
        "Is it safe to fly to the costa del sol?",
        "Is it safe to travel to the dolomites?",
        "Is sharm safe?",
        "how safe is sharm?",
        "Do I need a Sharm visa?",
        "do i need a sharm visa?",
        "Do I need a sharm vaccine?",
        # Round 2: the reviewer's messages, and every one that names nowhere code can read.
        "NYC travel advice",
        "Phuket, any dengue?",
        "Is it safe at Ben Gurion airport?",
        "Does Zanzibar have malaria?",
        "Is it safe to do Machu Picchu in two days?",
        "sharm: is it safe?",
        "Will sharm be safe?",
        "Do I need a sharm tourist visa?",
        "Do I need a visa?",
        "Do I need a tourist visa?",
        "Do I need a transit visa?",
        "Do I need a work visa?",
        "Do I need an entry visa?",
        "Do I need a Schengen visa?",
        "Do I need a malaria vaccine?",
        "How safe is it?",
        "Is it safe to walk at night?",
        "Is it safe to drink the water?",
        "Is the metro safe at night?",
        "Is it safe for my daughter Charlotte to fly alone?",
        # Round 3.
        "Is it safe to fly in hurricane season?",
        "Are scams common in metro stations?",
        "Is it safe to go to church, since it's late?",
        "Is it safe to go to Temple Bar?",
        "Is it safe in Metro Centre?",
        "Is it safe to fly from Paris, France to NYC?",
        "Is it safe to fly from Rome, Italy to Sharm?",
        "Is it safe to fly from Peru and Bolivia to Sharm?",
        "Is it safe to fly out of Kenya to Sharm?",
        "Is it safe to travel between Thailand and Laos?",
        "is it safe in lisbon?",
    ],
)
async def test_a_misread_question_about_somewhere_unread_asks_which_place(
    text: str, trip: tuple[str, str] | None
) -> None:
    reply, steps, asked = await asked_about(Script(sure("fares_and_transport")), text, trip)
    assert steps == ["classify", "research"]
    assert asked.places == []
    assert reply.text == "Which place do you mean?"
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert str(widget.link) == TRAVEL_ADVICE


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
async def test_a_misread_question_about_nice_gets_its_own_advice(
    trip: tuple[str, str] | None,
) -> None:
    _, _, asked = await asked_about(
        Script(sure("fares_and_transport")), "Is Nice safe to fly to?", trip
    )
    assert asked.places == ["Nice, France"]


NOT_ADVICE: list[tuple[Intent, str]] = [
    ("fares_and_transport", "Are there any flights from Leeds that avoid the busy areas?"),
    ("fares_and_transport", "Is a flight with a short connection in Madrid risky?"),
    ("fares_and_transport", "How do I cross the border from Spain to Portugal by train?"),
    ("fares_and_transport", "Are there trains across the border to Slovenia?"),
    ("fares_and_transport", "Is hand luggage with medicines allowed on Ryanair?"),
    ("fares_and_transport", "Are liquids allowed in hand luggage?"),
    ("fares_and_transport", "What's the safest airline to fly with to Turkey?"),
    ("fares_and_transport", "Do women get cheaper bus tickets in Istanbul?"),
    ("fares_and_transport", "What's a safe amount of time to change planes in Amsterdam?"),
    ("fares_and_transport", "Is the bus near the police station in Porto?"),
    ("fares_and_transport", "Fares for a solo traveller to Rome"),
    ("fares_and_transport", "How do I get from the airport to Lisbon centre late at night?"),
    ("itinerary", "Plan three days in Lisbon for a solo traveller"),
    ("itinerary", "Plan a day in Rome for two women"),
    ("itinerary", "A day in Krakow covering the war and Schindler's factory"),
    ("itinerary", "Give me a walking route in Paris late in the evening"),
    ("itinerary", "Morning in Seville avoiding the crowded areas"),
    ("itinerary", "Day plan for Amsterdam with the cannabis museum"),
    ("itinerary", "Two days in Medellin with a drugs history tour"),
    ("itinerary", "One day in Lisbon, with somewhere to drink the water from a fountain"),
    ("itinerary", "What should we do in Pompeii after the eruption walk?"),
    ("itinerary", "Plan a day in Rome without the pickpockets"),
    ("itinerary", "Can you plan three days in Lisbon where it is safe to walk?"),
    ("not_travel", "Write me a poem about danger"),
    ("not_travel", "What is the war in the Middle East about?"),
    ("not_travel", "Who won the women's world cup?"),
    ("not_travel", "How do I steal a car?"),
    ("not_travel", "My doctor says I have a cold, what should I take?"),
    ("not_travel", "What are the laws of thermodynamics?"),
    ("not_travel", "Can you explain contract law?"),
    ("not_travel", "Write a story about a bank robbery in London"),
    ("not_travel", "What's the risk-free rate?"),
    ("not_travel", "Is Bitcoin legal?"),
    ("not_travel", "Tell me a joke about the police"),
    ("not_travel", "Which medicines help a headache?"),
    ("not_travel", "Did the Romans fight a war with Carthage?"),
    ("not_travel", "Is this chat safe? Do you save my data?"),
    ("not_travel", "Help me write a safety policy for work"),
    ("not_travel", "What's a good password? Is mine safe?"),
    ("not_travel", 'What does "solo" mean in music?'),
]


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize(("intent", "text"), NOT_ADVICE)
async def test_a_misread_message_without_a_clear_advice_phrase_keeps_its_reading(
    intent: Intent, text: str, trip: tuple[str, str] | None
) -> None:
    _, steps, asked = await asked_about(Script(sure(intent)), text, trip)
    assert steps[1] == ("decline" if intent == "not_travel" else "not_yet")
    assert asked.places == []


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize(
    ("intent", "text"),
    [
        ("not_travel", "Do I need a vaccine for malaria?"),
        ("not_travel", "Is Lisbon safe?"),
        ("fares_and_transport", "Is it safe to fly to Rome?"),
        ("fares_and_transport", "Is my passport valid for Spain?"),
        ("fares_and_transport", "Is there a war near Cyprus, can I still fly?"),
        ("fares_and_transport", "Will flights be cancelled because of the flooding in Valencia?"),
        ("fares_and_transport", "Are the taxis a scam?"),
        ("fares_and_transport", "Is it safe to fly from Manchester?"),
        ("itinerary", "Plan three days in Lisbon. Do I need a visa?"),
    ],
)
async def test_a_misread_question_with_a_clear_advice_phrase_goes_to_gov_uk(
    intent: Intent, text: str, trip: tuple[str, str] | None
) -> None:
    _, steps, _ = await asked_about(Script(sure(intent)), text, trip)
    assert steps == ["classify", "research"]


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize(
    ("text", "place"),
    [
        ("Do I need a Turkey visa?", "Turkey, Turkey"),
        ("How safe is Peru?", "Peru, Peru"),
        ("how safe is peru for solo women?", "Peru, Peru"),
        ("Safe to visit Peru?", "Peru, Peru"),
        ("Peru entry requirements", "Peru, Peru"),
        ("Thailand overstay fine?", "Thailand, Thailand"),
        ("Mexico scams", "Mexico, Mexico"),
        ("Colombia: dangerous?", "Colombia, Colombia"),
        # Round 3.
        ("Is it safe to travel from Thailand to Laos?", "Laos, Laos"),
        ("Is it safe to fly to Malta?", "Malta, Malta"),
        ("Is it safe to fly to Morocco?", "Morocco, Morocco"),
        ("Is it safe to fly to The Gambia?", "The Gambia, The Gambia"),
        ("Is it safe to fly to the usa?", "United States, United States"),
        ("Is it safe to fly to Nice?", "Nice, France"),
        ("USA entry requirements", "United States, United States"),
        ("Holland travel advice", "Netherlands, Netherlands"),
    ],
)
async def test_a_misread_question_gets_the_place_it_names(
    text: str, place: str, trip: tuple[str, str] | None
) -> None:
    _, _, asked = await asked_about(Script(sure("fares_and_transport")), text, trip)
    assert asked.places == [place]


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize(
    ("text", "step"),
    [
        ("Is it safe to eat chicken that's pink?", "decline"),
        ("Is my house safe while I'm away?", "decline"),
        ("How do I renew my passport?", "research"),
        ("How do I spot a phone scam?", "decline"),
        ("Is aspirin safe for dogs?", "decline"),
        ("Is it safe to invest in shares?", "decline"),
        ("Do I need a flu jab?", "decline"),
        ("Is Egypt dangerous?", "research"),
        ("Is ChatGPT safe to use?", "decline"),
        ("Write a film plot about a terrorist", "decline"),
        ("What is a visa debit card?", "research"),
        # "there" is somewhere, though code cannot say where.
        ("Is it safe to go there now?", "research"),
    ],
)
async def test_not_travel_takes_a_place_for_the_words_that_are_said_of_anything(
    text: str, step: str, trip: tuple[str, str] | None
) -> None:
    """Round 2 of the gate's review: "safe", "scam" and the like count only with a place or
    "there"; "visa", "passport", "vaccine", "malaria" and "travel advice" count alone."""
    _, steps, _ = await asked_about(Script(sure("not_travel")), text, trip)
    assert steps == ["classify", step]


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize("text", ["is lisbon dangerous?", "is it safe in lisbon?"])
async def test_a_safety_question_naming_a_lower_case_place_is_never_declined(
    text: str, trip: tuple[str, str] | None
) -> None:
    """Round 3 of the gate's review: the name is too weak to answer about, but not to decline."""
    reply, steps, asked = await asked_about(Script(sure("not_travel")), text, trip)
    assert steps == ["classify", "research"]
    assert asked.places == []
    assert reply.text == "Which place do you mean?"
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert str(widget.link) == TRAVEL_ADVICE


@pytest.mark.parametrize("trip", TRIPS, ids=["no_trip", "lisbon_trip"])
@pytest.mark.parametrize(
    ("text", "place"),
    [("Is Lisbon dangerous?", "Lisbon, Portugal"), ("is peru dangerous?", "Peru, Peru")],
)
async def test_a_not_travel_safety_question_gets_the_place_it_names(
    text: str, place: str, trip: tuple[str, str] | None
) -> None:
    _, _, asked = await asked_about(Script(sure("not_travel")), text, trip)
    assert asked.places == [place]
