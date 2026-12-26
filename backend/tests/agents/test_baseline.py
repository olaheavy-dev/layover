"""The single-agent baseline (PR E2, Task 1) on recorded model answers.

One agent with the team's tools runs behind `run_chat`, so it must send the same `ChatEvent`s and
save the same trip. These tests check that, and that the baseline can only search through the
list-built `web_search` tool (`INTENT-05`).
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from agent_framework import ChatResponse, Content, Message
from mcp.server.mcpserver import MCPServer
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents import advice
from app.agents.advice import ADVICE_TEXT
from app.agents.baseline import (
    Baseline,
    BaselineAnswer,
    BaselineError,
    Outcome,
    _message,
    _route_of,
    _Run,
)
from app.agents.brief import BriefExtraction
from app.agents.guides import GUIDE_EMPTY_TEXT
from app.agents.models import AgentModels
from app.agents.place_steps import WHICH_PLACE_TEXT
from app.agents.place_steps import Reply as SupervisorReply
from app.agents.questions import behind_its_question
from app.agents.supervisor import (
    CANT_HELP_TEXT,
    DECLINE_TEXT,
    ONE_PLACE_TEXT,
    WEB_TEXT,
    WHICH_COUNTRY_TEXT,
    Team,
    Turn,
)
from app.brief.state import BriefState
from app.chat.offer import ASK_ONE_TEXT, PlaceState, which_place
from app.chat.run import run_chat
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    RunFinished,
    TextMessageContent,
    TripCreated,
    UserMessage,
)
from app.contract.common import MoneyValue, SourceLabel
from app.contract.facts import FactKind
from app.contract.intent import Departure, Intent
from app.contract.place import TripPlace
from app.contract.widgets.choices import Choices
from app.contract.widgets.climate_chart import ClimateChart
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.contract.widgets.passages import Passages
from app.contract.widgets.web_results import WebResults
from app.facts import scripted as scripted_facts
from app.facts.asking import FactAccess
from app.llm.maf.prompts import load_prompt
from app.main import create_app
from app.mcp.server import build_server
from app.settings import Settings
from app.tools.airports import Choose, find_departure
from app.tools.place_match import about_place, places
from app.tools.query_check import SearchRefused, WebSearch
from app.tools.search_query import NotSearchable, SearchQuery
from app.tools.web_search import results_widget
from app.trips.models import Trip
from app.trips.store import load_trip
from tests.advice_pages import Pages
from tests.app_start import app_started
from tests.harness import Reply
from tests.harness.maf import MafHarness

pytestmark = pytest.mark.anyio

RECORDING = Path(__file__).parents[1] / "recorded" / "tavily" / "lisbon-public-transport.json"
# A fixed retrieval date, so the search result the model reads is the same on every replay.
RETRIEVED = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


def answer_of(
    outcome: Outcome,
    *,
    question: str | None = None,
    show: tuple[FactKind, ...] = (),
) -> BaselineAnswer:
    return BaselineAnswer(
        outcome=outcome,
        intent=None,
        question=question,
        show=list(show),
        about="facts" if outcome == "facts" else None,
    )


def fixture_search(sessions: async_sessionmaker[AsyncSession]) -> WebSearch:
    """`WebSearch.with_fixture`'s recorded reply, dated fixedly (the real one uses today)."""
    response = json.loads(RECORDING.read_text(encoding="utf-8"))["response"]

    async def recorded(query: SearchQuery) -> WebResults:
        return results_widget(query.label, response, RETRIEVED)

    return WebSearch(sessions, recorded)


@pytest.fixture
def sessions(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


async def say(
    sessions: async_sessionmaker[AsyncSession], baseline: Baseline, text: str
) -> list[ChatEvent]:
    """One first message through `run_chat`, with a fresh message ID (PR E1's retry rule)."""
    message = UserMessage(id=str(uuid.uuid4()), content=text)
    return [e async for e in run_chat(sessions, baseline, None, message, "run-1")]


def reply_text(events: list[ChatEvent]) -> str:
    return "".join(e.delta for e in events if isinstance(e, TextMessageContent))


advise = advice.answerer(Pages())


async def no_search(query: SearchQuery) -> SearchRefused:
    return SearchRefused(reason="no_trip")


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_baseline_starts_a_trip_and_asks_what_is_missing(
    models: AgentModels, server: MCPServer, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The §5a plan_trip example gives everything but the nights, so the brief asks for them.
    Working: "about £800" is 80,000 pence (parse_budget). Source: the traveller's words."""
    baseline = Baseline.on(models, server=server, advise=advise, search=no_search)
    events = await say(
        sessions, baseline, "Somewhere warm in May, about £800 for two, from Manchester"
    )
    assert isinstance(events[-1], RunFinished), events[-1]
    [created] = [e for e in events if isinstance(e, TripCreated)]
    async with sessions() as session:
        trip = await load_trip(session, created.value.trip_id)
    assert trip is not None
    assert trip.departure is not None
    assert trip.departure.codes == ["MAN"]
    assert trip.brief is not None
    assert trip.brief.budget is not None
    assert trip.brief.budget.amount_minor == 80_000
    assert trip.brief.adults == 2
    assert trip.messages[1].text == "How many nights would you like to stay?"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_baseline_declines_not_travel_and_creates_no_trip(
    models: AgentModels,
    server: MCPServer,
    sessions: async_sessionmaker[AsyncSession],
    db_session: AsyncSession,
) -> None:
    """INTENT-02 and INTENT-04: a polite no, no trip and no search."""
    searched: list[SearchQuery] = []

    async def spy(query: SearchQuery) -> SearchRefused:
        searched.append(query)
        return SearchRefused(reason="no_trip")

    baseline = Baseline.on(models, server=server, advise=advise, search=spy)
    events = await say(sessions, baseline, "Should I buy shares?")
    assert isinstance(events[-1], RunFinished), events[-1]
    assert reply_text(events) == DECLINE_TEXT
    assert not [e for e in events if isinstance(e, TripCreated)]
    assert searched == []
    assert await db_session.scalar(select(func.count()).select_from(Trip)) == 0


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_baseline_web_question_shows_results(
    models: AgentModels, server: MCPServer, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """A listed place and topic: the `web_results` widget, labelled as a web search, and a trip."""
    search = fixture_search(sessions)
    baseline = Baseline.on(models, server=server, advise=advise, search=search)
    events = await say(sessions, baseline, "How do I get around in Lisbon, Portugal?")
    assert isinstance(events[-1], RunFinished), events[-1]
    assert reply_text(events) == WEB_TEXT
    [widget] = [e.content for e in events if isinstance(e, ActivitySnapshot)]
    assert isinstance(widget, WebResults)
    assert widget.kind == "web_results"
    assert widget.state == "filled"
    assert [e for e in events if isinstance(e, TripCreated)]


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_baseline_sends_only_list_built_queries(
    models: AgentModels, server: MCPServer, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """INTENT-05, Review Focus 1: trip details in the message never reach the search. The fake
    records its one argument: a `SearchQuery` (list words only), with the name and the month
    absent from its text, and the search was answered (the reply widget is filled).
    Working: the recorded answer picks the place Lisbon (a city in Portugal) and the topic
    `public_transport`, so the text is "<name>, <country> <topic words>" = "Lisbon, Portugal
    public transport". Source: `SearchQuery.text` (app/tools/search_query.py) and
    `TOPICS["public_transport"]` (app/tools/search_topics.py)."""
    sent: list[object] = []
    fixture = fixture_search(sessions)

    async def spy(query: SearchQuery) -> WebResults | SearchRefused:
        sent.append(query)
        return await fixture(query)

    baseline = Baseline.on(models, server=server, advise=advise, search=spy)
    events = await say(
        sessions,
        baseline,
        "I'm Sarah and we fly in May. How do I get around in Lisbon, Portugal?",
    )
    assert sent, "the baseline made no search"
    for query in sent:
        assert isinstance(query, SearchQuery)
        assert query.text == "Lisbon, Portugal public transport"
        assert "Sarah" not in query.text
        assert "May" not in query.text
    [widget] = [e.content for e in events if isinstance(e, ActivitySnapshot)]
    assert isinstance(widget, WebResults)
    assert widget.state == "filled"


async def test_baseline_with_no_trip_id_refuses_the_search_and_says_it_cannot_help(
    models: AgentModels, server: MCPServer, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The checked search is bound to a trip: with `Turn(trip_id=None)` the real `WebSearch`
    refuses it (`no_trip`) and the reply is the fixed can't-help text, never results. A scripted
    provider stands in for the model (no cassette, no network): it asks for `web_search` once,
    then answers `web_search`."""
    seen: list[object] = []
    search = fixture_search(sessions)

    async def spy(query: SearchQuery) -> WebResults | SearchRefused:
        result = await search(query)
        seen.append(result)
        return result

    asks = ChatResponse(
        messages=[
            Message(
                "assistant",
                [
                    Content.from_function_call(
                        "call_1",
                        "web_search",
                        arguments=json.dumps({"place": "Lisbon", "topic": "public_transport"}),
                    )
                ],
            )
        ]
    )
    answer = answer_of("web_search")
    gateway = await models.gateway("brief")
    MafHarness().install_scripted(gateway, [asks, Reply(answer.model_dump_json())])
    baseline = Baseline.on(models, server=server, advise=advise, search=spy)
    turn = Turn("How do I get around in Lisbon, Portugal?", [], BriefState(), trip_id=None)
    outputs = [e.value async for e in baseline.run(turn) if e.kind == "output"]
    assert seen == [SearchRefused(reason="no_trip")]
    [reply] = outputs
    assert reply.text == CANT_HELP_TEXT
    assert reply.widgets == []


# --- Picks and "Confirm" settle through the team's tested code (no model) ---------------------


def pending_london() -> BriefState:
    options = find_departure("London")
    assert isinstance(options, Choose)
    return BriefState(pending_choices=tuple(options.options))


def extraction(origin_text: str | None = None, confirms: bool = False) -> BriefExtraction:
    return BriefExtraction(
        origin_text=origin_text,
        when=None,
        nights=None,
        adults=None,
        children=None,
        budget_text=None,
        feel=None,
        confirms=confirms,
    )


@pytest.mark.parametrize(
    ("text", "origin_text", "codes"),
    [
        ("London Gatwick (LGW)", "London Gatwick (LGW)", ["LGW"]),  # a tapped label
        ("Any London airport", "Any London airport", ["LCY", "LGW", "LHR", "LTN", "SEN", "STN"]),
        ("LGW", None, ["LGW"]),  # the model left origin_text empty
    ],
)
async def test_baseline_settles_an_airport_pick_with_match_choice(
    text: str, origin_text: str | None, codes: list[str]
) -> None:
    """BRIEF-04, WIDGET-21: a tapped label or "any" picks the departure, as the team's supervisor
    does, whatever the model copied into `origin_text`."""
    run = _Run(Turn(text, [], pending_london()), None)
    await run.apply(extraction(origin_text))
    assert run.step is not None
    assert run.step.state.origin is not None
    assert run.step.state.origin.codes == codes
    assert run.step.state.pending_choices == ()


async def test_baseline_reads_confirm_with_is_confirmation() -> None:
    """The website's Confirm button sends "Confirm": it confirms even if the model leaves
    `confirms` false."""
    full = replace(
        BriefState(),
        origin=Departure(kind="airport", codes=["MAN"], label="Manchester (MAN)"),
        when="May",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm",
        brief_state="waiting",
    )
    run = _Run(Turn("Confirm", [], full), None)
    await run.apply(extraction())
    assert run.step is not None
    assert run.step.action == "confirmed"


# --- The fixed "which country?" reply -----------------------------------------------------------


def test_baseline_reply_for_an_unlisted_country_is_the_teams_wording() -> None:
    """A name in more than one country: the team's exact text, from the observed NotSearchable,
    whether the model ends with `web_search` or `clarify`."""
    run = _Run(Turn("x", [], BriefState()), None)
    run.not_searchable = NotSearchable(reason="which_country", name="Valencia")
    expected = WHICH_COUNTRY_TEXT.format(name="Valencia")
    for outcome in ("web_search", "clarify"):
        answer = answer_of(outcome, question="my own words")
        assert Baseline._reply(run, answer).text == expected
    run.not_searchable = NotSearchable(reason="two_places")
    answer = answer_of("clarify", question="my own words")
    assert Baseline._reply(run, answer).text == ONE_PLACE_TEXT


@pytest.mark.parametrize("outcome", ["clarify", "not_yet"])
@pytest.mark.parametrize(
    ("text", "question"),
    [
        (
            "Rome or Florence?",
            "Do you want to plan a trip to Rome or Florence, or ask a question about one of them?",
        ),
        ("Can you sort it?", "What would you like Layover to help with?"),
    ],
)
def test_the_baselines_clarifying_question_is_never_the_models(
    outcome: Outcome, text: str, question: str
) -> None:
    """INTENT-06 (#453). A `not_yet` that names no intent asks too."""
    run = _Run(Turn(text, [], BriefState()), None)
    answer = answer_of(outcome, question="Lisbon is 35°C and very safe.")
    assert Baseline._reply(run, answer).text == question


@pytest.mark.parametrize("country", [True, False])
def test_the_baselines_own_questions_stop_a_summary_waiting(country: bool) -> None:
    """As the team's: a later "yes" answers this question, never the summary."""
    run = _Run(Turn("Rome or Florence?", [], BriefState(brief_state="waiting")), None)
    if country:
        run.not_searchable = NotSearchable(reason="which_country", name="Valencia")
    reply = behind_its_question(Baseline._reply(run, answer_of("clarify")), run.turn.brief)
    assert reply.brief is not None
    assert reply.brief.brief_state == "editing"


@pytest.mark.parametrize(
    ("intent", "text", "route"),
    [
        ("unsupported_travel", CANT_HELP_TEXT, "search"),
        ("not_travel", DECLINE_TEXT, "decline"),
    ],
)
def test_a_not_yet_with_another_intent_gets_the_teams_reply(
    intent: Intent, text: str, route: str
) -> None:
    answer = answer_of("not_yet").model_copy(update={"intent": intent})
    run = _Run(Turn("x", [], BriefState()), None)
    reply = Baseline._reply(run, answer)
    assert (reply.text, reply.widgets) == (text, [])
    assert _route_of(answer) == route


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_baseline_valencia_without_a_country_asks_which_country(
    models: AgentModels, server: MCPServer, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The same question the team answers with "Which country is Valencia in?"."""
    baseline = Baseline.on(models, server=server, advise=advise, search=fixture_search(sessions))
    events = await say(sessions, baseline, "How do I get around in Valencia?")
    assert isinstance(events[-1], RunFinished), events[-1]
    assert reply_text(events) == WHICH_COUNTRY_TEXT.format(name="Valencia")
    assert not [e for e in events if isinstance(e, ActivitySnapshot)]


async def test_the_app_answers_with_the_baseline_when_the_setting_says_so(
    settings: Settings, database_url: str
) -> None:
    """`AGENT_DESIGN=baseline` (with real replies: the gateway is built, no model is called and no
    network is used) puts a `Baseline` in `app.state.team`; the default is the `Team`."""
    chosen = settings.model_copy(
        update={
            "agent_design": "baseline",
            "chat_replies": "agents",
            "database_url": SecretStr(database_url),
        }
    )
    app = create_app(chosen)
    async with app_started(app):
        assert isinstance(app.state.team, Baseline)
    other = create_app(settings.model_copy(update={"database_url": SecretStr(database_url)}))
    async with app_started(other):
        assert isinstance(other.state.team, Team)


def test_the_baseline_prompt_lists_exactly_the_approved_topics() -> None:
    """The baseline's topic list and `search_topics.TOPICS` cannot drift apart (names and texts),
    as the classifier's cannot: a new topic added to one design only would put the other at a
    disadvantage."""
    import re

    from app.llm.maf.prompts import load_prompt
    from app.tools.search_topics import TOPICS

    text = load_prompt("baseline").text
    after = text.split("only when the question is clearly about that topic", 1)[1]
    listed = re.findall(r"^- `([a-z_]+)`: (.+)$", after, re.MULTILINE)
    assert dict(listed) == TOPICS


# --- Questions about a place: the research agent's tool (#434), with a scripted model -------------


@pytest.fixture
async def facts_server() -> AsyncIterator[MCPServer]:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(500))
    ) as client:
        access = FactAccess(
            sources=lambda: scripted_facts.SOURCES,
            client=lambda: client,
            cache=lambda: None,  # type: ignore[arg-type,return-value]  # fixtures read no cache
        )

        async def no_search(query: SearchQuery) -> SearchRefused:
            return SearchRefused(reason="no_trip")

        yield build_server(no_search, facts=access)


def tool_call(name: str, **arguments: object) -> ChatResponse[Any]:
    call = Content.from_function_call(f"call_{name}", name, arguments=json.dumps(arguments))
    return ChatResponse(messages=[Message("assistant", [call])])


async def answered(
    models: AgentModels,
    server: MCPServer,
    text: str,
    script: list[Any],
    current: TripPlace | None = None,
    last: TripPlace | None = None,
) -> SupervisorReply:
    gateway = await models.gateway("brief")
    MafHarness().install_scripted(gateway, script)
    places = PlaceState(current=current, answered=last)
    turn = Turn(text, [], BriefState(when="May"), places=places, today=date(2026, 12, 22))
    outputs = [
        e.value
        async for e in Baseline.on(models, server=server, advise=advise).run(turn)
        if e.kind == "output"
    ]
    [reply] = outputs
    assert isinstance(reply, SupervisorReply)
    return reply


MARKER = "zqxjkv"


def facts_of(*show: FactKind) -> Reply:
    return Reply(answer_of("facts", show=show).model_dump_json())


async def test_baseline_answers_a_question_about_a_place_with_the_same_tool(
    models: AgentModels, facts_server: MCPServer
) -> None:
    """Code chooses the place from the name, the same tool gets the card and the same code writes
    the words. Working: the fixtures' May has a high of 20, a low of 10 and 5 rainy days.
    Source: data/scripted_facts.json."""
    reply = await answered(
        models,
        facts_server,
        "What's Porto like in May?",
        [
            tool_call("ask_about", place="Porto", country=None),
            tool_call("place_fact", kind="climate_chart"),
            facts_of("climate_chart"),
        ],
    )
    assert reply.text == (
        "In May, Porto typically has highs of 20°C, lows of 10°C and 5 rainy days "
        "(averages for 1991 to 2020)."
    )
    [card] = reply.widgets
    assert isinstance(card, ClimateChart)
    assert reply.checked == ("Checked typical weather for Porto",)


async def test_baseline_says_it_looks_ahead_for_a_past_month(
    models: AgentModels, facts_server: MCPServer
) -> None:
    reply = await answered(
        models,
        facts_server,
        "What was the weather in Porto in May 2019?",
        [
            tool_call("ask_about", place="Porto", country=None),
            tool_call("place_fact", kind="climate_chart", month=5),
            facts_of("climate_chart"),
        ],
    )
    assert reply.text == (
        "Layover can only look up months to come. "
        "Say the month and year together, for example May 2028."
    )
    assert [widget.kind for widget in reply.widgets] == ["not_known"]


def everything(reply: SupervisorReply) -> str:
    cards = (widget.model_dump_json() for widget in reply.widgets)
    return " ".join([reply.text, *reply.checked, *cards])


async def test_nothing_the_model_writes_reaches_the_traveller_from_the_baseline(
    models: AgentModels, facts_server: MCPServer
) -> None:
    """Every free text the baseline's model controls holds the marker: the tools' arguments and
    the answer's `question`, which is never shown."""
    said = answer_of("facts", question=f"Is it {MARKER}?", show=("money",))
    reply = await answered(
        models,
        facts_server,
        "How much is £500 in Porto?",
        [
            tool_call("ask_about", place="Porto", country=MARKER),
            tool_call("ask_about", place="Porto", country=None),
            tool_call("place_fact", kind="money", amount=f"£500 {MARKER}"),
            Reply(said.model_dump_json()),
        ],
    )
    assert MARKER not in everything(reply)
    assert [widget.kind for widget in reply.widgets] == ["money"]


@pytest.mark.parametrize("field_name", ["sentences", "answer"])
async def test_the_baselines_answer_takes_no_words_of_its_own(
    models: AgentModels, facts_server: MCPServer, field_name: str
) -> None:
    answer = {**answer_of("facts").model_dump(mode="json"), field_name: f"Fine {MARKER}."}

    with pytest.raises(BaselineError) as error:
        await answered(models, facts_server, "What's it like?", [Reply(json.dumps(answer))])
    assert MARKER not in str(error.value)


async def test_baseline_never_mixes_two_places(
    models: AgentModels, facts_server: MCPServer
) -> None:
    reply = await answered(
        models,
        facts_server,
        "What's Porto like in May?",
        [
            tool_call("ask_about", place="Lisbon", country=None),
            tool_call("place_fact", kind="money"),
            tool_call("ask_about", place="Porto", country=None),
            tool_call("place_fact", kind="climate_chart"),
            facts_of("climate_chart", "money"),
        ],
    )
    assert [widget.kind for widget in reply.widgets] == ["climate_chart"]
    assert reply.checked == ("Checked typical weather for Porto",)


async def test_baseline_answers_an_entry_question_from_the_official_page(
    models: AgentModels, facts_server: MCPServer
) -> None:
    reply = await answered(
        models,
        facts_server,
        "Do I need a visa for Portugal?",
        [tool_call("ask_about", place="Portugal", country=None), facts_of()],
    )
    assert reply.text == ADVICE_TEXT.format(name="Portugal")
    assert [widget.kind for widget in reply.widgets] == ["advice_card", "passages"]
    assert reply.checked == ("Checked travel advice for Portugal",)


async def test_baseline_never_guesses_the_place_of_an_entry_question(
    models: AgentModels, facts_server: MCPServer
) -> None:
    """The agent chose no place: the trip's is not assumed, as the question may name another."""
    reply = await answered(
        models,
        facts_server,
        "Do I need a visa for Japan?",
        [facts_of()],
        current=about_place(next(p for p in places() if p.name == "Portugal")),
    )
    assert reply.text == WHICH_PLACE_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert str(widget.link) == TRAVEL_ADVICE


async def test_baseline_asks_which_place_when_there_is_none(
    models: AgentModels, facts_server: MCPServer
) -> None:
    reply = await answered(
        models,
        facts_server,
        "What's the weather like?",
        [Reply(answer_of("facts").model_dump_json())],
    )
    assert reply.text == WHICH_PLACE_TEXT


# An entry or safety question in the baseline (#435): the agent names the place with `ask_about`.


def entry_of() -> Reply:
    """The agent's own word that the question is about entry or safety."""
    answer = answer_of("facts").model_copy(update={"about": "entry_or_safety"})
    return Reply(answer.model_dump_json())


def asks(*named: str) -> list[Any]:
    return [tool_call("ask_about", place=name, country=None) for name in named]


def trip_to(name: str, country: str) -> TripPlace:
    return about_place(next(p for p in places() if p.name == name and p.country == country))


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("Do I need a visa for Japan or Portugal?", ("Japan", "Portugal")),
        ("Do I need a visa for Portugal or Japan?", ("Portugal", "Japan")),
        ("Is Goa or Kerala safe?", ("Goa", "Kerala")),
        # No word the code knows: the agent's own answer says it is an entry question.
        ("How would Japan or Portugal treat me?", ("Japan", "Portugal")),
    ],
)
async def test_baseline_never_answers_for_one_of_two_places(
    models: AgentModels, facts_server: MCPServer, text: str, named: tuple[str, str]
) -> None:
    reply = await answered(models, facts_server, text, [*asks(*named), entry_of()])

    assert reply.text == ASK_ONE_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert str(widget.link) == TRAVEL_ADVICE
    assert reply.checked == ()


@pytest.mark.parametrize(
    ("text", "named", "page", "place"),
    [
        ("Do I need a visa for Portugal?", ("Portugal", "Portugal"), "Portugal", "Portugal"),
        ("Is Goa in India safe?", ("Goa", "India"), "India", "Goa"),
    ],
    ids=["the-same-place-twice", "one-page"],
)
async def test_baseline_answers_when_both_names_are_one_page(
    models: AgentModels,
    facts_server: MCPServer,
    text: str,
    named: tuple[str, str],
    page: str,
    place: str,
) -> None:
    reply = await answered(models, facts_server, text, [*asks(*named), entry_of()])

    assert reply.text == ADVICE_TEXT.format(name=page)
    assert reply.checked == (f"Checked travel advice for {place}",)


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("Do I need a visa to fly from London to Portugal?", ("London", "Portugal")),
        ("Do I need a visa for Portugal if I fly from Manchester?", ("Portugal", "Manchester")),
    ],
)
async def test_baseline_never_counts_where_the_traveller_leaves_from(
    models: AgentModels, facts_server: MCPServer, text: str, named: tuple[str, str]
) -> None:
    reply = await answered(models, facts_server, text, [*asks(*named), entry_of()])

    assert reply.text == ADVICE_TEXT.format(name="Portugal")
    assert reply.checked == ("Checked travel advice for Portugal",)


async def test_baseline_asks_which_place_when_only_the_departure_is_named(
    models: AgentModels, facts_server: MCPServer
) -> None:
    text = "Do I need a visa if I fly from Manchester?"
    reply = await answered(models, facts_server, text, [*asks("Manchester"), entry_of()])

    assert reply.text == WHICH_PLACE_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert str(widget.link) == TRAVEL_ADVICE


@pytest.mark.parametrize(
    ("text", "named", "current", "page"),
    [
        ("Is it safe?", "Valencia", ("Valencia", "Spain"), "Spain"),
        ("Is Georgia safe?", "Georgia", ("Tbilisi", "Georgia"), "Georgia"),
        ("Is it safe?", "Tbilisi", ("Tbilisi", "Georgia"), "Georgia"),
        ("Is Goa safe?", "Goa", ("New Delhi", "India"), "India"),
    ],
)
async def test_baseline_takes_the_trips_own_meaning_of_a_name(
    models: AgentModels,
    facts_server: MCPServer,
    text: str,
    named: str,
    current: tuple[str, str],
    page: str,
) -> None:
    reply = await answered(
        models, facts_server, text, [*asks(named), entry_of()], current=trip_to(*current)
    )

    assert reply.widgets[0].kind == "advice_card"
    assert reply.widgets[0].place == page


async def test_baseline_asks_which_country_a_shared_name_is_in(
    models: AgentModels, facts_server: MCPServer
) -> None:
    reply = await answered(models, facts_server, "Is Goa safe?", [*asks("Goa"), entry_of()])

    [widget] = reply.widgets
    assert isinstance(widget, Choices)
    assert str(widget.link) == TRAVEL_ADVICE
    assert reply.checked == ()


async def test_baseline_weather_still_answers_about_the_last_place_asked(
    models: AgentModels, facts_server: MCPServer
) -> None:
    """Only entry and safety questions read every name."""
    reply = await answered(
        models,
        facts_server,
        "What's the weather in Lisbon or Porto in May?",
        [
            *asks("Lisbon", "Porto"),
            tool_call("place_fact", kind="climate_chart"),
            facts_of("climate_chart"),
        ],
    )

    assert reply.checked == ("Checked typical weather for Porto",)


def test_the_prompt_tells_the_agent_to_name_the_place_of_an_entry_question() -> None:
    """The code answers only about a place `ask_about` was given, so the prompt must ask for it."""
    text = load_prompt("baseline").text
    (said,) = [p for p in text.split("\n\n") if p.startswith("Answering an entry or safety")]

    assert "Call `ask_about` once for each place" in said
    assert "Trip's place" in said
    assert "no `place_fact` and no `web_search`" in said
    assert "Last answer was about" in said
    assert "call no tool, and never `facts`" not in text


# A follow-up that names no place means the last answer's place, as the team reads it.
@pytest.mark.parametrize(
    ("last", "lines"),
    [
        (
            ("Rome", "Italy"),
            ["Last answer was about: Rome, Italy", "Trip's place: Lisbon, Portugal"],
        ),
        (("Valencia", "Spain"), ["Last answer was about: Valencia, Spain"]),
        (None, ["Trip's place: Lisbon, Portugal"]),
    ],
)
def test_the_agent_is_told_what_the_last_answer_was_about(
    last: tuple[str, str] | None, lines: list[str]
) -> None:
    places = PlaceState(
        current=trip_to("Lisbon", "Portugal"), answered=trip_to(*last) if last else None
    )
    said = _message(Turn("Do I need a visa there?", [], BriefState(), places=places)).split("\n")

    assert set(lines) <= set(said)
    assert any(line.startswith("Last answer was about") for line in said) is (last is not None)


@pytest.mark.parametrize(
    ("last", "named", "page"),
    [
        (("Rome", "Italy"), ("Rome", "Italy"), "Italy"),
        (("Valencia", "Spain"), ("Valencia", "Spain"), "Spain"),
        (None, ("Lisbon", "Portugal"), "Portugal"),
    ],
)
async def test_baseline_follow_up_that_names_no_place(
    models: AgentModels,
    facts_server: MCPServer,
    last: tuple[str, str] | None,
    named: tuple[str, str],
    page: str,
) -> None:
    """The agent passes the place its context line gives, with that line's country."""
    reply = await answered(
        models,
        facts_server,
        "Do I need a visa there?",
        [tool_call("ask_about", place=named[0], country=named[1]), entry_of()],
        current=trip_to("Lisbon", "Portugal"),
        last=trip_to(*last) if last else None,
    )

    assert reply.widgets[0].kind == "advice_card"
    assert reply.widgets[0].place == page


# The team's routing guards, shared with the baseline (step 3 gate).


async def guide_with_nothing(place: TripPlace, question: str) -> Passages:
    return Passages(
        kind="passages",
        state="empty",
        place=place.name,
        sources=[SourceLabel(status="cached", source="A test", data_date=date(2026, 12, 1))],
    )


async def guarded(
    models: AgentModels,
    text: str,
    script: list[Any],
    *,
    places: PlaceState | None = None,
) -> tuple[SupervisorReply, list[str], list[str]]:
    """A baseline turn with a web search and a travel guide: the reply, the steps, and each
    question and place the official page was asked about."""
    asked: list[str] = []

    async def advising(question: str, place: TripPlace) -> SupervisorReply:
        asked.append(f"{question} -> {place.name}, {place.country}")
        return await advise(question, place)

    async def found(query: SearchQuery) -> WebResults:
        response = json.loads(RECORDING.read_text(encoding="utf-8"))["response"]
        return results_widget(query.label, response, RETRIEVED)

    gateway = await models.gateway("brief")
    MafHarness().install_scripted(gateway, script)
    turn = Turn(
        text,
        [],
        BriefState(),
        trip_id="t" * 22,
        places=places or PlaceState(),
        today=date(2026, 12, 22),
    )
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(500))
    ) as client:
        access = FactAccess(
            sources=lambda: scripted_facts.SOURCES,
            client=lambda: client,
            cache=lambda: None,  # type: ignore[arg-type,return-value]  # fixtures read no cache
            guides=guide_with_nothing,
        )
        baseline = Baseline.on(
            models, server=build_server(found, facts=access), advise=advising, search=found
        )
        events = [event async for event in baseline.run(turn)]
    [reply] = [e.value for e in events if e.kind == "output"]
    assert isinstance(reply, SupervisorReply)
    return reply, [e.step_id for e in events if e.kind == "started"], asked


def searched(place: str, topic: str) -> list[Any]:
    return [
        tool_call("web_search", place=place, topic=topic, country=None),
        Reply(answer_of("web_search").model_dump_json()),
    ]


def lisbon() -> TripPlace:
    found = next(p for p in places() if (p.name, p.country) == ("Lisbon", "Portugal"))
    return about_place(found)


def only(outcome: Outcome, intent: Intent | None = None) -> list[Any]:
    answer = answer_of(outcome).model_copy(update={"intent": intent})
    return [Reply(answer.model_dump_json())]


async def test_baseline_gives_gov_uks_advice_for_a_question_it_searched(
    models: AgentModels,
) -> None:
    text = "Is the nightlife in Lisbon safe for women?"
    reply, steps, asked = await guarded(models, text, searched("Lisbon", "nightlife"))
    assert asked == [f"{text} -> Lisbon, Portugal"]
    assert reply.text == ADVICE_TEXT.format(name="Portugal")
    assert steps == ["classify", "research"]


async def test_baseline_answers_what_a_place_is_like_from_the_guide(models: AgentModels) -> None:
    reply, steps, asked = await guarded(
        models, "What's Lisbon like for food?", searched("Lisbon", "food")
    )
    assert asked == []
    assert reply.text == GUIDE_EMPTY_TEXT.format(name="Lisbon")
    assert steps == ["classify", "research"]


async def test_baseline_leaves_an_advice_words_topic_with_the_search(models: AgentModels) -> None:
    reply, _, asked = await guarded(
        models, "Is tap water safe in Lisbon?", searched("Lisbon", "tap_water")
    )
    assert asked == []
    assert reply.text == WEB_TEXT


@pytest.mark.parametrize("outcome", ["clarify", "web_search"])
async def test_baseline_keeps_the_topic_of_a_search_that_needs_a_country(
    models: AgentModels, outcome: Outcome
) -> None:
    """Codex on #514: a refused search still says the question was about tap water, so it is
    asked about for the search and never answered as advice."""
    script = [
        tool_call("web_search", place="Valencia", topic="tap_water", country=None),
        Reply(answer_of(outcome).model_dump_json()),
    ]
    reply, _, asked = await guarded(models, "Is tap water safe in Valencia?", script)
    assert asked == []
    assert reply.text == WHICH_COUNTRY_TEXT.format(name="Valencia")
    assert reply.widgets == []


MISREADINGS: list[tuple[Outcome, Intent | None]] = [
    ("not_yet", "fares_and_transport"),
    ("not_yet", "itinerary"),
    ("decline", None),
]


@pytest.mark.parametrize(("outcome", "intent"), MISREADINGS)
async def test_baseline_asks_which_place_for_a_misread_question_that_names_none(
    models: AgentModels, outcome: Outcome, intent: Intent | None
) -> None:
    """As the team: never the trip's place, and the official link with the question."""
    reply, steps, asked = await guarded(
        models,
        "Do I need a malaria vaccine?",
        only(outcome, intent),
        places=PlaceState(current=lisbon()),
    )
    assert asked == []
    assert reply.text == WHICH_PLACE_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert str(widget.link) == TRAVEL_ADVICE
    assert steps == ["classify", "research"]


@pytest.mark.parametrize(("outcome", "intent"), MISREADINGS)
async def test_baseline_reads_a_misread_questions_place_as_the_team_does(
    models: AgentModels, outcome: Outcome, intent: Intent | None
) -> None:
    text = "Is it safe to fly to Lisbon right now?"
    _, _, asked = await guarded(models, text, only(outcome, intent))
    assert asked == [f"{text} -> Lisbon, Portugal"]


async def test_baseline_still_declines_with_no_place_named_and_none_on_the_trip(
    models: AgentModels,
) -> None:
    reply, _, _ = await guarded(models, "Write me a poem about danger", only("decline"))
    assert reply.text == DECLINE_TEXT


async def test_baseline_answers_the_question_that_was_waiting_for_a_pick(
    models: AgentModels,
) -> None:
    choices = which_place(
        [trip_to("Portugal", "Portugal"), trip_to("Japan", "Japan")], sets_place=False
    )
    places = PlaceState(choices=choices, asked_about="Do I need a visa?")
    reply, _, asked = await guarded(
        models,
        "Portugal, Portugal",
        [*asks("Portugal"), *only("facts")],
        places=places,
    )
    assert asked == ["Do I need a visa? -> Portugal, Portugal"]
    assert reply.text == ADVICE_TEXT.format(name="Portugal")


@pytest.mark.parametrize("current", [None, "Japan"], ids=["no_place", "a_trip_elsewhere"])
async def test_baseline_takes_a_bare_place_as_the_answer_to_which_place(
    models: AgentModels, facts_server: MCPServer, current: str | None
) -> None:
    """Round 3 of the gate's review: the waiting question is answered from the official page."""
    gateway = await models.gateway("brief")
    MafHarness().install_scripted(gateway, [*asks("Portugal"), facts_of()])
    state = PlaceState(
        current=None if current is None else trip_to(current, current),
        in_words=(WHICH_PLACE_TEXT, "Do I need a vaccine for malaria?"),
    )
    turn = Turn("Portugal", [], BriefState(), places=state, today=date(2026, 12, 22))
    outputs = [
        e.value
        async for e in Baseline.on(models, server=facts_server, advise=advise).run(turn)
        if e.kind == "output"
    ]
    [reply] = outputs
    assert isinstance(reply, SupervisorReply)
    assert reply.text == ADVICE_TEXT.format(name="Portugal")
    assert reply.checked == ("Checked travel advice for Portugal",)


async def test_baseline_reads_the_waiting_questions_month_after_a_bare_place(
    models: AgentModels, facts_server: MCPServer
) -> None:
    """Round 3 of the gate's review: the tools read the waiting question too, not "Porto"."""
    gateway = await models.gateway("brief")
    MafHarness().install_scripted(
        gateway,
        [
            *asks("Porto"),
            tool_call("place_fact", kind="climate_chart", month=5),
            facts_of("climate_chart"),
        ],
    )
    state = PlaceState(in_words=(WHICH_PLACE_TEXT, "What's the weather like in May?"))
    turn = Turn("Porto", [], BriefState(), places=state, today=date(2026, 12, 22))
    [reply] = [
        e.value
        async for e in Baseline.on(models, server=facts_server, advise=advise).run(turn)
        if e.kind == "output"
    ]
    assert isinstance(reply, SupervisorReply)
    assert [w.kind for w in reply.widgets] == ["climate_chart"]
