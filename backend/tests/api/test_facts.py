"""`POST /v1/trips/{id}/facts` on a real database and the real route (#431). Written before the
route; before it exists every request answers 404 (or the settings have no `fact_sources`).

No outside call is made: the sources used are the offline ones or fakes, and Open-Meteo is a
stand-in that refuses unless a test gives it answers."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.api import facts as facts_route
from app.chat.runs import RunInProgress, acquire_run
from app.contract.facts import FactEvent
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.facts import FactContext, FactSource, registry, scripted
from app.main import create_app
from app.settings import Settings
from app.trips.store import (
    StoredFact,
    StoredTrip,
    create_trip,
    load_facts,
    load_trip,
    save_brief,
    set_place,
)
from tests.app_start import app_started
from tests.facts.places import LISBON, NOWHERE, TROMSO
from tests.sources.open_meteo_fake import OpenMeteo

pytestmark = pytest.mark.anyio

EVENTS: TypeAdapter[FactEvent] = TypeAdapter(FactEvent)
UNKNOWN = "A" * 22
TODAY = date(2026, 12, 22)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(facts_route, "_today", lambda: TODAY)


@pytest.fixture
async def facts_client(
    db_client: httpx.AsyncClient, app: FastAPI
) -> AsyncIterator[httpx.AsyncClient]:
    """The app with the real sources (the tests' settings would choose the scripted ones). Their
    outside calls are all refused."""
    app.state.fact_sources = registry.SOURCES
    sessionmaker = app.state.sessionmaker
    lock = asyncio.Lock()

    @asynccontextmanager
    async def one_at_a_time() -> AsyncIterator[AsyncSession]:
        """The test database is one connection, whose savepoints cannot overlap."""
        async with lock, sessionmaker() as session:
            yield session

    app.state.sessionmaker = one_at_a_time
    async with OpenMeteo(status=500).client() as outside:
        app.state.facts_client = outside
        yield db_client


async def _trip(
    session: AsyncSession, place: TripPlace | None = LISBON, when: str | None = "May 2027"
) -> str:
    trip_id = await create_trip(session)
    if place is not None:
        await set_place(session, trip_id, place)
    if when is not None:
        brief = BriefSummary(
            kind="brief_summary",
            state="filled",
            sources=[],
            brief_state="waiting",
            when=when,
        )
        await save_brief(session, trip_id, brief, None)
    await session.commit()
    return trip_id


def _events(response: httpx.Response) -> list[Any]:
    assert response.status_code == 200, response.text
    frames = [f for f in response.text.split("\n\n") if f]
    assert all(f.startswith("data: ") for f in frames)
    return [EVENTS.validate_json(f.removeprefix("data: ")) for f in frames]


async def _post(client: httpx.AsyncClient, trip_id: str, body: Any = None) -> httpx.Response:
    return await client.post(f"/v1/trips/{trip_id}/facts", json=body or {})


def _states(events: list[Any]) -> dict[str, str]:
    return {e.widget.kind: e.widget.state for e in events if e.type == "fact"}


def _held(
    source: FactSource, release: asyncio.Event, asked: asyncio.Event | None = None
) -> FactSource:
    """`source`, answering only once `release` is set; `asked` is set when it is asked."""

    async def fetch(ctx: FactContext) -> Widget | None:
        if asked is not None:
            asked.set()
        await release.wait()
        return await source.fetch(ctx)

    return FactSource(**{**source.__dict__, "fetch": fetch, "timeout_s": 30})


def _source(kind: str) -> FactSource:
    return next(s for s in registry.SOURCES if s.kind == kind)


async def test_the_stream_lists_the_cards_then_sends_them_then_ends(
    facts_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip(db_session)

    response = await _post(facts_client, trip_id)

    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-store, no-transform"
    events = _events(response)
    assert [events[0].type, events[-1].type] == ["start", "done"]
    assert {e.place_id for e in events} == {"Q597"}
    assert "sea_conditions" not in events[0].kinds
    assert len(events) == 2 + len(registry.SOURCES)
    assert _states(events)["daylight"] == "filled"
    saved = await load_facts(db_session, trip_id, "Q597")
    assert [f.kind for f in saved] == [s.kind for s in registry.SOURCES]
    trip = (await facts_client.get(f"/v1/trips/{trip_id}")).json()
    assert {w["kind"] for w in trip["facts"]} >= {"map", "daylight", "public_holidays"}


@pytest.mark.parametrize("inland", [False, True])
async def test_weather_and_sea_are_sent_and_an_inland_place_has_no_sea_card(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI, inland: bool
) -> None:
    app.state.fact_sources = (_source("climate_chart"), _source("sea_conditions"))
    provider = OpenMeteo(sea=lambda day: None if inland else 17.0)
    trip_id = await _trip(db_session)

    async with provider.client() as outside:
        app.state.facts_client = outside
        events = _events(await _post(facts_client, trip_id))

    absent = [e.kind for e in events if e.type == "absent"]
    assert absent == (["sea_conditions"] if inland else [])
    assert _states(events) == {"climate_chart": "filled"} | (
        {} if inland else {"sea_conditions": "filled"}
    )
    saved = {f.kind: f.widget for f in await load_facts(db_session, trip_id, "Q597")}
    assert (saved["sea_conditions"] is None) == inland


async def test_a_second_run_asks_only_for_what_failed_and_retry_asks_for_one(
    facts_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip(db_session)
    await _post(facts_client, trip_id)

    again = _events(await _post(facts_client, trip_id))
    one = _events(await _post(facts_client, trip_id, {"retry": "money"}))
    fresh = _events(await _post(facts_client, trip_id, {"retry": "daylight"}))

    # The sources whose call was refused are Unavailable and due again.
    refused = ["advice_card", "climate_chart", "money", "place_intro", "sea_conditions"]
    assert sorted(_states(again)) == refused
    assert again[0].kinds == ["place_intro", "climate_chart", "money", "advice_card"]
    assert [e.type for e in one] == ["start", "fact", "done"]
    assert (one[0].kinds, one[1].widget.kind) == (["money"], "money")
    assert [e.type for e in fresh] == ["start", "done"]


async def test_no_month_leaves_the_dated_cards_out(
    facts_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip(db_session, when="sometime warm")

    events = _events(await _post(facts_client, trip_id))

    assert events[0].kinds == ["map", "place_intro", "money", "advice_card"]
    assert sorted(_states(events)) == ["advice_card", "map", "money", "place_intro"]


async def test_an_unknown_trip_is_404(facts_client: httpx.AsyncClient) -> None:
    response = await _post(facts_client, UNKNOWN)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_a_trip_with_no_place_is_409(
    facts_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip(db_session, place=None)

    assert (await _post(facts_client, trip_id)).status_code == 409


async def test_a_second_run_for_the_same_trip_and_place_is_409(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI
) -> None:
    trip_id = await _trip(db_session)
    release, asked = asyncio.Event(), asyncio.Event()
    app.state.fact_sources = (_held(_source("map"), release, asked),)
    first = asyncio.create_task(_post(facts_client, trip_id))
    await asyncio.wait_for(asked.wait(), 5)

    second = await _post(facts_client, trip_id)

    assert second.status_code == 409
    release.set()
    assert (await first).status_code == 200
    assert (await _post(facts_client, trip_id)).status_code == 200  # the run has ended


async def test_another_place_can_run_at_once(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI
) -> None:
    trip_id = await _trip(db_session)
    release, asked = asyncio.Event(), asyncio.Event()
    app.state.fact_sources = (_held(_source("map"), release, asked),)
    first = asyncio.create_task(_post(facts_client, trip_id))
    await asyncio.wait_for(asked.wait(), 5)
    await set_place(db_session, trip_id, TROMSO)
    await db_session.commit()
    app.state.fact_sources = (_source("daylight"),)

    async with asyncio.timeout(10):
        second = _events(await _post(facts_client, trip_id))

    assert {e.place_id for e in second} == {TROMSO.id}
    assert not first.done()
    release.set()
    assert (await first).status_code == 200


async def test_facts_for_the_old_place_are_saved_under_the_old_place(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI
) -> None:
    trip_id = await _trip(db_session)
    release, asked = asyncio.Event(), asyncio.Event()
    app.state.fact_sources = (_held(_source("map"), release, asked),)
    running = asyncio.create_task(_post(facts_client, trip_id))
    await asyncio.wait_for(asked.wait(), 5)
    await set_place(db_session, trip_id, TROMSO)
    await db_session.commit()
    release.set()

    events = _events(await running)

    assert {e.place_id for e in events} == {"Q597"}
    assert events[1].widget.about.id == "Q597"
    assert [f.kind for f in await load_facts(db_session, trip_id, "Q597")] == ["map"]
    assert await load_facts(db_session, trip_id, TROMSO.id) == []


async def test_each_finished_fact_is_saved_when_the_client_leaves(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI
) -> None:
    """The client reads the first card and goes; the slow source is still being asked."""
    trip_id = await _trip(db_session)
    never = asyncio.Event()
    app.state.fact_sources = (_source("map"), _held(_source("daylight"), never))
    left = asyncio.Event()
    received = [{"type": "http.request", "body": b"{}", "more_body": False}]
    sent: list[bytes] = []

    async def receive() -> dict[str, Any]:
        if received:
            return received.pop()
        await left.wait()
        return {"type": "http.disconnect"}

    async def send(message: Any) -> None:
        sent.append(message.get("body", b""))
        if b'"type":"fact"' in sent[-1]:
            left.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": f"/v1/trips/{trip_id}/facts",
        "raw_path": f"/v1/trips/{trip_id}/facts".encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"test"), (b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
        "state": {},
    }

    async with asyncio.timeout(10):
        await app(scope, receive, send)

    assert [f.kind for f in await load_facts(db_session, trip_id, "Q597")] == ["map"]
    assert not any(b'"type":"done"' in body for body in sent)
    acquire_run(facts_route.run_key(trip_id, "Q597")).release()  # the run was let go


async def test_a_place_with_no_position(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI
) -> None:
    """Map, weather, sea, daylight and time are Not known and call no one. Money and the
    introduction need no position, so they are still asked; holidays fill."""
    trip_id = await _trip(db_session, place=NOWHERE)
    calls: list[httpx.Request] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(500)

    app.state.facts_client = httpx.AsyncClient(transport=httpx.MockTransport(refuse))

    states = _states(_events(await _post(facts_client, trip_id)))

    not_known = {"map", "climate_chart", "sea_conditions", "daylight", "time_difference"}
    assert {kind for kind, state in states.items() if state == "not_known"} == not_known
    assert states["public_holidays"] == "filled"
    hosts = sorted(c.url.host for c in calls)
    assert hosts == ["api.frankfurter.dev", "en.wikivoyage.org", "www.gov.uk"]


async def test_a_failing_source_leaves_the_others_and_names_no_trip_in_the_log(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI
) -> None:
    trip_id = await _trip(db_session)

    async def fail(ctx: FactContext) -> Widget | None:
        raise RuntimeError(f"words about {trip_id}")

    app.state.fact_sources = (
        FactSource(**{**_source("daylight").__dict__, "fetch": fail}),
        _source("map"),
    )

    with capture_logs() as logs:
        events = _events(await _post(facts_client, trip_id))

    assert _states(events) == {"daylight": "error", "map": "filled"}
    assert events[-1].type == "done"
    assert trip_id not in json.dumps(logs, default=str)


@pytest.mark.parametrize("retry", [None, "map"], ids=["run", "retry"])
async def test_a_failed_refresh_sends_and_keeps_the_saved_card(
    facts_client: httpx.AsyncClient,
    db_session: AsyncSession,
    app: FastAPI,
    retry: str | None,
) -> None:
    trip_id = await _trip(db_session)

    async def fail(ctx: FactContext) -> Widget | None:
        raise RuntimeError("down")

    stale = FactSource(**{**_source("map").__dict__, "max_age": timedelta()})
    app.state.fact_sources = (stale,)
    await _post(facts_client, trip_id)
    before = await load_facts(db_session, trip_id, "Q597")
    app.state.fact_sources = (FactSource(**{**stale.__dict__, "fetch": fail}),)

    events = _events(await _post(facts_client, trip_id, {"retry": retry}))

    assert events[1].widget == before[0].widget
    assert await load_facts(db_session, trip_id, "Q597") == before


async def test_saved_facts_are_read_while_the_run_is_held(
    facts_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read before the run is taken, another run could save and finish in between."""
    trip_id = await _trip(db_session)
    held: list[bool] = []

    async def spy(
        session: AsyncSession, trip: str, place: str, country: str | None
    ) -> list[StoredFact]:
        try:
            acquire_run(facts_route.run_key(trip, place)).release()
            held.append(False)
        except RunInProgress:
            held.append(True)
        return await load_facts(session, trip, place, country)

    monkeypatch.setattr(facts_route, "load_facts", spy)

    await _post(facts_client, trip_id)

    assert held == [True]


async def test_a_place_that_changes_before_the_run_is_taken_is_409(
    facts_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first read still sees Lisbon; by the time the run is held the trip is about Tromsø.

    The first read's answer is made stale here: the tests' sessions share one transaction, so a
    change saved while a request's session is open would be undone when that session closes."""
    trip_id = await _trip(db_session)
    await set_place(db_session, trip_id, TROMSO)
    await db_session.commit()
    reads: list[str] = []

    async def stale_then_real(session: AsyncSession, trip: str) -> StoredTrip | None:
        found = await load_trip(session, trip)
        reads.append(trip)
        return replace(found, place=LISBON) if found and len(reads) == 1 else found

    monkeypatch.setattr(facts_route, "load_trip", stale_then_real)

    response = await _post(facts_client, trip_id)

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert await load_facts(db_session, trip_id, "Q597") == []
    acquire_run(facts_route.run_key(trip_id, "Q597")).release()  # the run was let go


@pytest.mark.parametrize(
    ("when", "key"),
    [
        ("May 2027", "2027-05"),
        ("12 to 17 May 2027", "2027-05-12/2027-05-17"),
        ("sometime warm", None),
    ],
)
async def test_the_first_event_names_the_month_of_the_run(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, when: str, key: str | None
) -> None:
    trip_id = await _trip(db_session, when=when)

    events = _events(await _post(facts_client, trip_id))

    assert events[0].month_key == key


async def test_the_month_is_the_one_read_while_the_run_is_held(
    facts_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trip_id = await _trip(db_session, when="May 2027")
    reads: list[str] = []

    async def stale_then_real(session: AsyncSession, trip: str) -> StoredTrip | None:
        found = await load_trip(session, trip)
        reads.append(trip)
        if found is None or found.brief is None or len(reads) > 1:
            return found
        return replace(found, brief=found.brief.model_copy(update={"when": "June 2027"}))

    monkeypatch.setattr(facts_route, "load_trip", stale_then_real)

    events = _events(await _post(facts_client, trip_id))

    assert events[0].month_key == "2027-05"


def test_the_events_are_named_in_the_api_description(settings: Settings) -> None:
    """So the website's types are generated from the contract."""
    api = create_app(settings).openapi()
    path = next(p for p in api["paths"] if p.endswith("/trips/{trip_id}/facts"))

    content = api["paths"][path]["post"]["responses"]["200"]["content"]

    assert list(content) == ["text/event-stream"]
    # FastAPI also marks a non-JSON body `"type": "string"`; the events are the schema's `oneOf`.
    schema = content["text/event-stream"]["schema"]
    assert sorted(schema["discriminator"]["mapping"]) == ["absent", "done", "fact", "start"]


@pytest.mark.parametrize("retry", ["advice_card", None])
async def test_a_retry_for_a_fact_with_no_source_sends_nothing(
    facts_client: httpx.AsyncClient, db_session: AsyncSession, app: FastAPI, retry: str | None
) -> None:
    trip_id = await _trip(db_session)
    app.state.fact_sources = ()

    events = _events(await _post(facts_client, trip_id, {"retry": retry}))

    assert [e.type for e in events] == ["start", "done"]


async def test_only_a_json_body_is_accepted(
    facts_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip(db_session)
    path = f"/v1/trips/{trip_id}/facts"

    wrong = await facts_client.post(path, content="{}", headers={"content-type": "text/plain"})
    bad = await facts_client.post(path, json={"retry": "weather"})

    assert (wrong.status_code, bad.status_code) == (415, 422)


async def test_the_route_is_closed_in_production(production_values: dict[str, Any]) -> None:
    app = create_app(Settings(_env_file=None, app_env="production", **production_values))
    async with app_started(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(f"/v1/trips/{UNKNOWN}/facts", json={})

    assert response.status_code == 503
    assert response.headers["retry-after"] == "300"


@pytest.mark.parametrize(("chat_replies", "which"), [("scripted", scripted), ("agents", registry)])
async def test_the_sources_follow_the_chat_mode(
    settings: Settings, chat_replies: str, which: Any
) -> None:
    app = create_app(settings.model_copy(update={"chat_replies": chat_replies}))
    async with app_started(app):
        assert app.state.fact_sources is which.SOURCES
