"""The single-agent baseline (PR E2, Task 1) on recorded model answers.

One agent with the team's tools runs behind `run_chat`, so it must send the same `ChatEvent`s and
save the same trip. These tests check that, and that the baseline can only search through the
list-built `web_search` tool (`INTENT-05`).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.baseline import Baseline, BaselineAnswer, _Run
from app.agents.brief import BriefExtraction
from app.agents.models import AgentModels
from app.agents.supervisor import DECLINE_TEXT, ONE_PLACE_TEXT, WEB_TEXT, WHICH_COUNTRY_TEXT, Turn
from app.brief.state import BriefState
from app.chat.run import run_chat
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    RunFinished,
    TextMessageContent,
    TripCreated,
    UserMessage,
)
from app.contract.common import MoneyValue
from app.contract.intent import Departure
from app.contract.widgets.web_results import WebResults
from app.tools.airports import Choose, find_departure
from app.tools.query_check import SearchRefused, WebSearch
from app.tools.search_query import NotSearchable, SearchQuery
from app.tools.web_search import results_widget
from app.trips.models import Trip
from app.trips.store import load_trip

pytestmark = pytest.mark.anyio

RECORDING = Path(__file__).parents[1] / "recorded" / "tavily" / "lisbon-public-transport.json"
# A fixed retrieval date, so the search result the model reads is the same on every replay.
RETRIEVED = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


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
    baseline = Baseline.on(models, server=server, search=no_search)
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

    baseline = Baseline.on(models, server=server, search=spy)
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
    baseline = Baseline.on(models, server=server, search=search)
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
    absent from its text."""
    sent: list[object] = []
    fixture = fixture_search(sessions)

    async def spy(query: SearchQuery) -> WebResults | SearchRefused:
        sent.append(query)
        return await fixture(query)

    baseline = Baseline.on(models, server=server, search=spy)
    await say(
        sessions,
        baseline,
        "I'm Sarah and we fly in May. How do I get around in Lisbon, Portugal?",
    )
    assert sent, "the baseline made no search"
    for query in sent:
        assert isinstance(query, SearchQuery)
        assert "Sarah" not in query.text
        assert "May" not in query.text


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
        answer = BaselineAnswer(outcome=outcome, intent=None, question="my own words")
        assert Baseline._reply(run, answer).text == expected
    run.not_searchable = NotSearchable(reason="two_places")
    answer = BaselineAnswer(outcome="clarify", intent=None, question="my own words")
    assert Baseline._reply(run, answer).text == ONE_PLACE_TEXT


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_baseline_valencia_without_a_country_asks_which_country(
    models: AgentModels, server: MCPServer, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The same question the team answers with "Which country is Valencia in?"."""
    baseline = Baseline.on(models, server=server, search=fixture_search(sessions))
    events = await say(sessions, baseline, "How do I get around in Valencia?")
    assert isinstance(events[-1], RunFinished), events[-1]
    assert reply_text(events) == WHICH_COUNTRY_TEXT.format(name="Valencia")
    assert not [e for e in events if isinstance(e, ActivitySnapshot)]
