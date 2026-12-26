"""The chat routes running the supervisor (build plan 2, Task 11), with a scripted team in place of
the model calls (the classifier and the brief agent's reading are tested on recorded answers in
tests/agents/). Real database, real routes, real graph."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import anyio
import httpx
import pytest
from fastapi import FastAPI
from pydantic import TypeAdapter
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession
from structlog.testing import capture_logs

from app.agents.baseline import BaselineError
from app.agents.brief import CHOOSE_TEXT, CONFIRMED_TEXT, BriefAgentError
from app.agents.classifier import Classified, ClassifierError, TurnSummary
from app.agents.models import MonthlyBudgetExhausted
from app.agents.supervisor import CANT_HELP_TEXT, DECLINE_TEXT, Team
from app.api.chat import Hold, _agent_stream
from app.brief.budget import parse_budget
from app.brief.state import BriefState, Extracted
from app.chat.first_lock import FirstMessageLock, take_first_message_lock
from app.chat.run import ERROR_TEXT, OVERTAKEN_TEXT, pending_choices, read_widgets
from app.chat.runs import RunInProgress, acquire_run
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    ChatInput,
    TextMessageContent,
    TextMessageEnd,
    TextMessageStart,
)
from app.contract.common import MoneyValue, SourceLabel
from app.contract.intent import Intent, IntentResult
from app.contract.widgets.sea_conditions import SeaConditions
from app.contract.widgets.web_results import WebResult, WebResults
from app.settings import Settings
from app.tools.airports import Found, find_departure
from app.tools.query_check import WebSearch
from app.tools.search_query import PlaceAsk, SearchQuery
from app.trips.models import Trip, TripMessage
from app.trips.store import StoredMessage, append_message, create_trip, save_brief

pytestmark = pytest.mark.anyio

EVENTS: TypeAdapter[ChatEvent] = TypeAdapter(ChatEvent)


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"chat_replies": "agents"})


class Scripted:
    def __init__(self, intent: Intent | None = "plan_trip", extracted: Extracted | None = None):
        self.intent = intent
        # What the classifier reads for a web question: Lisbon and public transport.
        self.places = (PlaceAsk(name="Lisbon", country="Portugal"),)
        self.topic = "public_transport"
        self.extracted = extracted or Extracted()
        self.calls: list[str] = []
        self.fail: BaseException | None = None

    def team(self) -> Team:
        async def classify(text: str, history: Sequence[TurnSummary]) -> Classified:
            self.calls.append("classify")
            if self.intent is None:
                unsure = IntentResult(intent=None, confident=False, clarifying_question="Which?")
                return Classified(unsure)
            sure = IntentResult(intent=self.intent, confident=True)
            if self.intent == "unsupported_travel":
                return Classified(sure, self.places, self.topic)
            return Classified(sure)

        async def extract(text: str, state: BriefState, last: str | None) -> Extracted:
            self.calls.append("extract")
            if self.fail:
                raise self.fail
            return self.extracted

        return Team(classify, extract)


def use(app: FastAPI, script: Scripted) -> None:
    app.state.team = script.team()


# Canonical UUIDs, like the website's `crypto.randomUUID()`: only these can rejoin (#178).
UUID_1 = "3f2a1c10-0000-4000-8000-000000000001"
UUID_2 = "3f2a1c10-0000-4000-8000-000000000002"
UUID_3 = "3f2a1c10-0000-4000-8000-000000000003"
UUID_4 = "3f2a1c10-0000-4000-8000-000000000004"
UUID_5 = "3f2a1c10-0000-4000-8000-000000000005"
UUID_6 = "3f2a1c10-0000-4000-8000-000000000006"
UUID_7 = "3f2a1c10-0000-4000-8000-000000000007"


def body(text: str, message_id: str = "m-1") -> dict[str, Any]:
    return {"runId": "run-1", "message": {"id": message_id, "content": text}}


def parse(text: str) -> list[Any]:
    frames = [f for f in text.split("\n\n") if f]
    assert all(f.startswith("data: ") for f in frames)
    return [EVENTS.validate_json(f.removeprefix("data: ")) for f in frames]


def said(events: list[Any]) -> str:
    return "".join(e.delta for e in events if e.type == "TEXT_MESSAGE_CONTENT")


async def trips(db_session: AsyncSession) -> int:
    return int(await db_session.scalar(select(func.count()).select_from(Trip)) or 0)


async def test_not_travel_creates_no_trip(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Review focus 1: a declined first message keeps nothing and sends no trip_created."""
    use(app, Scripted("not_travel"))
    before = await trips(db_session)
    events = parse((await db_client.post("/v1/chat", json=body("Should I buy shares?"))).text)
    assert said(events) == DECLINE_TEXT
    assert not [e for e in events if e.type == "CUSTOM"]
    assert events[-1].type == "RUN_FINISHED"
    assert await trips(db_session) == before
    assert (await db_client.get(f"/v1/trips/{events[0].thread_id}")).status_code == 404


async def test_plan_trip_creates_a_trip_and_starts_the_brief(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    use(app, Scripted("plan_trip", Extracted(when="May 2027")))
    events = parse((await db_client.post("/v1/chat", json=body("A trip in May 2027"))).text)
    [created] = [e for e in events if e.type == "CUSTOM" and e.name == "trip_created"]
    assert created.value.trip_id == events[0].thread_id
    names = [e.name for e in events if e.type == "SUBAGENT_STARTED"]
    assert names == ["classify", "brief"]
    trip = (await db_client.get(f"/v1/trips/{created.value.trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "layover"]
    assert trip["messages"][1]["text"] == "Which UK airport would you fly from?"
    assert trip["brief"]["when"] == "May 2027"
    assert trip["brief"]["brief_state"] == "editing"


async def test_facts_question_gets_not_known(app: FastAPI, db_client: httpx.AsyncClient) -> None:
    """Owner: "Honest 'not yet'". WIDGET-16: with what is missing, why, and what instead."""
    use(app, Scripted("destination_facts"))
    events = parse((await db_client.post("/v1/chat", json=body("Visa for Turkey?"))).text)
    [snapshot] = [e for e in events if e.type == "ACTIVITY_SNAPSHOT"]
    assert snapshot.activity_type == "not_known"
    assert snapshot.content.reason
    assert snapshot.content.instead
    assert snapshot.content.missing


async def test_unsure_message_runs_no_tool(app: FastAPI, db_client: httpx.AsyncClient) -> None:
    """INTENT-06: one question; the brief agent (which has tools) never runs."""
    script = Scripted(None)
    use(app, script)
    events = parse((await db_client.post("/v1/chat", json=body("Lisbon or Porto?"))).text)
    # Layover's own question, never the classifier's "Which?" (#453).
    assert said(events) == (
        "Do you want to plan a trip to Lisbon or Porto, or ask a question about one of them?"
    )
    assert script.calls == ["classify"]


async def test_the_clarifying_question_reads_back_on_a_reload(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    use(app, Scripted(None))
    events = parse((await db_client.post("/v1/chat", json=body("Rome or Florence?"))).text)
    question = (
        "Do you want to plan a trip to Rome or Florence, or ask a question about one of them?"
    )
    assert said(events) == question
    created = next(e for e in events if e.type == "CUSTOM" and e.name == "trip_created")
    trip = (await db_client.get(f"/v1/trips/{created.value.trip_id}")).json()
    assert [m["text"] for m in trip["messages"]] == ["Rome or Florence?", question]


async def test_confirmed_brief_says_compare_comes_next(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    man = find_departure("MAN")
    assert isinstance(man, Found)
    trip_id = await create_trip(db_session)
    waiting = BriefState(
        origin=man.departure,
        when="May 2027",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm",
        brief_state="waiting",
    )
    await save_brief(db_session, trip_id, waiting.summary(), waiting.origin)
    script = Scripted("not_travel")
    use(app, script)
    events = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Confirm"))).text)
    assert said(events) == CONFIRMED_TEXT
    assert script.calls == []  # "Confirm" on a waiting summary needs no model
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["brief"]["brief_state"] == "confirmed"
    assert trip["departure"]["codes"] == ["MAN"]


async def test_run_error_saves_no_half_message(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Review focus 3: a failing run ends in RUN_ERROR, saves no Layover message, and says nothing
    of the error's own text; resending the same message then works and saves one reply."""
    trip_id = await create_trip(db_session)
    script = Scripted("plan_trip", Extracted(when="June"))
    script.fail = RuntimeError("secret traveller words")
    use(app, script)
    events = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June"))).text)
    assert events[-1].type == "RUN_ERROR"
    assert events[-1].message == ERROR_TEXT
    assert "secret" not in str(events)
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller"]
    script.fail = None
    events = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June"))).text)
    assert events[-1].type == "RUN_FINISHED"
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "layover"]


async def test_retry_after_a_dropped_finish_saves_one_reply(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Final review of PR A: the reply is kept once per traveller message. A resend of a message
    already answered sends the saved reply again and runs nothing."""
    trip_id = await create_trip(db_session)
    script = Scripted("plan_trip", Extracted(when="June"))
    use(app, script)
    first = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June"))).text)
    again = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June"))).text)
    assert said(again) == said(first)
    assert again[-1].type == "RUN_FINISHED"
    assert script.calls == ["classify", "extract"]
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "layover"]


async def test_a_pick_after_a_reload_continues_the_brief(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """BRIEF-03 then BRIEF-04, across two requests: the choices are read back from the store."""
    use(app, Scripted("plan_trip", Extracted(origin=find_departure("London"))))
    events = parse((await db_client.post("/v1/chat", json=body("From London"))).text)
    assert said(events) == CHOOSE_TEXT
    [snapshot] = [e for e in events if e.type == "ACTIVITY_SNAPSHOT"]
    assert snapshot.activity_type == "choices"
    trip_id = events[0].thread_id
    script = Scripted("not_travel")
    use(app, script)
    events = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("LGW", "m-2"))).text
    )
    assert script.calls == []
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["departure"]["codes"] == ["LGW"]
    assert trip["brief"]["origin"] == "London Gatwick (LGW)"


async def test_a_used_up_month_ends_the_run_with_its_own_code(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    script = Scripted("plan_trip")
    script.fail = MonthlyBudgetExhausted(date(2026, 1, 8))
    use(app, script)
    events = parse((await db_client.post("/v1/chat", json=body("A trip please"))).text)
    assert events[-1].type == "RUN_ERROR"
    assert events[-1].code == "model_budget_used_up"


async def test_every_event_validates(app: FastAPI, db_client: httpx.AsyncClient) -> None:
    """Each frame parses as the contract's ChatEvent (parse() validates), starts with RUN_STARTED
    and ends with RUN_FINISHED."""
    for intent in ("plan_trip", "not_travel", "itinerary", None):
        use(app, Scripted(intent))
        events = parse((await db_client.post("/v1/chat", json=body("Hello there"))).text)
        assert events[0].type == "RUN_STARTED"
        assert events[-1].type == "RUN_FINISHED"


async def test_a_first_message_that_fails_after_trip_created_can_be_retried(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """Review focus 3 on the welcome page: the trip is kept with the message, then "Try again" on
    the trip saves the message once and one reply."""
    script = Scripted("plan_trip", Extracted(when="June"))
    script.fail = RuntimeError("model down")
    use(app, script)
    events = parse((await db_client.post("/v1/chat", json=body("June please"))).text)
    types = [e.type for e in events]
    assert types.index("CUSTOM") < types.index("RUN_ERROR")
    trip_id = events[0].thread_id
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller"]
    script.fail = None
    events = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June please"))).text
    )
    assert events[-1].type == "RUN_FINISHED"
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "layover"]


async def test_a_resend_with_other_words_runs_the_saved_words(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await create_trip(db_session)
    script = Scripted("plan_trip", Extracted(when="June"))
    script.fail = RuntimeError("model down")
    seen: list[str] = []
    use(app, script)
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June"))
    script.fail = None
    team = script.team()

    async def extract(text: str, state: BriefState, last: str | None) -> Extracted:
        seen.append(text)
        return await team.extract(text, state, last)

    app.state.team = Team(team.classify, extract)
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Something else"))
    assert seen == ["June"]


async def test_an_open_choice_survives_a_later_answer_across_requests(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Codex round 1 (comment 4754754064), through the routes and the store: a correction to
    London after a Manchester summary, then "seven nights too", still offers London's choices and
    keeps no Manchester departure."""
    man = find_departure("MAN")
    assert isinstance(man, Found)
    trip_id = await create_trip(db_session)
    waiting = BriefState(
        origin=man.departure,
        when="May 2027",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm",
        brief_state="waiting",
    )
    await save_brief(db_session, trip_id, waiting.summary(), waiting.origin)
    use(app, Scripted("plan_trip", Extracted(origin=find_departure("London"))))
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("From London, actually"))
    use(app, Scripted("plan_trip", Extracted(nights=7)))
    events = parse(
        (
            await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Seven nights too", "m-2"))
        ).text
    )
    assert said(events) == CHOOSE_TEXT
    assert [e.activity_type for e in events if e.type == "ACTIVITY_SNAPSHOT"] == ["choices"]
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["departure"] is None
    assert trip["brief"]["origin"] is None
    assert trip["brief"]["nights"] == 7


async def test_retrying_an_overtaken_message_runs_nothing_and_saves_nothing(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Codex round 1 (comment 4754754073) and its review: A fails, B is answered with a "which
    one?" choice, then A is retried. A newer message has overtaken A, so the retry runs no model,
    saves no reply and leaves B's brief and B's open choice as they were: a later pick still
    answers B's choice with no model call."""
    trip_id = await create_trip(db_session)
    failing = Scripted("plan_trip", Extracted(when="July"))
    failing.fail = RuntimeError("model down")
    use(app, failing)
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("July", "a"))
    use(app, Scripted("plan_trip", Extracted(when="June", origin=find_departure("London"))))
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June, from London", "b"))
    retry = Scripted("plan_trip", Extracted(when="July"))
    use(app, retry)
    for _ in range(2):
        response = await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("July", "a"))
        events = parse(response.text)
        assert events[-1].type == "RUN_FINISHED"
        assert said(events) == OVERTAKEN_TEXT
        assert saved_seqs(events) == []
    assert retry.calls == []
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "traveller", "layover"]
    assert trip["brief"]["when"] == "June"
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Gatwick", "c"))
    assert retry.calls == []  # the pick answered B's open choice in code
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["departure"]["codes"] == ["LGW"]


def test_reply_events_text_before_widgets() -> None:
    """#182: every widget snapshot comes after the text's end, so the live stream reads the same
    as the saved message after a reload."""
    from app.chat.run import reply_events

    man = find_departure("MAN")
    assert isinstance(man, Found)
    brief = BriefState(origin=man.departure).summary()
    events = reply_events("reply-1", "Some words. More words.", [brief, brief])
    end = next(i for i, e in enumerate(events) if isinstance(e, TextMessageEnd))
    snapshots = [i for i, e in enumerate(events) if isinstance(e, ActivitySnapshot)]
    assert len(snapshots) == 2
    assert all(i > end for i in snapshots)


def test_each_widget_has_its_own_message_id() -> None:
    """Codex round 2 (comment 4758583473): the website replaces a part with the same message ID,
    so a widget that reused the text's ID erased the text, and two widgets erased each other."""
    from app.chat.run import reply_events

    man = find_departure("MAN")
    assert isinstance(man, Found)
    brief = BriefState(origin=man.departure).summary()
    events = reply_events("reply-1", "Some words. More words.", [brief, brief])
    text_ids = {
        e.message_id
        for e in events
        if isinstance(e, TextMessageStart | TextMessageContent | TextMessageEnd)
    }
    widget_ids = [e.message_id for e in events if isinstance(e, ActivitySnapshot)]
    assert len(text_ids) == 1
    assert len(widget_ids) == 2
    assert len(set(widget_ids)) == 2
    assert not text_ids & set(widget_ids)
    # The same reply sent again (a replay) gets the same IDs.
    again = reply_events("reply-1", "Some words. More words.", [brief, brief])
    assert again == events


async def test_a_streamed_reply_keeps_its_text_and_widget_ids_apart(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """Codex round 2, through the route: "which one?" sends its words and its choices under
    different message IDs, live and when replayed."""
    use(app, Scripted("plan_trip", Extracted(origin=find_departure("London"))))
    events = parse((await db_client.post("/v1/chat", json=body("From London"))).text)
    text_id = next(e.message_id for e in events if e.type == "TEXT_MESSAGE_START")
    [snapshot] = [e for e in events if e.type == "ACTIVITY_SNAPSHOT"]
    assert snapshot.message_id != text_id
    trip_id = events[0].thread_id
    replay = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("From London"))).text
    )
    replay_text = next(e.message_id for e in replay if e.type == "TEXT_MESSAGE_START")
    [replayed] = [e for e in replay if e.type == "ACTIVITY_SNAPSHOT"]
    assert replayed.message_id != replay_text


async def test_clearing_the_briefs_only_budget_is_saved(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """Codex round 2 (comment 4758583481): a brief that holds only a budget, corrected to another
    currency, is saved without it, so a later answer never brings the old £800 back.

    Working: "£800" is 800 x 100 = 80,000 pence (parse_budget); "800 euros" is another currency,
    never converted, so the budget is cleared and asked for again in pounds.
    Source: the traveller's words; 1 pound = 100 pence (backend/src/app/data/currencies.json).
    """
    use(app, Scripted("plan_trip", Extracted(budget=parse_budget("£800"))))
    events = parse((await db_client.post("/v1/chat", json=body("About £800"))).text)
    trip_id = events[0].thread_id
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["brief"]["budget"] == {"amount_minor": 80_000, "currency": "GBP"}
    use(app, Scripted("plan_trip", Extracted(budget=parse_budget("800 euros"))))
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Actually 800 euros", "m-2"))
    cleared = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert cleared["brief"] is None
    assert cleared["departure"] is None
    use(app, Scripted("plan_trip", Extracted(origin=find_departure("MAN"))))
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("From MAN", "m-3"))
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["brief"]["budget"] is None
    assert trip["departure"]["codes"] == ["MAN"]


async def test_clearing_the_briefs_only_departure_is_saved(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """Codex round 2: a brief that holds only Manchester, corrected to Paris (not a UK airport),
    is saved without it, so a later answer never brings Manchester back."""
    use(app, Scripted("plan_trip", Extracted(origin=find_departure("MAN"))))
    events = parse((await db_client.post("/v1/chat", json=body("From Manchester"))).text)
    trip_id = events[0].thread_id
    use(app, Scripted("plan_trip", Extracted(origin=find_departure("Paris"))))
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Actually from Paris", "m-2"))
    cleared = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert cleared["brief"] is None
    assert cleared["departure"] is None
    use(app, Scripted("plan_trip", Extracted(when="June")))
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("In June", "m-3"))
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["departure"] is None
    assert trip["brief"]["origin"] is None
    assert trip["brief"]["when"] == "June"


async def test_a_trip_saved_with_the_old_web_results_label_still_loads(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Task 15 step 2: web results saved before decision 0017 carry `live` (the sample runs saved
    them). The trip still loads, and the label is read as Web search."""
    trip_id = await create_trip(db_session)
    old: dict[str, object] = {
        "kind": "web_results",
        "state": "filled",
        "question": "Can I take a pushchair on Lisbon trams?",
        "retrieved_at": "2026-11-18T09:00:00Z",
        "results": [{"title": "T", "url": "https://example.org/a", "quote": "Q"}],
        "sources": [
            {"status": "live", "source": "Tavily web search", "captured_at": "2026-11-18T09:00:00Z"}
        ],
    }
    await append_message(db_session, trip_id, "traveller", "Pushchairs on trams?", [], "m-0")
    await append_message(
        db_session, trip_id, "layover", "", [old], reply_to_client_message_id="m-0"
    )
    await db_session.commit()
    response = await db_client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 200
    widget = response.json()["messages"][1]["widgets"][0]
    assert widget["sources"][0]["status"] == "web_search"
    # The chat run reads the same stored widget too (a "Try again" resends it).
    assert [w.kind for w in read_widgets([old])] == ["web_results"]


async def test_a_first_web_question_with_details_searches_only_the_built_query(
    app: FastAPI,
    db_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """INTENT-05 through the real route: the traveller's message holds a name, a month, a party
    size and an airport city, and the search gets only the built place and topic."""
    asked: list[str] = []

    async def raw(query: SearchQuery) -> WebResults:
        asked.append(query.text)
        return WebResults(kind="web_results", state="empty", question=query.label, sources=[])

    team = Scripted("unsupported_travel").team()
    app.state.team = replace(team, search=WebSearch(app.state.sessionmaker, raw))
    text = "I'm Sarah, is Lisbon rainy in May for 2 of us flying from Manchester?"
    events = parse((await db_client.post("/v1/chat", json=body(text))).text)
    assert asked == ["Lisbon, Portugal public transport"]
    assert said(events) == CANT_HELP_TEXT
    assert events[-1].type == "RUN_FINISHED"


async def test_a_failed_web_search_is_a_run_error_and_a_resend_searches_again(
    app: FastAPI,
    db_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """Codex round 4 on #200: a Tavily timeout or error ends the run with RUN_ERROR and saves no
    reply, so "Try again" (the same message ID) runs the search again."""
    now = datetime(2026, 12, 3, 12, tzinfo=UTC)
    label = SourceLabel(status="web_search", source="Tavily web search", captured_at=now)
    answers = [
        WebResults(
            kind="web_results",
            state="error",
            question="q",
            sources=[SourceLabel(status="unavailable", source="Tavily web search")],
        ),
        WebResults(
            kind="web_results",
            state="filled",
            question="q",
            retrieved_at=now,
            results=[WebResult(title="T", url="https://example.org/t", quote="Q")],
            sources=[label],
        ),
    ]
    asked: list[str] = []

    async def raw(query: SearchQuery) -> WebResults:
        asked.append(query.text)
        return answers[len(asked) - 1]

    trip_id = await create_trip(db_session)
    await db_session.commit()
    team = Scripted("unsupported_travel").team()
    app.state.team = replace(team, search=WebSearch(app.state.sessionmaker, raw))
    text = "Can I take a pushchair on Lisbon trams?"
    first = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body(text))).text)
    assert first[-1].type == "RUN_ERROR"
    assert not [e for e in first if e.type == "RUN_FINISHED"]
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller"]
    again = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body(text))).text)
    assert again[-1].type == "RUN_FINISHED"
    assert asked == ["Lisbon, Portugal public transport"] * 2
    [snapshot] = [e for e in again if e.type == "ACTIVITY_SNAPSHOT"]
    assert snapshot.content.state == "filled"
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "layover"]


async def test_an_empty_web_search_is_still_a_saved_reply(
    app: FastAPI,
    db_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """INTENT-03: nothing usable is an answer, not a failure: "I can't help with that yet"."""

    async def raw(query: SearchQuery) -> WebResults:
        return WebResults(kind="web_results", state="empty", question=query.label, sources=[])

    trip_id = await create_trip(db_session)
    await db_session.commit()
    team = Scripted("unsupported_travel").team()
    app.state.team = replace(team, search=WebSearch(app.state.sessionmaker, raw))
    events = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Trams in Lisbon?"))).text
    )
    assert events[-1].type == "RUN_FINISHED"
    assert said(events) == CANT_HELP_TEXT


async def test_a_failed_web_search_on_a_first_message_keeps_the_trip_and_retries(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """The first message: the trip is kept with the traveller's message only, `trip_created` comes
    before RUN_ERROR, and Try again on the trip searches again."""
    asked: list[str] = []

    async def raw(query: SearchQuery) -> WebResults:
        question = query.label
        asked.append(query.text)
        if len(asked) == 1:
            return WebResults(
                kind="web_results",
                state="error",
                question=question,
                sources=[SourceLabel(status="unavailable", source="Tavily web search")],
            )
        return WebResults(kind="web_results", state="empty", question=question, sources=[])

    team = Scripted("unsupported_travel").team()
    app.state.team = replace(team, search=WebSearch(app.state.sessionmaker, raw))
    text = "Can I take a pushchair on Lisbon trams?"
    first = parse((await db_client.post("/v1/chat", json=body(text))).text)
    types = [e.type for e in first]
    assert types.index("CUSTOM") < types.index("RUN_ERROR") == len(types) - 1
    [created] = [e for e in first if e.type == "CUSTOM"]
    trip_id = created.value.trip_id
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller"]
    again = parse((await db_client.post(f"/v1/trips/{trip_id}/chat", json=body(text))).text)
    assert again[-1].type == "RUN_FINISHED"
    assert asked == ["Lisbon, Portugal public transport"] * 2


async def test_without_a_tavily_key_web_questions_get_i_cant_help(
    settings: Settings, db_client: httpx.AsyncClient, app: FastAPI
) -> None:
    """No key: the team has no search, so the answer is "I can't help with that yet", never a
    run error that every Try again would repeat (and pay a classifier call for)."""
    assert settings.tavily_api_key is None
    assert app.state.team.search is None


# ---- #178: a retried first message rejoins its trip ----------------------------------------


def trip_ids(events: list[Any]) -> list[str]:
    return [e.value.trip_id for e in events if e.type == "CUSTOM" and e.name == "trip_created"]


async def test_same_first_message_twice_gives_one_trip(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    use(app, Scripted("plan_trip"))
    before = await trips(db_session)
    first = parse((await db_client.post("/v1/chat", json=body("June please", UUID_1))).text)
    again = parse((await db_client.post("/v1/chat", json=body("June please", UUID_1))).text)
    assert len(trip_ids(first)) == 1
    assert trip_ids(again) == trip_ids(first)  # the website learns the ID again
    assert await trips(db_session) - before == 1


async def test_same_id_other_text_gives_a_new_trip(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    use(app, Scripted("plan_trip"))
    before = await trips(db_session)
    first = parse((await db_client.post("/v1/chat", json=body("June please", UUID_2))).text)
    other = parse((await db_client.post("/v1/chat", json=body("July please", UUID_2))).text)
    assert trip_ids(other) != trip_ids(first)
    assert await trips(db_session) - before == 2


async def test_same_pair_after_15_minutes_gives_a_new_trip(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    use(app, Scripted("plan_trip"))
    first = parse((await db_client.post("/v1/chat", json=body("June please", UUID_3))).text)
    await db_session.execute(
        update(TripMessage)
        .where(TripMessage.client_message_id == UUID_3)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=16))
    )
    await db_session.commit()
    again = parse((await db_client.post("/v1/chat", json=body("June please", UUID_3))).text)
    assert trip_ids(again) != trip_ids(first)


async def test_a_non_uuid_message_id_never_rejoins(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Rejoining trusts the message ID to be random, so only a canonical UUID (what the website's
    `crypto.randomUUID()` makes) can rejoin. Expected failure before the fix: the second post
    rejoined the first trip, so there was one trip, not two."""
    use(app, Scripted("plan_trip"))
    before = await trips(db_session)
    first = parse((await db_client.post("/v1/chat", json=body("June please", "m-1"))).text)
    again = parse((await db_client.post("/v1/chat", json=body("June please", "m-1"))).text)
    assert trip_ids(again) != trip_ids(first)
    assert await trips(db_session) - before == 2


async def test_a_later_message_with_that_id_does_not_match(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Only a trip's first message (seq 1) can be rejoined."""
    use(app, Scripted("plan_trip"))
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "hello", [], "other-1")
    await append_message(db_session, trip_id, "traveller", "June please", [], UUID_4)
    await db_session.commit()
    events = parse((await db_client.post("/v1/chat", json=body("June please", UUID_4))).text)
    assert trip_ids(events)
    assert trip_ids(events) != [trip_id]


async def test_retried_declined_message_creates_no_trip(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    script = Scripted("not_travel")
    use(app, script)
    before = await trips(db_session)
    for _ in range(2):
        events = parse((await db_client.post("/v1/chat", json=body("Shares?", "declined-1"))).text)
        assert not trip_ids(events)
    assert script.calls == ["classify", "classify"]  # classified again, as before
    assert await trips(db_session) == before


async def test_retry_after_the_reply_was_saved_replays_it_with_no_model_call(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    script = Scripted("plan_trip", Extracted(when="June"))
    use(app, script)
    first = parse((await db_client.post("/v1/chat", json=body("June please", UUID_5))).text)
    calls = list(script.calls)
    again = parse((await db_client.post("/v1/chat", json=body("June please", UUID_5))).text)
    assert script.calls == calls  # no classifier or brief call on the retry
    assert trip_ids(again) == trip_ids(first)
    assert said(again) == said(first)
    assert again[-1].type == "RUN_FINISHED"


async def test_a_replayed_reply_shows_a_live_card_as_cached_with_its_own_time(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Product integrity rule 2, decision 0025: a value saved as Live and sent again later is
    Cached, with the time it was captured, not the time of the "Try again"."""
    captured = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)
    live = SeaConditions(
        kind="sea_conditions",
        state="filled",
        place="Lisbon",
        sources=[SourceLabel(status="live", source="A test", captured_at=captured)],
    )
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "Sea?", [], UUID_7)
    await append_message(
        db_session,
        trip_id,
        "layover",
        "Here.",
        [live.model_dump(mode="json")],
        reply_to_client_message_id=UUID_7,
    )
    await db_session.commit()
    events = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Sea?", UUID_7))).text
    )
    [card] = [e for e in events if e.type == "ACTIVITY_SNAPSHOT"]
    [label] = card.content.sources
    assert (label.status, label.captured_at) == ("cached", captured)


async def test_retry_during_the_first_run_waits_then_joins(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    script = Scripted("plan_trip", Extracted(when="June"))
    use(app, script)
    gate, entered = asyncio.Event(), asyncio.Event()
    team: Team = script.team()
    inner = team.classify

    async def slow(text: str, history: Sequence[TurnSummary]) -> Classified:
        entered.set()
        await gate.wait()
        return await inner(text, history)

    app.state.team = replace(team, classify=slow)
    before = await trips(db_session)

    async def post() -> httpx.Response:
        return await db_client.post("/v1/chat", json=body("June please", UUID_6))

    first = asyncio.create_task(post())
    with anyio.fail_after(5):  # a broken lock fails fast instead of hanging
        await entered.wait()
    retry = asyncio.create_task(post())
    await asyncio.sleep(0.3)
    assert not retry.done()  # waiting for the first run's lock
    gate.set()
    first_events = parse((await first).text)
    retry_events = parse((await retry).text)
    assert trip_ids(retry_events) == trip_ids(first_events) != []
    assert await trips(db_session) - before == 1


async def test_retry_past_ten_seconds_gets_busy(
    app: FastAPI,
    db_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.chat.first_lock.LOCK_WAIT_SECONDS", 0.3)
    script = Scripted("plan_trip", Extracted(when="June"))
    use(app, script)
    gate, entered = asyncio.Event(), asyncio.Event()
    team: Team = script.team()
    inner = team.classify

    async def slow(text: str, history: Sequence[TurnSummary]) -> Classified:
        entered.set()
        await gate.wait()
        return await inner(text, history)

    app.state.team = replace(team, classify=slow)
    before = await trips(db_session)

    async def post() -> httpx.Response:
        return await db_client.post("/v1/chat", json=body("June please", UUID_7))

    first = asyncio.create_task(post())
    with anyio.fail_after(5):  # a broken lock fails fast instead of hanging
        await entered.wait()
    with anyio.fail_after(5):
        busy = await post()
    assert busy.status_code == 409
    assert busy.json()["detail"] == "This trip already has a run in progress."
    gate.set()
    await first
    assert await trips(db_session) - before == 1


# ---- #178: the first-message lock is always let go ------------------------------------------


async def a_retry_gets_in_at_once(
    db_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, message_id: str
) -> None:
    """A second first message with this ID takes the lock on its first try. The wait is set to 0,
    so a free lock gives 200 and a leaked one gives the busy answer (409) at once. The status code
    is the test: no clock, so a busy machine can't fail it (#330)."""
    monkeypatch.setattr("app.chat.first_lock.LOCK_WAIT_SECONDS", 0.0)
    retry = await asyncio.wait_for(
        db_client.post("/v1/chat", json=body("June please", message_id)), 5
    )
    assert retry.status_code == 200


async def test_a_leaked_lock_makes_the_retry_busy(
    app: FastAPI, db_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other half of `a_retry_gets_in_at_once`: with the lock held and no wait, the retry gets
    the busy answer. So a release that goes missing fails the `test_the_lock_is_free_after_*`
    tests."""
    use(app, Scripted("plan_trip", Extracted(when="June")))
    lock = await take_first_message_lock(app.state.engine, "leaked")
    monkeypatch.setattr("app.chat.first_lock.LOCK_WAIT_SECONDS", 0.0)
    try:
        retry = await asyncio.wait_for(
            db_client.post("/v1/chat", json=body("June please", "leaked")), 5
        )
        assert retry.status_code == 409
    finally:
        await lock.release()


async def test_the_lock_is_free_after_a_run_that_ends_in_run_error(
    app: FastAPI, db_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = Scripted("plan_trip", Extracted(when="June"))
    script.fail = RuntimeError("model down")
    use(app, script)
    events = parse((await db_client.post("/v1/chat", json=body("June please", "free-a"))).text)
    assert events[-1].type == "RUN_ERROR"
    await a_retry_gets_in_at_once(db_client, monkeypatch, "free-a")


async def test_the_lock_is_free_after_an_exception_in_the_run(
    app: FastAPI, db_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("broken")
        yield  # pragma: no cover  (makes this an async generator)

    monkeypatch.setattr("app.api.chat.run_chat", broken)
    with pytest.raises(RuntimeError):
        await db_client.post("/v1/chat", json=body("June please", "free-b"))
    monkeypatch.undo()
    use(app, Scripted("plan_trip"))
    await a_retry_gets_in_at_once(db_client, monkeypatch, "free-b")


async def test_the_lock_is_free_after_the_request_is_cancelled_mid_run(
    app: FastAPI, db_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A client that goes away while the model is working makes the server cancel the stream's
    anyio scope. The route's stream is driven here inside such a scope: anyio cancellation is
    level-triggered, so every await in the stream's `finally` is cancelled again unless the lock's
    release is shielded."""
    script = Scripted("plan_trip", Extracted(when="June"))
    gate, entered = asyncio.Event(), asyncio.Event()
    team: Team = script.team()
    inner = team.classify

    async def slow(text: str, history: Sequence[TurnSummary]) -> Classified:
        entered.set()
        await gate.wait()
        return await inner(text, history)

    app.state.team = replace(team, classify=slow)
    request = SimpleNamespace(app=app)
    lock = await take_first_message_lock(app.state.engine, "free-c")
    hold = Hold(acquire_run("free-c-trip"), lock)
    unlocked: list[bool] = []
    execute = AsyncConnection.execute

    async def watched(self: AsyncConnection, statement: Any, *args: Any, **kwargs: Any) -> Any:
        result = await execute(self, statement, *args, **kwargs)
        if "pg_advisory_unlock" in str(statement):
            unlocked.append(True)  # the unlock ran to the end
        return result

    monkeypatch.setattr(AsyncConnection, "execute", watched)
    stream = _agent_stream(
        request,  # type: ignore[arg-type]
        hold,
        None,
        ChatInput.model_validate(body("June please", "free-c")),
        "free-c-trip",
    )
    scope = anyio.CancelScope()

    async def drive() -> None:
        with scope:
            async for _ in stream:
                pass

    task = asyncio.create_task(drive())
    with anyio.fail_after(5):  # a broken lock fails fast instead of hanging
        await entered.wait()
    scope.cancel()
    await task
    assert unlocked == [True]  # the unlock ran to the end, not cancelled with the stream
    app.state.team = team
    await a_retry_gets_in_at_once(db_client, monkeypatch, "free-c")


async def test_a_hanging_unlock_is_given_up_and_the_connection_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A half-open socket can leave `pg_advisory_unlock` waiting for ever: release must return
    within its bound, and the connection must still be invalidated and closed."""
    monkeypatch.setattr("app.chat.first_lock.UNLOCK_SECONDS", 0.2)
    steps: list[str] = []

    class Hanging:
        async def execute(self, *args: Any, **kwargs: Any) -> None:
            await asyncio.Event().wait()

        async def invalidate(self) -> None:
            steps.append("invalidate")

        async def close(self) -> None:
            steps.append("close")

    lock = FirstMessageLock(Hanging(), 1)  # type: ignore[arg-type]
    with anyio.fail_after(3):
        await lock.release()
    assert steps == ["invalidate", "close"]


async def test_the_connection_is_closed_even_if_invalidating_it_fails() -> None:
    steps: list[str] = []

    class Failing:
        async def execute(self, *args: Any, **kwargs: Any) -> None:
            return None

        async def invalidate(self) -> None:
            steps.append("invalidate")
            raise RuntimeError("invalidate failed")

        async def close(self) -> None:
            steps.append("close")

    lock = FirstMessageLock(Failing(), 1)  # type: ignore[arg-type]
    with anyio.fail_after(3):
        await lock.release()  # must not raise
    assert steps == ["invalidate", "close"]


class _BusyConn:
    """A fake lock connection that never gets the lock, for the acquire path's clean-up."""

    def __init__(self, steps: list[str], invalidate: str) -> None:
        self.steps = steps
        self.mode = invalidate

    async def execution_options(self, **kwargs: Any) -> _BusyConn:
        return self

    async def scalar(self, *args: Any, **kwargs: Any) -> bool:
        return False

    async def invalidate(self) -> None:
        self.steps.append("invalidate")
        if self.mode == "raise":
            raise RuntimeError("invalidate failed")
        if self.mode == "hang":
            await asyncio.Event().wait()

    async def close(self) -> None:
        self.steps.append("close")


def _busy_engine(steps: list[str], invalidate: str) -> Any:
    async def connect() -> _BusyConn:
        return _BusyConn(steps, invalidate)

    return SimpleNamespace(connect=connect)


async def test_a_failed_invalidate_while_taking_the_lock_still_closes_and_reports_busy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.chat.first_lock.LOCK_WAIT_SECONDS", 0.0)
    steps: list[str] = []
    with anyio.fail_after(3), pytest.raises(RunInProgress):
        await take_first_message_lock(_busy_engine(steps, "raise"), "busy-raise")
    assert steps == ["invalidate", "close"]


async def test_a_hanging_invalidate_while_taking_the_lock_is_given_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.chat.first_lock.LOCK_WAIT_SECONDS", 0.0)
    monkeypatch.setattr("app.chat.first_lock.UNLOCK_SECONDS", 0.2)
    steps: list[str] = []
    with anyio.fail_after(3), pytest.raises(RunInProgress):
        await take_first_message_lock(_busy_engine(steps, "hang"), "busy-hang")
    assert steps == ["invalidate", "close"]


@pytest.mark.parametrize(
    ("error", "name", "reason"),
    [
        (BaselineError("no brief step"), "BaselineError", "no brief step"),
        (ClassifierError("SchemaMismatch"), "ClassifierError", "SchemaMismatch"),
        (BriefAgentError("no structured answer"), "BriefAgentError", "no structured answer"),
    ],
)
async def test_a_failed_run_logs_the_agent_error_reason_and_nothing_else(
    app: FastAPI, db_client: httpx.AsyncClient, error: Exception, name: str, reason: str
) -> None:
    """The three agent errors carry a fixed string from code (the module that raises them), so the
    log names it. The event on the wire stays the plain `run_failed`.
    Source: BaselineError, ClassifierError and BriefAgentError raise sites in app/agents/."""
    script = Scripted("plan_trip", Extracted(when="June"))
    script.fail = error
    use(app, script)
    with capture_logs() as logs:
        events = parse((await db_client.post("/v1/chat", json=body("June please", "kind-a"))).text)
    failed = [entry for entry in logs if entry["event"] == "chat_run_failed"]
    assert len(failed) == 1
    assert failed[0]["error"] == name
    assert failed[0]["reason"] == reason
    assert events[-1].type == "RUN_ERROR"
    assert events[-1].code == "run_failed"
    assert events[-1].message == ERROR_TEXT


async def test_a_failed_run_with_any_other_error_logs_only_its_class_name(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """An unknown exception's message may hold anything, the traveller's words included: it is
    never logged. Working: the message below holds the words "Lisbon in June", which must be in
    no log value. Source: the rule in the plan for #235 (P3-5)."""
    script = Scripted("plan_trip", Extracted(when="June"))
    script.fail = RuntimeError("Lisbon in June")
    use(app, script)
    with capture_logs() as logs:
        await db_client.post("/v1/chat", json=body("June please", "kind-b"))
    failed = [entry for entry in logs if entry["event"] == "chat_run_failed"]
    assert len(failed) == 1
    assert failed[0]["error"] == "RuntimeError"
    assert "reason" not in failed[0]
    assert "Lisbon" not in repr(logs)


# A `daylight` card saved before #268: dates not set, but day 20, which the contract now refuses.
STALE_CARD: dict[str, Any] = {
    "kind": "daylight",
    "state": "filled",
    "place": "Lisbon",
    "day": "2027-05-20",
    "dates_set": False,
    "sources": [{"status": "live", "source": "sunrise-sunset.org"}],
}
ODD_ITEMS: list[Any] = [None, "oops", 3, [], {"kind": 7}]


def _layover_message(widgets: list[Any]) -> StoredMessage:
    return StoredMessage(
        seq=2,
        role="layover",
        text="",
        widgets=widgets,
        client_message_id=None,
        created_at=datetime(2026, 12, 13, tzinfo=UTC),
    )


async def test_a_replayed_reply_shows_a_bad_card_as_unloadable(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """#289: "Try again" on a saved reply gives the same card a reload does, not a gap."""
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "Daylight?", [], UUID_5)
    await append_message(
        db_session, trip_id, "layover", "Here.", [STALE_CARD], reply_to_client_message_id=UUID_5
    )
    await db_session.commit()
    events = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Daylight?", UUID_5))).text
    )
    assert events[-1].type == "RUN_FINISHED"
    [card] = [e for e in events if e.type == "ACTIVITY_SNAPSHOT"]
    assert card.activity_type == "unloadable"
    assert getattr(card.content, "original_kind", None) == "daylight"


async def test_odd_stored_items_never_fail_a_chat_turn(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    assert pending_choices([_layover_message(ODD_ITEMS)]) == ()
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "Daylight?", [], UUID_6)
    await append_message(
        db_session, trip_id, "layover", "Here.", ODD_ITEMS, reply_to_client_message_id=UUID_6
    )
    await db_session.commit()
    events = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("Daylight?", UUID_6))).text
    )
    assert events[-1].type == "RUN_FINISHED"
    assert [e.activity_type for e in events if e.type == "ACTIVITY_SNAPSHOT"] == ["unloadable"] * 5


def test_pending_choices_reads_choices_beside_a_bad_card() -> None:
    man = find_departure("MAN")
    lhr = find_departure("LHR")
    assert isinstance(man, Found)
    assert isinstance(lhr, Found)
    choices: dict[str, Any] = {
        "kind": "choices",
        "state": "filled",
        "question": "Which one?",
        "options": [
            {"label": "Manchester", "value": "MAN", "departure": man.departure.model_dump()},
            {"label": "Heathrow", "value": "LHR", "departure": lhr.departure.model_dump()},
        ],
        "sources": [{"status": "live", "source": "Layover"}],
    }
    found = pending_choices([_layover_message([STALE_CARD, "oops", choices])])
    assert found == (man.departure, lhr.departure)


def saved_seqs(events: list[Any]) -> list[int]:
    return [e.value.message_seq for e in events if e.type == "CUSTOM" and e.name == "reply_saved"]


async def test_a_run_streams_the_saved_replys_position(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    """3c: a pin points at the saved position, so the stream says which saved reply it is,
    before the reply's text and cards."""
    use(app, Scripted("plan_trip", Extracted(when="June")))
    events = parse((await db_client.post("/v1/chat", json=body("June please", UUID_6))).text)
    [seq] = saved_seqs(events)
    trip_id = next(
        e.value.trip_id for e in events if e.type == "CUSTOM" and e.name == "trip_created"
    )
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [(m["seq"], m["role"]) for m in trip["messages"]] == [(1, "traveller"), (seq, "layover")]
    saved_at = next(
        i for i, e in enumerate(events) if e.type == "CUSTOM" and e.name == "reply_saved"
    )
    first_reply_event = next(
        i for i, e in enumerate(events) if e.type.startswith(("TEXT_", "ACTIVITY"))
    )
    assert saved_at < first_reply_event


async def test_a_retry_replay_streams_the_original_saved_position(
    app: FastAPI, db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """A replayed reply carries its own original position, not the newest reply's: another tab can
    have added newer replies in between."""
    trip_id = await create_trip(db_session)
    use(app, Scripted("plan_trip", Extracted(when="June")))
    first = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June", UUID_7))).text
    )
    [original] = saved_seqs(first)
    # A newer message and reply from "another tab".
    await db_client.post(
        f"/v1/trips/{trip_id}/chat",
        json={"runId": "run-2", "message": {"id": UUID_1, "content": "More"}},
    )
    again = parse(
        (await db_client.post(f"/v1/trips/{trip_id}/chat", json=body("June", UUID_7))).text
    )
    assert saved_seqs(again) == [original]
    assert said(again) == said(first)


async def test_a_run_with_no_kept_reply_streams_no_position(
    app: FastAPI, db_client: httpx.AsyncClient
) -> None:
    use(app, Scripted("not_travel"))
    events = parse(
        (await db_client.post("/v1/chat", json=body("Should I buy shares?", UUID_2))).text
    )
    assert saved_seqs(events) == []
