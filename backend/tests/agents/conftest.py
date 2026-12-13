"""Fixtures for Layover's agent tests: the agents' gateways on the test database, and replayed
model answers.

Every test here that calls a model is marked `vcr` and `block_network` and replays its cassette in
tests/agents/cassettes/<module>/. A missing cassette fails the test (it is never skipped quietly).
Record them with `make record-agents` (Anthropic key in ANTHROPIC_API_KEY), then check each
cassette holds no key or personal data.

Spending while recording: each test's budget rows live in the test database and are rolled back,
so neither the gateway's daily budget nor Layover's monthly check can see a recording run's spend.
`cassette_needed` below adds up what every recorded call cost (the gateway's own `llm_call` rows,
read before each rollback; a replayed cassette is not counted) and, once the total reaches
LLM_DAILY_BUDGET_USD (`budget=` on `make record-agents`, $0.50 by default), stops the run before
its next test. The test that crosses the cap still finishes, so a run can go past it by up to one
test's calls. The month's real spend is Anthropic's console's to show;
count a recording run's cost from its cassettes' usage and say it in the PR.

Which make target records which cassettes: `make record-llm` records the template's own cassettes
(tests/cassettes/) and `make record-agents` records these. Pytest calls this folder's collection
hook for every test of the run, so `pytest_collection_modifyitems` below drops the agents' tests
from a recording run unless RECORD_AGENTS=1 (which `make record-agents` sets). They are deselected,
so pytest's summary counts them, and replay (`make check`) still collects and runs them.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.models import AgentModels
from app.llm.core.budget import LlmCall
from app.mcp.server import build_server
from app.settings import Settings
from app.tools.query_check import SearchRefused
from app.tools.search_query import SearchQuery

CASSETTES = Path(__file__).parent / "cassettes"
# A fixed UTC day for the budget rows, so the month check never meets real spend.
DAY = date(2026, 1, 8)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """A recording run (`make record-llm`) leaves out the agents' tests: they record with the
    Anthropic models and `make record-agents`, and the template's run would spend on them too."""
    recording = config.getoption("--record-mode") not in (None, "none")
    if not recording or os.environ.get("RECORD_AGENTS") == "1":
        return
    here = Path(__file__).parent
    kept = [item for item in items if here not in item.path.parents]
    dropped = [item for item in items if here in item.path.parents]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
        items[:] = kept
        reporter = config.pluginmanager.get_plugin("terminalreporter")
        if reporter is not None:
            reporter.write_line(
                f"{len(dropped)} agents' tests left out of this recording run: "
                "record them with make record-agents (RECORD_AGENTS=1)"
            )


@pytest.fixture
async def models(settings: Settings, db_session: AsyncSession) -> AsyncIterator[AgentModels]:
    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    # These tests replay recorded model answers, so they ask for the agents, not the script.
    agents = settings.model_copy(update={"chat_replies": "agents"})
    agent_models = AgentModels(agents, lambda: sessions, today=lambda: DAY)
    try:
        yield agent_models
    finally:
        await agent_models.aclose()


# What the recorded calls of this pytest run cost so far, in micro-USD.
_RECORDED: dict[str, int] = {"micro_usd": 0}


@pytest.fixture
async def cassette_needed(
    request: pytest.FixtureRequest, settings: Settings, db_session: AsyncSession
) -> AsyncIterator[None]:
    """Replaying: a missing cassette fails the test (it is never skipped quietly). Recording: the
    run stops once its recorded calls reach the cap (see the module notes)."""
    recording = request.config.getoption("--record-mode") not in (None, "none")
    path = CASSETTES / request.node.module.__name__.split(".")[-1] / f"{request.node.name}.yaml"
    if not recording:
        if not path.exists():
            pytest.fail(
                f"no recorded answer at {path.relative_to(CASSETTES.parent)}: make record-agents"
            )
        yield
        return
    # In "once" mode an existing cassette is replayed and costs nothing, so it is not counted.
    new = request.config.getoption("--record-mode") != "once" or not path.exists()
    cap = int(settings.llm_daily_budget_usd * 1_000_000)
    if _RECORDED["micro_usd"] >= cap:
        pytest.exit(f"recording stopped: this run's calls reached the cap ({cap} micro-USD)", 2)
    yield
    spent = await db_session.scalar(
        select(
            func.coalesce(
                func.sum(func.coalesce(LlmCall.cost_micro_usd, LlmCall.reserved_micro_usd)), 0
            )
        )
    )
    if new:
        _RECORDED["micro_usd"] += int(spent or 0)


@pytest.fixture
def server() -> MCPServer:
    """Layover's MCP server for the brief agent's `find_departure`. Its search is never called here
    and refuses if it is."""

    async def no_search(query: SearchQuery) -> SearchRefused:
        return SearchRefused(reason="no_trip")

    return build_server(no_search)
