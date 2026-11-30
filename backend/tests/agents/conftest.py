"""Fixtures for Layover's agent tests: the agents' gateways on the test database, and replayed
model answers.

Every test here that calls a model is marked `vcr` and `block_network` and replays its cassette in
tests/agents/cassettes/<module>/. A missing cassette fails the test (it is never skipped quietly).
Record them with `make record-agents` (Anthropic key in ANTHROPIC_API_KEY, a small spend cap, and
Layover's monthly limit), then check each cassette holds no key or personal data.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.models import AgentModels
from app.settings import Settings

CASSETTES = Path(__file__).parent / "cassettes"
# A fixed UTC day for the budget rows, so the month check never meets real spend.
DAY = date(2026, 1, 8)


@pytest.fixture
def cassette_needed(request: pytest.FixtureRequest) -> None:
    recording = request.config.getoption("--record-mode") not in (None, "none")
    path = CASSETTES / request.node.module.__name__.split(".")[-1] / f"{request.node.name}.yaml"
    if not recording and not path.exists():
        pytest.fail(
            f"no recorded answer at {path.relative_to(CASSETTES.parent)}: make record-agents"
        )


@pytest.fixture
async def models(settings: Settings, db_session: AsyncSession) -> AsyncIterator[AgentModels]:
    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    agent_models = AgentModels(settings, lambda: sessions, today=lambda: DAY)
    try:
        yield agent_models
    finally:
        await agent_models.aclose()
