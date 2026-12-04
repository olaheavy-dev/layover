"""Test fixtures: an app per test, driven in-process through httpx with its lifespan running,
a real database for the tests that ask for one (db_session, db_client), and recorded model
responses for the tests marked vcr (cassettes in tests/cassettes/, replayed, never re-recorded:
`make record-llm` records them)."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
from alembic import command
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.db import get_session
from app.main import create_app
from app.settings import Settings
from tests import db
from tests.harness import Harness, load
from tests.langsmith_guard import lock_langsmith_off
from tests.models import AGENT_RECORDING_MODEL, CHAT_MODEL, EMBEDDING_MODEL
from tests.recording import missing_recording_keys

# Before langsmith first reads them (it caches them): tests and evals never send traces or sync
# results to LangSmith, whatever the shell or the dotenv file holds. Layover's guard (decision
# 0016): it lifts only by a later decision, not by setting LANGSMITH_API_KEY.
lock_langsmith_off(os.environ)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def is_eval_run() -> bool:
    """`make eval` (LLM_EVAL=1): the evals call the project's own model, so they follow the
    LLM_MODEL and EMBEDDING_MODEL it set (shell or backend/.env). `make check` unsets LLM_EVAL, so
    a shell that exports it cannot turn the normal tests live. Recording does not follow them: it
    uses the models pinned in tests/models.py, so replay keeps matching what was recorded."""
    return os.environ.get("LLM_EVAL") == "1"


def is_recording(config: pytest.Config) -> bool:
    return config.getoption("--record-mode") not in (None, "none")


@pytest.fixture(autouse=True)
def test_models(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    # The template has no default model, so a test names the models the cassettes were recorded
    # with (replaying and recording alike), whatever the developer's shell exports. A test of the
    # missing-model refusal deletes them again. Only the evals keep the environment's own models.
    if is_eval_run():
        return
    monkeypatch.setenv("LLM_MODEL", CHAT_MODEL)
    monkeypatch.setenv("EMBEDDING_MODEL", EMBEDDING_MODEL)


@pytest.fixture(scope="session", autouse=True)
def live_runs_need_models_and_a_key(request: pytest.FixtureRequest) -> None:
    # Replaying needs no key. Recording with a placeholder key would save the provider's 401, and
    # evals with no model chosen would have nothing to call.
    if is_recording(request.config):
        # Layover's agent cassettes (`make record-agents`) call Anthropic only, with the agents'
        # own models (app/agents/models.py), so they need its key and not the pinned models' keys.
        pinned = (CHAT_MODEL, EMBEDDING_MODEL)
        agents = (AGENT_RECORDING_MODEL, AGENT_RECORDING_MODEL)
        models = agents if os.environ.get("RECORD_AGENTS") == "1" else pinned
        absent = missing_recording_keys(*models, os.environ)
        if absent:
            pytest.exit(
                f"recording calls the real models: set {' and '.join(absent)}", returncode=2
            )
    if not is_eval_run():
        return
    missing = [n for n in ("LLM_MODEL", "EMBEDDING_MODEL") if not os.environ.get(n, "").strip()]
    if missing:
        pytest.exit(
            f"evals call your model: set {' and '.join(missing)} in the shell or "
            "backend/.env (their prices must be in app/llm/prices.py)",
            returncode=2,
        )


# The model frameworks the shared parity tests (tests/test_llm_parity_*.py) run against: the one
# this project chose with the `llm` answer (tests/harness/ has a module for each).
FRAMEWORKS = ["maf"]


@pytest.fixture(params=FRAMEWORKS)
def framework(request: pytest.FixtureRequest) -> Harness:
    """The harness of the framework under test; a parity test using it runs once per framework."""
    return load(request.param)


@pytest.fixture
def settings() -> Settings:
    # Placeholder keys for replay; the real ones, from the environment, only while recording.
    def key(name: str) -> SecretStr:
        return SecretStr(os.environ.get(name, "test-key"))

    return Settings(
        _env_file=None,
        app_env="test",
        openai_api_key=key("OPENAI_API_KEY"),
        anthropic_api_key=key("ANTHROPIC_API_KEY"),
        # Never a real Tavily key in tests, even when the shell has one: no test searches the web
        # (the `live` test in tests/tools/test_web_search.py reads its own).
        tavily_api_key=None,
    )


# A production database URL that is not the local default (the production guard refuses that).
PRODUCTION_DB = "postgresql+psycopg://app:secret@db.internal:5432/app"


@pytest.fixture
def production_values() -> dict[str, Any]:
    """The settings a production start needs because this project's parts have no safe default
    for them. Splat into Settings(app_env="production", **production_values)."""
    return {"database_url": PRODUCTION_DB}


@pytest.fixture
def expected_readiness_checks() -> set[str]:
    """The readiness checks a fresh app registers (storage adds one only when a bucket is set)."""
    return {"database"}


@pytest.fixture
def database_settings(database_url: str) -> dict[str, Any]:
    """Settings that point an app at the test database (empty in a project with no database)."""
    return {"database_url": SecretStr(database_url)}


# Sent with every recorded request, so never written to a cassette.
SECRET_HEADERS = ["authorization", "x-api-key", "openai-organization", "openai-project"]


def _keep_response_essentials(response: dict[str, Any]) -> dict[str, Any]:
    # Response headers carry organisation ids and cookies; replay needs only the content type.
    response["headers"] = {
        name: value
        for name, value in response["headers"].items()
        if name.lower() in {"content-type", "content-encoding"}
    }
    return response


@pytest.fixture(scope="session")
def vcr_config() -> dict[str, Any]:
    return {
        "filter_headers": SECRET_HEADERS,
        "before_record_response": _keep_response_essentials,
        "decode_compressed_response": True,
        # The body too: a changed prompt or setting is a cassette miss, not a stale answer.
        "match_on": ["method", "scheme", "host", "port", "path", "query", "body"],
        # The app's own in-process test client goes through httpx too; never record it.
        "ignore_hosts": ["test"],
    }


@pytest.fixture
def allowed_hosts() -> list[str]:
    """Hosts a block_network test may still reach: this machine (the test database, Docker's
    socket). Model providers are blocked unless a test is recording."""
    return ["127.0.0.1", "localhost", "::1", "/.*"]


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """A migrated database for the whole test session (see tests/db.py)."""
    for url in db.database_url():
        command.upgrade(db.alembic_config(url), "heads")
        yield url


@pytest.fixture
async def db_session(database_url: str) -> AsyncIterator[AsyncSession]:
    """A session whose work, commits included, is rolled back when the test ends."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()
    await engine.dispose()


@pytest.fixture
async def db_client(
    app: FastAPI, db_session: AsyncSession, database_url: str
) -> AsyncIterator[httpx.AsyncClient]:
    """Like client, with the whole app on the test database: requests use db_session, and code
    that opens sessions from app.state.sessionmaker joins the same rolled-back transaction."""

    async def session_override() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = session_override
    # The lifespan builds the engine from these settings: the test database, never a local one.
    app.state.settings = app.state.settings.model_copy(
        update={"database_url": SecretStr(database_url)}
    )
    async with LifespanManager(app) as manager:
        app.state.sessionmaker = app.state.budget_sessionmaker = async_sessionmaker(
            bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
