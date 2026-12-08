"""The scripted model (PR E1, Task 1): the chat's replies outside production, with no model call.

It sits where the provider's client would, inside the gateway's middleware chain, and answers the
agents' structured outputs from `scripted_replies.json`, keyed by agent and exact traveller text.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import date

import pytest
from anyio import fail_after
from mcp.server.mcpserver import MCPServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from app.agents.brief import extract
from app.agents.classifier import classify
from app.agents.models import AgentModels
from app.brief.state import BriefState
from app.llm.core.budget import LlmCall, LlmSpendDay
from app.llm.maf.gateway import check_chain
from app.llm.maf.scripted import NOT_SCRIPTED, ScriptedChatClient, load_script
from app.mcp.server import build_server
from app.settings import Settings
from app.tools.query_check import SearchRefused
from app.tools.search_query import SearchQuery

pytestmark = pytest.mark.anyio

DAY = date(2026, 1, 8)
NEW_TRIP = "Somewhere warm in May, about £800 for two, from Manchester"
DECLINED = "Should I buy shares?"


@pytest.fixture
async def scripted(settings: Settings, db_session: AsyncSession) -> AsyncIterator[AgentModels]:
    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    chosen = settings.model_copy(update={"chat_replies": "scripted"})
    models = AgentModels(chosen, lambda: sessions, today=lambda: DAY)
    try:
        yield models
    finally:
        await models.aclose()


@pytest.fixture
def server() -> MCPServer:
    """Layover's MCP server for the brief agent's `find_departure`; its search is never called."""

    async def no_search(query: SearchQuery) -> SearchRefused:
        return SearchRefused(reason="no_trip")

    return build_server(no_search)


def client_of(models: AgentModels, gateway_client: object) -> ScriptedChatClient:
    assert isinstance(gateway_client, ScriptedChatClient)
    return gateway_client


@pytest.mark.block_network
async def test_scripted_runs_through_the_gateway_chain(scripted: AgentModels) -> None:
    """The chain check passes on the scripted client, and a scripted message is answered."""
    gateway = await scripted.gateway("classifier")
    check_chain(gateway.client(), gateway.middleware)
    result = (await classify(NEW_TRIP, [], models=scripted)).result
    assert result.intent == "plan_trip"
    assert result.confident
    declined = (await classify(DECLINED, [], models=scripted)).result
    assert declined.intent == "not_travel"
    assert client_of(scripted, gateway.client()).calls == 2


@pytest.mark.block_network
async def test_scripted_call_is_recorded_at_zero_under_scripted(
    scripted: AgentModels, db_session: AsyncSession
) -> None:
    """Working: scripted calls report 0 tokens in and 0 out, so the cost is 0 micro-USD.

    Source: the scripted client's zero usage (`UsageDetails(0, 0)` in `app/llm/maf/scripted.py`)
    and the gateway's cost formula (`app/llm/core/prices.py`)."""
    await classify(NEW_TRIP, [], models=scripted)
    rows = (await db_session.scalars(select(LlmCall))).all()
    assert len(rows) == 1
    assert rows[0].model == "scripted"
    assert rows[0].cost_micro_usd == 0


@pytest.mark.block_network
async def test_personal_data_is_redacted_before_the_scripted_client_sees_it(
    scripted: AgentModels,
) -> None:
    """Redaction runs on the scripted path, in front of the client. A message with an email
    address never matches a script key (the script holds none), so the run fails, and what the
    client was given holds no address."""
    address = "jo.example@example.com"
    with pytest.raises(NOT_SCRIPTED):
        await classify(f"Somewhere warm in May, write to {address}", [], models=scripted)
    gateway = await scripted.gateway("classifier")
    client = client_of(scripted, gateway.client())
    given = " ".join(
        content.text or ""
        for message in client.seen[-1]
        for content in message.contents
        if content.type == "text"
    )
    assert "Somewhere warm in May" in given
    assert address not in given


def test_scripted_mode_is_logged_once_at_start_up(settings: Settings) -> None:
    """The `chat_replies_scripted` event is said when the models are built in scripted mode, and
    not in agents mode."""
    scripted = settings.model_copy(update={"chat_replies": "scripted"})
    agents = settings.model_copy(update={"chat_replies": "agents"})
    with capture_logs() as logs:
        AgentModels(scripted, lambda: None)  # type: ignore[arg-type,return-value]
        AgentModels(agents, lambda: None)  # type: ignore[arg-type,return-value]
    assert [log["event"] for log in logs].count("chat_replies_scripted") == 1


@pytest.mark.block_network
async def test_message_without_an_entry_raises_not_scripted(
    scripted: AgentModels, db_session: AsyncSession
) -> None:
    """Working: a scripted call is priced at zero rates, so its reservation is 0 micro-USD and a
    failure that keeps the reservation keeps 0. The row costs 0 and the day's committed spend
    (reserved plus settled) stays 0, so a missing entry never uses up the shared budget.

    Source: the zero price `install` gives the meter (`app/llm/maf/scripted.py`) and
    `prices.ceiling` (`app/llm/core/prices.py`), 0 tokens x 0 rate = 0."""
    with pytest.raises(NOT_SCRIPTED):
        await classify("A message nobody scripted", [], models=scripted)
    [row] = (await db_session.scalars(select(LlmCall))).all()
    assert row.status == "failed"
    assert row.reserved_micro_usd == 0
    assert row.cost_micro_usd == 0
    day = (await db_session.scalars(select(LlmSpendDay))).all()
    assert [d.committed_micro_usd for d in day] == [0]


@pytest.mark.block_network
async def test_a_real_models_unknown_failure_keeps_its_reservation(
    settings: Settings, db_session: AsyncSession
) -> None:
    """The safety the scripted zero price must not weaken: in agents mode the meter still prices
    at the real model, and an unknown failure keeps the whole reservation as the call's cost.

    Working: 1,000 input tokens at the model's highest input rate plus 100 output tokens at its
    output rate, rounded up (`prices.ceiling`), is above 0; `failed(None)` keeps it."""
    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    models = AgentModels(
        settings.model_copy(update={"chat_replies": "agents"}), lambda: sessions, today=lambda: DAY
    )
    try:
        meter = (await models.gateway("classifier")).meter
        call_id = uuid.uuid4()
        reserved = await meter.reserve(call_id, input_tokens=1_000, output_tokens=100)
        assert reserved > 0
        await meter.failed(call_id, None, streamed=False)
    finally:
        await models.aclose()
    [row] = (await db_session.scalars(select(LlmCall))).all()
    assert row.cost_micro_usd == row.reserved_micro_usd == reserved


@pytest.mark.block_network
async def test_classifier_entry_without_brief_entry_fails_not_hangs(
    scripted: AgentModels, server: MCPServer
) -> None:
    """A classifier entry alone does not answer the brief agent: it fails at once."""
    script = load_script()
    assert DECLINED in script["classifier"]
    assert DECLINED not in script["brief"]
    # The brief agent runs its tools in a task group: the error arrives in an exception group.
    with fail_after(5), pytest.RaisesGroup(NOT_SCRIPTED, flatten_subgroups=True):
        await extract(DECLINED, BriefState(), None, models=scripted, server=server)


@pytest.mark.block_network
async def test_brief_entry_answers_the_extractor(scripted: AgentModels, server: MCPServer) -> None:
    got = await extract(NEW_TRIP, BriefState(), None, models=scripted, server=server)
    assert got.when == "May"
    assert got.adults == 2


@pytest.mark.block_network
async def test_no_network(scripted: AgentModels) -> None:
    """block_network fails any outside connection; the scripted answer needs none."""
    assert (await classify(DECLINED, [], models=scripted)).result.intent == "not_travel"
