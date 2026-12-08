"""One chat message, one trace (#221): the route, the agents, the model gateway and the database
queries of a `POST /v1/chat` share a trace ID, no span holds the message text, and the local
set-up exports only to the local OTLP endpoint. No model is called (scripted replies), and nothing
leaves the process."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
from agent_framework.observability import OBSERVABILITY_SETTINGS
from asgi_lifespan import LifespanManager
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.llm.maf import tracing
from app.main import create_app, telemetry_config
from app.settings import Settings

pytestmark = pytest.mark.anyio

MESSAGE = "How do I get around Lisbon?"  # a scripted message (app/llm/maf/scripted_replies.json)
TRACE_ID = 0x0AF7651916CD43DD8448EB211C80319C
PARENT_SPAN_ID = 0xB7AD6B7169203331
TRACEPARENT = f"00-{TRACE_ID:032x}-{PARENT_SPAN_ID:016x}-01"
LOCAL_OTLP = "http://localhost:4318"


class Collected(SpanExporter):
    """Keeps finished spans while `on`; switched off after the test, because OpenTelemetry lets a
    process-wide provider be set once and never lets a processor be removed."""

    def __init__(self) -> None:
        self.spans: list[ReadableSpan] = []
        self.on = True

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        if self.on:
            self.spans.extend(spans)
        return SpanExportResult.SUCCESS


@pytest.fixture
def collected(settings: Settings) -> Iterator[tuple[TracerProvider, Collected]]:
    # Same approach as test_llm_maf_tracing: the gateway's configure() makes or reuses the one
    # process-wide SDK provider, so these tests run in any order with the rest of the suite.
    leftover = Collected()
    configured = tracing.configure(settings, exporter=leftover)
    provider = trace.get_tracer_provider()
    assert isinstance(provider, TracerProvider)
    exporter = Collected()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    yield provider, exporter
    exporter.on = False
    leftover.on = False
    configured.shutdown()


def statement(span: ReadableSpan) -> str:
    return str((span.attributes or {}).get("db.statement", ""))


def _processors(provider: Any) -> tuple[Any, ...]:
    """The span processors of an SDK provider (none for the API's placeholder provider)."""
    if not isinstance(provider, TracerProvider):
        return ()
    return tuple(provider._active_span_processor._span_processors)


def text_of(span: ReadableSpan) -> str:
    parts = [span.name, repr(dict(span.attributes or {})), span.status.description or ""]
    for event in span.events:
        parts.append(event.name + repr(dict(event.attributes or {})))
    for link in span.links:
        parts.append(repr(dict(link.attributes or {})))
    return "\n".join(parts)


SPEND_COLUMNS = {
    "llm_spend_day": ("day",),
    "llm_spend_user_day": ("day", "user_ref"),
}


async def _snapshot(database_url: str) -> dict[str, Any]:
    """What is in the database now: trip and call IDs, and every row of the two spend tables
    (keyed by their primary keys)."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            trips = {row[0] for row in await connection.execute(text("SELECT id FROM trips"))}
            calls = {row[0] for row in await connection.execute(text("SELECT id FROM llm_call"))}
            spend: dict[str, dict[tuple[Any, ...], dict[str, Any]]] = {}
            for table, keys in SPEND_COLUMNS.items():
                result = await connection.execute(text(f"SELECT * FROM {table}"))  # noqa: S608
                spend[table] = {
                    tuple(row[key] for key in keys): dict(row) for row in result.mappings().all()
                }
            return {"trips": trips, "calls": calls, "spend": spend}
    finally:
        await engine.dispose()


async def _restore(database_url: str, before: dict[str, Any]) -> None:
    """Remove only what this test's request created and put changed spend rows back as they were,
    so no later test finds them and a database someone pointed TEST_DATABASE_URL at keeps its real
    trips and spend. Not a savepoint on `db_session`: a connection opened before the database
    instrumentation starts is never traced, so the INSERT spans would be missing. The
    first-message lock's own connection holds no rows."""
    after = await _snapshot(database_url)
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            for trip_id in after["trips"] - before["trips"]:  # messages and briefs cascade
                await connection.execute(text("DELETE FROM trips WHERE id = :id"), {"id": trip_id})
            for call_id in after["calls"] - before["calls"]:
                await connection.execute(
                    text("DELETE FROM llm_call WHERE id = :id"), {"id": call_id}
                )
            for table, keys in SPEND_COLUMNS.items():
                where = " AND ".join(f"{key} = :{key}" for key in keys)
                for key, row in after["spend"][table].items():
                    old = before["spend"][table].get(key)
                    if old is None:
                        await connection.execute(
                            text(f"DELETE FROM {table} WHERE {where}"),  # noqa: S608 - fixed names
                            row_keys(keys, key),
                        )
                    elif old != row:
                        sets = ", ".join(f"{c} = :{c}" for c in old if c not in keys)
                        await connection.execute(
                            text(f"UPDATE {table} SET {sets} WHERE {where}"),  # noqa: S608
                            old,
                        )
    finally:
        await engine.dispose()


def row_keys(keys: tuple[str, ...], values: tuple[Any, ...]) -> dict[str, Any]:
    return dict(zip(keys, values, strict=True))


UNRELATED_TRIP = "e3-unrelated-trip"


async def _unseed(database_url: str, today: date, *, trip: bool, spend: bool) -> None:
    """Remove only the seed rows this test inserted: on a database that already held a trip with
    that id or a spend row for today, those rows are real and stay."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.begin() as connection:
        if trip:
            await connection.execute(
                text("DELETE FROM trips WHERE id = :id"), {"id": UNRELATED_TRIP}
            )
        if spend:
            await connection.execute(
                text("DELETE FROM llm_spend_day WHERE day = :day"), {"day": today}
            )
    await engine.dispose()


# block_network: model providers stay unreachable; the test database on this machine does not.
@pytest.mark.block_network
async def test_one_chat_message_gives_one_trace(
    collected: tuple[TracerProvider, Collected],
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider, exporter = collected
    # `Settings` reads the environment: a shell with CHAT_REPLIES=agents and a key must never make
    # this test pay for a model call. Scripted is forced, and no key can be read.
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "TAVILY_API_KEY", "CHAT_REPLIES"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(
        _env_file=None,
        app_env="local",
        chat_replies="scripted",
        database_url=SecretStr(database_url),
    )
    # No auto set-up from a developer's shell: it would put a live exporter on the provider.
    telemetry: Any = {"tracer_provider": provider, "auto_configure": False}
    app = create_app(settings, telemetry=telemetry)
    assert app.state.settings.chat_mode == "scripted"
    body = {"runId": "run-1", "message": {"id": str(uuid.uuid4()), "content": MESSAGE}}
    # An unrelated trip and today's spend row, as a real database would hold: both must come out
    # of the request unchanged.
    today = datetime.now(UTC).date()
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.begin() as connection:
        seeded_trip = (
            await connection.execute(
                text("INSERT INTO trips (id) VALUES (:id) ON CONFLICT DO NOTHING"),
                {"id": UNRELATED_TRIP},
            )
        ).rowcount == 1
        seeded_spend = (
            await connection.execute(
                text(
                    "INSERT INTO llm_spend_day (day, committed_micro_usd, warned)"
                    " VALUES (:day, 7, false) ON CONFLICT DO NOTHING"
                ),
                {"day": today},
            )
        ).rowcount == 1
    await engine.dispose()
    before = await _snapshot(database_url)
    assert UNRELATED_TRIP in before["trips"]
    try:
        async with LifespanManager(app) as manager:
            transport = httpx.ASGITransport(app=manager.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                # The website's `traceparent` (W3C Trace Context: version, trace ID, parent span
                # ID, flags): the backend must join that trace, not start one. `post` reads the
                # whole streamed answer before it returns.
                headers = {"X-Dev-User": "u1", "traceparent": TRACEPARENT}
                response = await client.post("/v1/chat", json=body, headers=headers)
                assert response.status_code == 200
    finally:
        after_request = await _snapshot(database_url)
        await _restore(database_url, before)
        restored = await _snapshot(database_url)
        await _unseed(database_url, today, trip=seeded_trip, spend=seeded_spend)
    # The request did write rows (else the clean-up proves nothing)...
    assert after_request["trips"] - before["trips"]
    assert after_request["calls"] - before["calls"]
    # ...and afterwards the database is as it was, the unrelated trip and the spend row included.
    assert restored == before
    # Today's spend row is in the snapshot: the seed's, or a real one that was already there.
    assert (today,) in before["spend"]["llm_spend_day"]
    spans = [s for s in exporter.spans if s.context is not None]

    [route] = [s for s in spans if s.name == "POST /v1/chat"]
    assert route.context is not None
    trace_id = route.context.trace_id
    # The route joined the website's trace: same trace ID, the website's span as its parent.
    assert trace_id == TRACE_ID
    assert route.parent is not None
    assert route.parent.span_id == PARENT_SPAN_ID
    # Every span finished during the request is in that trace, none in a trace of its own.
    assert {s.context.trace_id for s in spans if s.context} == {TRACE_ID}

    def scope(span: ReadableSpan) -> str:
        return span.instrumentation_scope.name if span.instrumentation_scope else ""

    agent_spans = [s for s in spans if scope(s) == "agent_framework"]
    assert any(s.name.startswith("invoke_agent") for s in agent_spans)
    assert any(s.name.startswith("chat") for s in agent_spans)
    assert any(s.name == "llm.call" and scope(s) == tracing.SCOPE for s in spans)
    database = [s for s in spans if (s.attributes or {}).get("db.system") == "postgresql"]
    assert database
    # The reply is saved (a trip message row) after the agent run starts, in the same trace.
    started = min(s.start_time for s in agent_spans if s.start_time is not None)
    assert any(
        s.name == "INSERT"
        and "INSERT INTO trip" in statement(s)
        and s.start_time is not None
        and s.start_time > started
        for s in database
    )
    # The first-message lock holds its own connection; its queries are in the trace too, the
    # unlock at the very end of the stream.
    assert any("pg_try_advisory_lock" in statement(s) for s in database)
    assert any("pg_advisory_unlock" in statement(s) for s in database)

    # No span holds the message, or even its place.
    assert not [s.name for s in spans if "lisbon" in text_of(s).lower()]
    assert not [s.name for s in spans if MESSAGE in text_of(s)]


async def test_no_exporter_but_local_otlp(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The local set-up exports to the local OTLP endpoint and nowhere else. FastAPI's auto
    set-up is run on a provider of this test's own: running it on the process-wide provider would
    leave a real exporter on it for every later test, and OpenTelemetry cannot remove one."""
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", LOCAL_OTLP)
    local = Settings(_env_file=None, app_env="local")
    provider = TracerProvider(shutdown_on_exit=False)
    # Traces only: metrics and logs would set up process-wide providers with live exporters.
    overrides: Any = {"tracer_provider": provider, "metrics": False, "logs": False}
    try:
        config = telemetry_config(local, overrides)
        assert "auto_configure" not in config  # the test environment would set it to False

        # The gateway, configured for the local set-up: it adds no exporter of its own (LangSmith is
        # refused at start-up, decision 0016) and keeps prompts and answers out of spans.
        before = trace.get_tracer_provider()
        before_processors = _processors(before)
        configured = tracing.configure(local)
        assert configured.processor is None
        assert OBSERVABILITY_SETTINGS.enable_sensitive_data is False
        assert OBSERVABILITY_SETTINGS._executed_setup is True

        app = create_app(local, telemetry=overrides)
        async with LifespanManager(app):
            pass
        # Nothing was added to the process-wide provider (or put in its place) by the gateway or the
        # app's start-up: it holds the same processors as before.
        after = trace.get_tracer_provider()
        assert after is before
        assert _processors(after) == before_processors
        processors = provider._active_span_processor._span_processors
        exporters: list[Any] = []
        for processor in processors:
            assert isinstance(processor, BatchSpanProcessor)
            exporters.append(processor.span_exporter)
        assert len(exporters) == 1
        assert isinstance(exporters[0], OTLPSpanExporter)
        # `_endpoint` is private to opentelemetry-exporter-otlp-proto-http (read here at the
        # pinned version, 1.45.1 in uv.lock); the exporter adds the traces path to the endpoint.
        assert exporters[0]._endpoint == f"{LOCAL_OTLP}/v1/traces"
    finally:
        provider.shutdown()
    with pytest.raises(ValueError, match="LANGSMITH_TRACING"):
        Settings(_env_file=None, app_env="local", langsmith_tracing=True)


async def test_the_clean_up_leaves_a_spend_row_it_did_not_seed(database_url: str) -> None:
    """On a database that already holds today's spend row, the seed's clean-up must not remove it:
    `_unseed` deletes only what this test inserted."""
    today = datetime.now(UTC).date()
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.begin() as connection:
        existed = (
            await connection.execute(
                text("SELECT 1 FROM llm_spend_day WHERE day = :day"), {"day": today}
            )
        ).first() is not None
        if not existed:
            await connection.execute(
                text(
                    "INSERT INTO llm_spend_day (day, committed_micro_usd, warned)"
                    " VALUES (:day, 99, false)"
                ),
                {"day": today},
            )
    try:
        await _unseed(database_url, today, trip=False, spend=False)
        async with engine.begin() as connection:
            row = (
                await connection.execute(
                    text("SELECT 1 FROM llm_spend_day WHERE day = :day"), {"day": today}
                )
            ).first()
        assert row is not None
    finally:
        if not existed:
            async with engine.begin() as connection:
                await connection.execute(
                    text("DELETE FROM llm_spend_day WHERE day = :day"), {"day": today}
                )
        await engine.dispose()
