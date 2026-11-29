"""The chat and trip routes: until the agents exist, they stream a sample run (step 2, PR A)."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import chat as chat_routes
from app.contract.chat import ChatEvent
from app.main import create_app
from app.settings import Settings
from app.trips.store import append_message, create_trip

pytestmark = pytest.mark.anyio

EVENTS = TypeAdapter(ChatEvent)
BODY = {"runId": "run-1", "message": {"id": "m-1", "content": "A week in Lisbon in May"}}
UNKNOWN = "A" * 22  # well formed, but no such trip


def parse(text: str) -> list[Any]:
    frames = [f for f in text.split("\n\n") if f]
    assert all(f.startswith("data: ") for f in frames)
    return [EVENTS.validate_json(f.removeprefix("data: ")) for f in frames]


async def test_stream_is_server_sent_events(db_client: httpx.AsyncClient) -> None:
    response = await db_client.post("/v1/chat", json=BODY)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-store, no-transform"
    assert response.text.endswith("\n\n")
    assert response.text.startswith('data: {"type":"RUN_STARTED","threadId":')


async def test_events_parse_with_the_contract(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    events = parse((await db_client.post("/v1/chat", json=BODY)).text)
    assert events[0].type == "RUN_STARTED"
    assert events[-1].type in {"RUN_FINISHED", "RUN_ERROR"}
    trip_id = await create_trip(db_session)
    response = await db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY)
    assert response.status_code == 200
    assert parse(response.text)[0].type == "RUN_STARTED"


async def test_unknown_trip_is_404_problem(db_client: httpx.AsyncClient) -> None:
    for response in (
        await db_client.post(f"/v1/trips/{UNKNOWN}/chat", json=BODY),
        await db_client.get(f"/v1/trips/{UNKNOWN}"),
    ):
        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/problem+json")


async def test_bad_input_is_422_problem(db_client: httpx.AsyncClient) -> None:
    response = await db_client.post("/v1/chat", json={"runId": "r", "message": {"id": "m"}})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    too_long = {"runId": "r", "message": {"id": "m", "content": "x" * 4001}}
    assert (await db_client.post("/v1/chat", json=too_long)).status_code == 422


async def test_thread_id_must_match_path(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await create_trip(db_session)
    other = await db_client.post(f"/v1/trips/{trip_id}/chat", json={**BODY, "threadId": "other"})
    assert other.status_code == 422
    assert other.headers["content-type"].startswith("application/problem+json")
    same = await db_client.post(f"/v1/trips/{trip_id}/chat", json={**BODY, "threadId": trip_id})
    assert same.status_code == 200


@pytest.mark.parametrize("path", ["/v1/chat", f"/v1/trips/{UNKNOWN}/chat"])
async def test_only_json_is_accepted(db_client: httpx.AsyncClient, path: str) -> None:
    for content_type in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data"):
        response = await db_client.post(
            path, content=json.dumps(BODY), headers={"content-type": content_type}
        )
        assert response.status_code == 415, content_type
        assert response.headers["content-type"].startswith("application/problem+json")
    # JSON with a charset is still JSON.
    ok = await db_client.post(
        "/v1/chat",
        content=json.dumps(BODY),
        headers={"content-type": "application/json; charset=utf-8"},
    )
    assert ok.status_code == 200


async def test_chat_is_closed_in_production(
    db_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI
) -> None:
    trip_id = await create_trip(db_session)
    app.state.settings = app.state.settings.model_copy(update={"app_env": "production"})
    for path in ("/v1/chat", f"/v1/trips/{trip_id}/chat"):
        response = await db_client.post(path, json=BODY)
        assert response.status_code == 503
        assert response.headers["content-type"].startswith("application/problem+json")
        assert "retry-after" in response.headers
    # Reading a trip is not closed.
    assert (await db_client.get(f"/v1/trips/{trip_id}")).status_code == 200


async def test_second_run_while_streaming_is_409(
    db_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    trip_id = await create_trip(db_session)
    other_id = await create_trip(db_session)
    first_is_streaming = asyncio.Event()
    release = asyncio.Event()

    async def hold() -> None:
        first_is_streaming.set()
        await release.wait()

    monkeypatch.setattr(chat_routes, "between_events", hold)
    first = asyncio.create_task(db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY))
    await asyncio.wait_for(first_is_streaming.wait(), 5)
    second = await db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY)
    assert second.status_code == 409
    assert second.headers["content-type"].startswith("application/problem+json")
    # Another trip is not blocked.
    monkeypatch.setattr(chat_routes, "between_events", chat_routes.no_pause)
    assert (await db_client.post(f"/v1/trips/{other_id}/chat", json=BODY)).status_code == 200
    release.set()
    assert (await first).status_code == 200
    # The lock is let go when the run ends.
    assert (await db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY)).status_code == 200


async def test_get_trip_returns_messages_and_brief(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "Hello", [], "c-1")
    data = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert data["id"] == trip_id
    assert [m["text"] for m in data["messages"]] == ["Hello"]
    assert data["messages"][0]["role"] == "traveller"
    assert data["brief"] is None


async def test_logs_and_spans_use_the_route_template(
    settings: Settings,
    db_session: AsyncSession,
    database_url: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from asgi_lifespan import LifespanManager
    from pydantic import SecretStr
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.db import get_session

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    app = create_app(settings, telemetry={"tracer_provider": provider})

    async def session_override() -> Any:
        yield db_session

    app.dependency_overrides[get_session] = session_override
    app.state.settings = app.state.settings.model_copy(
        update={"database_url": SecretStr(database_url)}
    )
    trip_id = await create_trip(db_session)
    async with LifespanManager(app):
        app.state.sessionmaker = async_sessionmaker(
            bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post(f"/v1/trips/{trip_id}/chat", json=BODY)
            await client.get(f"/v1/trips/{trip_id}")
            await client.get(f"/v1/trips/{UNKNOWN}")
    out = re.sub(r"\x1b\[[0-9;]*m", "", capsys.readouterr().out)  # the console's colours
    assert trip_id not in out
    assert UNKNOWN not in out
    # The log line's route is the router-relative template (it has no /v1 prefix, as on every
    # route); what matters is that it is a template and never the raw path.
    assert "route=/trips/{trip_id}/chat" in out
    assert "route=/trips/{trip_id} " in out
    spans = exporter.get_finished_spans()
    for span in spans:
        shown = [span.name, *(str(v) for v in (span.attributes or {}).values())]
        assert not any(trip_id in s or UNKNOWN in s for s in shown), span.name
    names = {s.name for s in spans}
    assert {"POST /v1/trips/{trip_id}/chat", "GET /v1/trips/{trip_id}"} <= names


async def test_malformed_trip_id_is_422_problem(db_client: httpx.AsyncClient) -> None:
    """A trip ID is 22 URL-safe characters (what create_trip makes); anything else is refused
    before the database is asked."""
    for bad in ("short", "x" * 23, "has.dots.in.it.0000000"):
        for response in (
            await db_client.get(f"/v1/trips/{bad}"),
            await db_client.post(f"/v1/trips/{bad}/chat", json=BODY),
        ):
            assert response.status_code == 422, bad
            assert response.headers["content-type"].startswith("application/problem+json")


async def test_an_unexpected_error_on_a_trip_route_logs_no_trip_id(
    db_client: httpx.AsyncClient,
    app: FastAPI,
    db_session: AsyncSession,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expected failure before the fix: the unhandled_error line and the problem's `instance` held
    the raw path, so the trip's ID."""
    from app.api import trips as trips_routes

    trip_id = await create_trip(db_session)

    async def boom(*_: Any, **__: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(trips_routes, "load_trip", boom)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 500
    assert trip_id not in response.text
    out = re.sub(r"\x1b\[[0-9;]*m", "", capsys.readouterr().out)
    assert "unhandled_error" in out
    assert trip_id not in out
