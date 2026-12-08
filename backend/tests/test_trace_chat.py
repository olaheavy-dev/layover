"""One chat message, one trace (#221): the route, the agents, the model gateway and the database
queries of a `POST /v1/chat` share a trace ID, no span holds the message text, and the local
set-up exports only to the local OTLP endpoint. No model is called (scripted replies), and nothing
leaves the process."""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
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

from app.llm.maf import tracing
from app.main import create_app, telemetry_config
from app.settings import Settings

pytestmark = pytest.mark.anyio

MESSAGE = "How do I get around Lisbon?"  # a scripted message (app/llm/maf/scripted_replies.json)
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
    tracing.configure(settings, exporter=Collected())
    provider = trace.get_tracer_provider()
    assert isinstance(provider, TracerProvider)
    exporter = Collected()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    yield provider, exporter
    exporter.on = False


def text_of(span: ReadableSpan) -> str:
    parts = [span.name, repr(dict(span.attributes or {}))]
    for event in span.events:
        parts.append(event.name + repr(dict(event.attributes or {})))
    return "\n".join(parts)


async def test_one_chat_message_gives_one_trace(
    collected: tuple[TracerProvider, Collected], database_url: str
) -> None:
    provider, exporter = collected
    settings = Settings(_env_file=None, app_env="local", database_url=SecretStr(database_url))
    app = create_app(settings, telemetry={"tracer_provider": provider})
    body = {"runId": "run-1", "message": {"id": str(uuid.uuid4()), "content": MESSAGE}}
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # `post` reads the whole streamed answer before it returns.
            response = await client.post("/v1/chat", json=body, headers={"X-Dev-User": "u1"})
            assert response.status_code == 200
    spans = [s for s in exporter.spans if s.context is not None]

    [route] = [s for s in spans if s.name == "POST /v1/chat"]
    assert route.context is not None
    trace_id = route.context.trace_id
    # Every span finished during the request is in the route's trace, none in a trace of its own.
    assert {s.context.trace_id for s in spans if s.context} == {trace_id}

    def scope(span: ReadableSpan) -> str:
        return span.instrumentation_scope.name if span.instrumentation_scope else ""

    agent_spans = [s for s in spans if scope(s) == "agent_framework"]
    assert agent_spans
    assert any(s.name == "llm.call" and scope(s) == tracing.SCOPE for s in spans)
    database = [s for s in spans if (s.attributes or {}).get("db.system") == "postgresql"]
    assert database
    # A row is saved after the agent run starts (the trip's messages), in the same trace.
    started = min(s.start_time for s in agent_spans if s.start_time is not None)
    assert any(
        s.name == "INSERT" and s.start_time is not None and s.start_time > started for s in database
    )

    # No span holds the message. The place may appear in the search query the agent builds (a
    # place name is the point of the search), so only the whole message text is ruled out.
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
    config = telemetry_config(local, overrides)
    assert "auto_configure" not in config  # the test environment would set it to False

    # The gateway, configured for the local set-up: it adds no exporter of its own (LangSmith is
    # refused at start-up, decision 0016) and keeps prompts and answers out of spans.
    configured = tracing.configure(local)
    assert configured.processor is None
    assert OBSERVABILITY_SETTINGS.enable_sensitive_data is False
    assert OBSERVABILITY_SETTINGS._executed_setup is True

    app = create_app(local, telemetry=overrides)
    async with LifespanManager(app):
        pass
    processors = provider._active_span_processor._span_processors
    exporters: list[Any] = []
    for processor in processors:
        assert isinstance(processor, BatchSpanProcessor)
        exporters.append(processor.span_exporter)
    assert len(exporters) == 1
    assert isinstance(exporters[0], OTLPSpanExporter)
    assert exporters[0]._endpoint.startswith(LOCAL_OTLP)
    with pytest.raises(ValueError, match="LANGSMITH_TRACING"):
        Settings(_env_file=None, app_env="local", langsmith_tracing=True)
