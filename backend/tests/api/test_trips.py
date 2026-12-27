"""`GET /v1/trips/{id}` when a stored widget no longer validates (#267). Real database, real
route. A card that fails comes back as `unloadable`; the rest of the trip loads; nothing is
rewritten in the database."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.api import trips as trip_routes
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.tools.place_match import places
from app.trips.models import TripMessage
from app.trips.store import (
    append_message,
    create_trip,
    save_brief,
    save_fact,
    set_place,
)

pytestmark = pytest.mark.anyio

# A `daylight` card saved before #268: dates not set, but day 20, which the contract now refuses.
STALE_DAYLIGHT: dict[str, Any] = {
    "kind": "daylight",
    "state": "filled",
    "place": "Lisbon Secretplace",
    "day": "2027-05-20",
    "dates_set": False,
    "sources": [{"status": "live", "source": "sunrise-sunset.org"}],
}
LISBON: dict[str, Any] = {
    "id": "Q597",
    "name": "Lisbon",
    "country": "Portugal",
    "country_code": "PT",
    "kind": "town",
    "position": {"lat": 38.708, "lon": -9.139},
}
UNKNOWN_KIND: dict[str, Any] = {
    "kind": "a_retired_kind",
    "state": "filled",
    "sources": [],
}
GOOD_NOT_KNOWN: dict[str, Any] = {
    "kind": "not_known",
    "state": "not_known",
    "missing": "Local bus fares in Lisbon",
    "sources": [],
}


async def _trip_with(session: AsyncSession, widgets: list[dict[str, Any]]) -> str:
    trip_id = await create_trip(session)
    await append_message(session, trip_id, "layover", "Here you go.", widgets)
    await session.flush()
    return trip_id


async def test_a_stale_widget_becomes_unloadable_and_the_trip_loads(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip_with(db_session, [GOOD_NOT_KNOWN, STALE_DAYLIGHT])
    response = await db_client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 200
    widgets = response.json()["messages"][0]["widgets"]
    assert [w["kind"] for w in widgets] == ["not_known", "unloadable"]
    assert widgets[1] == {
        "kind": "unloadable",
        "state": "error",
        "original_kind": "daylight",
        "missing": None,
        "sources": [
            {
                "status": "unavailable",
                "source": "Layover",
                "source_url": None,
                "captured_at": None,
                "data_date": None,
                "date_kind": "released",
            }
        ],
    }


async def test_an_unknown_kind_becomes_unloadable(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip_with(db_session, [UNKNOWN_KIND])
    response = await db_client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 200
    [widget] = response.json()["messages"][0]["widgets"]
    assert widget["kind"] == "unloadable"
    assert widget["original_kind"] == "a_retired_kind"


@pytest.mark.parametrize(
    "stored",
    [
        "not a widget",
        ["a", "list"],
        {"kind": 7, "state": "filled", "sources": []},
        {"state": "filled", "sources": []},
        {"kind": "x" * 10_000, "state": "filled", "sources": []},
        {"kind": "<b>Lisbon</b>\nnext line", "state": "filled", "sources": []},
    ],
)
async def test_an_odd_stored_item_becomes_unloadable_with_kind_unknown(
    db_client: httpx.AsyncClient, db_session: AsyncSession, stored: Any
) -> None:
    """Not a dict, no kind, a kind that is not text, or not a short snake_case name: the trip
    still loads, and neither the API nor the log echoes the stored text."""
    trip_id = await _trip_with(db_session, [stored])
    with capture_logs() as logs:
        response = await db_client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 200
    [widget] = response.json()["messages"][0]["widgets"]
    assert (widget["kind"], widget["original_kind"]) == ("unloadable", "unknown")
    [entry] = [e for e in logs if e["event"] == "stored_widget_unloadable"]
    assert entry["original_kind"] == "unknown"


async def test_an_unloadable_widget_is_logged_without_trip_content(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip_with(db_session, [STALE_DAYLIGHT])
    with capture_logs() as logs:
        response = await db_client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 200
    entries = [e for e in logs if e["event"] == "stored_widget_unloadable"]
    assert len(entries) == 1
    assert entries[0]["original_kind"] == "daylight"
    assert entries[0]["error"] == "ValidationError"
    assert trip_id not in repr(logs)
    assert "Secretplace" not in repr(logs)
    assert "2027-05-20" not in repr(logs)


async def test_the_stored_widget_is_not_rewritten(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip_with(db_session, [STALE_DAYLIGHT])
    assert (await db_client.get(f"/v1/trips/{trip_id}")).status_code == 200
    db_session.expire_all()
    stored = await db_session.scalar(
        select(TripMessage.widgets).where(TripMessage.trip_id == trip_id)
    )
    assert stored == [STALE_DAYLIGHT]


async def test_a_working_trip_with_no_place_reads_as_before(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id = await _trip_with(db_session, [GOOD_NOT_KNOWN])
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert (trip["place"], trip["name"], trip["month_key"], trip["facts"]) == (None, None, None, [])
    assert [m["text"] for m in trip["messages"]] == ["Here you go."]


async def test_a_working_trip_gives_its_place_month_and_facts(
    db_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Working: today is taken as 22 Dec 2026, so the brief's "May" is May 2027: "2027-05". The
    fact saved for "2027-06" is for another month and is left out.

    Source: issue #429, `WorkingTrip`.
    """
    monkeypatch.setattr(trip_routes, "_today", lambda: date(2026, 12, 22))
    trip_id = await create_trip(db_session)
    place = TripPlace.model_validate({**LISBON, "facts_at": None})
    await set_place(db_session, trip_id, place)
    brief = BriefSummary(
        kind="brief_summary", state="filled", sources=[], brief_state="editing", when="May"
    )
    await save_brief(db_session, trip_id, brief, None)
    about = {"id": "Q597", "country": "Portugal"}
    loading = {"kind": "daylight", "state": "loading", "sources": [], "place": "Lisbon"}
    daylight: TypeAdapter[Widget] = TypeAdapter(Widget)
    widget = daylight.validate_python({**loading, "about": about, "dates_set": False})
    await save_fact(db_session, trip_id, "Q597", "daylight", "2027-06", widget)
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["place"] == {**LISBON, "facts_at": None}
    assert (trip["name"], trip["month_key"], trip["facts"]) == ("Lisbon", "2027-05", [])
    await save_fact(db_session, trip_id, "Q597", "daylight", "2027-05", widget)
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert [fact["kind"] for fact in trip["facts"]] == ["daylight"]


@pytest.mark.parametrize(
    ("when", "passed"),
    [("12 May 2026", "2026-05"), ("around Easter", None), ("May", None)],
)
async def test_a_working_trip_says_which_date_has_passed(
    db_client: httpx.AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    when: str,
    passed: str | None,
) -> None:
    """Working: today is taken as 22 Dec 2026, so May 2026 is over. It is worked out when the
    trip is read; nothing is stored."""
    monkeypatch.setattr(trip_routes, "_today", lambda: date(2026, 12, 22))
    trip_id = await create_trip(db_session)
    brief = BriefSummary(
        kind="brief_summary", state="filled", sources=[], brief_state="editing", when=when
    )
    await save_brief(db_session, trip_id, brief, None)
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["passed_key"] == passed


async def test_a_trip_saved_for_yakasse_feyasse_under_france_opens_as_saved(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """#490 (owner, 26 Dec 2026: "Move it, keep old trips"): the list now has the town under
    Ivory Coast, and a trip saved before keeps France and its code."""
    [listed] = [p for p in places() if p.id == "Q3571353"]
    assert listed.country == "Ivory Coast"
    saved = {
        "id": "Q3571353",
        "name": "Yakassé-Feyassé",
        "country": "France",
        "country_code": "FR",
        "kind": "town",
        "position": {"lat": 6.95, "lon": -3.4167},
        "facts_at": None,
    }
    trip_id = await create_trip(db_session)
    await set_place(db_session, trip_id, TripPlace.model_validate(saved))
    response = await db_client.get(f"/v1/trips/{trip_id}")
    assert response.status_code == 200
    assert response.json()["place"] == saved
