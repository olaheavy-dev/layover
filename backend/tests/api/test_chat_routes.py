"""The chat and trip routes streaming sample runs (CHAT_REPLIES=samples, as the website's
end-to-end tests run them). The real runs are tested in test_chat_run.py."""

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
from app.trips.store import append_message, create_trip, load_trip

pytestmark = pytest.mark.anyio

EVENTS = TypeAdapter(ChatEvent)
BODY = {"runId": "run-1", "message": {"id": "m-1", "content": "A week in Lisbon in May"}}
UNKNOWN = "A" * 22  # well formed, but no such trip


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"chat_replies": "scripted"})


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
    # The IDs are bounded like their database columns (200 characters), and a thread is a trip ID.
    long_id = {"runId": "r", "message": {"id": "m" * 201, "content": "Hi"}}
    long_run = {"runId": "r" * 201, "message": {"id": "m", "content": "Hi"}}
    bad_thread = {**BODY, "threadId": "x" * 23}
    for bad in (long_id, long_run, bad_thread):
        response = await db_client.post("/v1/chat", json=bad)
        assert response.status_code == 422
        assert response.headers["content-type"].startswith("application/problem+json")
    edge = {"runId": "r" * 200, "message": {"id": "m" * 200, "content": "Hi"}}
    assert (await db_client.post("/v1/chat", json=edge)).status_code == 200


async def test_thread_id_must_match_path(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await create_trip(db_session)
    other = await db_client.post(f"/v1/trips/{trip_id}/chat", json={**BODY, "threadId": "o" * 22})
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


async def test_an_llm_error_on_a_trip_route_logs_and_shows_no_trip_id(
    db_client: httpx.AsyncClient,
    db_session: AsyncSession,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The core llm_error handler (app/llm/core/errors.py) answers a ProviderError with the route
    template, never the raw path (a trip's ID)."""
    from app.api import trips as trips_routes
    from app.llm.core.errors import FailureKind, ProviderError

    trip_id = await create_trip(db_session)

    async def fail(*_: Any, **__: Any) -> None:
        raise ProviderError(FailureKind.RATE_LIMITED, source="RateLimitError", retry_after="7")

    monkeypatch.setattr(trips_routes, "load_trip", fail)
    response = await db_client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 503
    assert trip_id not in response.text
    assert response.json()["instance"] == "/trips/{trip_id}"
    out = re.sub(r"\x1b\[[0-9;]*m", "", capsys.readouterr().out)
    assert "llm_error" in out
    assert trip_id not in out


async def test_new_trip_chat_creates_and_saves_the_trip(db_client: httpx.AsyncClient) -> None:
    response = await db_client.post("/v1/chat", json=BODY)
    events = parse(response.text)
    trip_id = events[0].thread_id
    assert len(trip_id) == 22
    assert events[0].run_id == "run-1"  # the body's runId is echoed
    assert events[-1].type == "RUN_FINISHED"
    assert (events[-1].thread_id, events[-1].run_id) == (trip_id, "run-1")
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [(m["role"], m["seq"]) for m in trip["messages"]] == [("traveller", 1), ("layover", 2)]
    assert trip["messages"][0]["text"] == "A week in Lisbon in May"
    assert trip["messages"][1]["text"].startswith("I read that as two adults, about")
    assert [w["kind"] for w in trip["messages"][1]["widgets"]] == ["brief_summary"]


async def test_trip_chat_appends_both_messages(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "Earlier", [], "c-0")
    response = await db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY)
    events = parse(response.text)
    assert (events[0].thread_id, events[0].run_id) == (trip_id, "run-1")
    assert (events[-1].thread_id, events[-1].run_id) == (trip_id, "run-1")
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "traveller", "layover"]
    assert trip["messages"][1]["text"] == "A week in Lisbon in May"
    assert trip["messages"][2]["text"] == "Brief confirmed. Checking 3 places."
    # A resend with the same message ID saves the traveller's message and its reply once (the
    # reply is linked to the message's ID, as a real run's is).
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY)
    again = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in again["messages"]] == ["traveller", "traveller", "layover"]


async def test_a_run_error_saves_no_layover_message(
    db_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(chat_routes, "TRIP_SAMPLE", "run-error")
    trip_id = await create_trip(db_session)
    response = await db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY)
    assert parse(response.text)[-1].type == "RUN_ERROR"
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller"]


async def test_no_transaction_is_open_while_streaming(
    db_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The traveller's message is committed before the first event, and nothing is held open."""
    trip_id = await create_trip(db_session)
    seen: list[int] = []

    async def peek() -> None:
        trip = await load_trip(db_session, trip_id)
        assert trip is not None
        seen.append(len(trip.messages))

    monkeypatch.setattr(chat_routes, "between_events", peek)
    await db_client.post(f"/v1/trips/{trip_id}/chat", json=BODY)
    # The traveller's message only, until the reply is saved just before RUN_FINISHED.
    assert len(seen) > 2
    assert set(seen[:-1]) == {1}
    assert seen[-1] == 2


async def test_a_message_with_a_nul_character_is_a_422_problem(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """PostgreSQL text cannot hold NUL. Expected failure before the fix: the insert failed and the
    route answered 500."""
    trip_id = await create_trip(db_session)
    bad = {"runId": "run-1", "message": {"id": "m-1", "content": "Lisbon\x00in May"}}
    for path in ("/v1/chat", f"/v1/trips/{trip_id}/chat"):
        response = await db_client.post(path, json=bad)
        assert response.status_code == 422, path
        assert response.headers["content-type"].startswith("application/problem+json")
        assert "Lisbon" not in response.text


async def test_a_declined_sample_creates_no_trip(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Plan Task 11: the sample stub streams `declined` for the website's e2e, and keeps nothing."""
    body = {"runId": "run-1", "message": {"id": "m-1", "content": "sample: declined"}}
    events = parse((await db_client.post("/v1/chat", json=body)).text)
    assert not [e for e in events if e.type == "CUSTOM"]
    assert events[-1].type == "RUN_FINISHED"
    assert (await db_client.get(f"/v1/trips/{events[0].thread_id}")).status_code == 404


async def test_a_new_trip_sample_announces_the_real_trip(db_client: httpx.AsyncClient) -> None:
    events = parse((await db_client.post("/v1/chat", json=BODY)).text)
    [created] = [e for e in events if e.type == "CUSTOM"]
    assert created.value.trip_id == events[0].thread_id
    assert (await db_client.get(f"/v1/trips/{created.value.trip_id}")).status_code == 200


async def test_a_choices_sample_starts_its_trip_with_the_choices(
    db_client: httpx.AsyncClient,
) -> None:
    """The e2e "which one?" journey starts its trip with this first message."""
    body = {"runId": "run-1", "message": {"id": "m-1", "content": "sample: departure-choices"}}
    events = parse((await db_client.post("/v1/chat", json=body)).text)
    [created] = [e for e in events if e.type == "CUSTOM"]
    assert created.value.trip_id == events[0].thread_id
    assert [e.activity_type for e in events if e.type == "ACTIVITY_SNAPSHOT"] == ["choices"]
    trip = (await db_client.get(f"/v1/trips/{created.value.trip_id}")).json()
    assert [m["role"] for m in trip["messages"]] == ["traveller", "layover"]
    assert [w["kind"] for w in trip["messages"][1]["widgets"]] == ["choices"]
