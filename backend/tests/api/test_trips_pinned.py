"""`POST /v1/trips/{trip_id}/pinned`: pin a stored side answer to the working trip (batch G, 3c).
Real database, real route. A pin points at a stored widget (message position and widget index);
it never copies it."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.contract.place import TripPlace
from app.settings import DEFAULT_SAMPLES_DIR
from app.tools.place_match import about_place, places
from app.trips.store import append_message, create_trip, set_place

pytestmark = pytest.mark.anyio


def _sample(kind: str, name: str) -> dict[str, Any]:
    path: Path = DEFAULT_SAMPLES_DIR / "widgets" / kind / f"{name}.json"
    return json.loads(path.read_text())  # type: ignore[no-any-return]


DAYLIGHT = _sample("daylight", "filled")
REPLY_TEXT = "Lisbon Secretplace sunrise 06:20"
UNKNOWN_KIND: dict[str, Any] = {"kind": "a_retired_kind", "state": "filled", "sources": []}


async def _trip_with(session: AsyncSession, widgets: list[dict[str, Any]]) -> tuple[str, int]:
    """A trip with one traveller message, then a Layover reply holding `widgets`; returns the
    trip's ID and the reply's position."""
    trip_id = await create_trip(session)
    await append_message(session, trip_id, "traveller", "What about daylight?", [])
    seq = await append_message(session, trip_id, "layover", REPLY_TEXT, widgets)
    await session.flush()
    return trip_id, seq


async def test_pinning_a_fact_card_adds_it_once(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id, seq = await _trip_with(db_session, [DAYLIGHT])
    response = await db_client.post(
        f"/v1/trips/{trip_id}/pinned", json={"message_seq": seq, "widget_index": 0}
    )
    assert response.status_code == 200
    [pin] = response.json()
    assert (pin["message_seq"], pin["widget_index"], pin["kind"]) == (seq, 0, "daylight")
    assert pin["pinned_at"]
    # The trip now carries the pin, and the stored widget is untouched.
    trip = (await db_client.get(f"/v1/trips/{trip_id}")).json()
    assert trip["pinned"] == [pin]
    [label] = trip["messages"][1]["widgets"][0]["sources"]
    assert (label["status"], label["source"], label["data_date"]) == (
        "cached",
        "astral (Python library)",
        "2022-11-05",
    )


async def test_a_new_trip_has_no_pins(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id, _ = await _trip_with(db_session, [DAYLIGHT])
    assert (await db_client.get(f"/v1/trips/{trip_id}")).json()["pinned"] == []


async def test_pinning_twice_returns_the_same_list(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id, seq = await _trip_with(db_session, [DAYLIGHT, DAYLIGHT])
    body = {"message_seq": seq, "widget_index": 1}
    first = await db_client.post(f"/v1/trips/{trip_id}/pinned", json=body)
    second = await db_client.post(f"/v1/trips/{trip_id}/pinned", json=body)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert len(second.json()) == 1


@pytest.mark.parametrize(
    "widget",
    [
        _sample("web_results", "filled"),
        _sample("choices", "filled"),
        _sample("brief_summary", "filled"),
        _sample("booking_approval", "filled"),
        _sample("daylight", "error"),
        _sample("unloadable", "error"),
        UNKNOWN_KIND,
        {**_sample("passages", "empty"), "hidden": True},
        _sample("not_known", "not_known"),
    ],
    ids=[
        "web_results",
        "choices",
        "brief_summary",
        "booking_approval",
        "error_state",
        "unloadable",
        "unknown_kind_reads_as_unloadable",
        "hidden_card",
        "not_known",
    ],
)
async def test_unpinnable_kinds_answer_409(
    db_client: httpx.AsyncClient, db_session: AsyncSession, widget: dict[str, Any]
) -> None:
    trip_id, seq = await _trip_with(db_session, [widget])
    response = await db_client.post(
        f"/v1/trips/{trip_id}/pinned", json={"message_seq": seq, "widget_index": 0}
    )
    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["status"] == 409
    assert (await db_client.get(f"/v1/trips/{trip_id}")).json()["pinned"] == []


async def test_advice_about_another_country_answers_409_and_stores_nothing(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    france = {
        **_sample("advice_card", "filled"),
        "fcdo_url": "https://www.gov.uk/foreign-travel-advice/france",
        "about": {"id": "Q142", "country": "France"},
    }
    trip_id, seq = await _trip_with(db_session, [france])
    lisbon = TripPlace.model_validate(
        {
            "id": "Q597",
            "name": "Lisbon",
            "country": "Portugal",
            "country_code": "PT",
            "kind": "town",
            "position": None,
            "facts_at": None,
        }
    )
    await set_place(db_session, trip_id, lisbon)
    response = await db_client.post(
        f"/v1/trips/{trip_id}/pinned", json={"message_seq": seq, "widget_index": 0}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "This card can't be added to the trip."
    assert (await db_client.get(f"/v1/trips/{trip_id}")).json()["pinned"] == []


async def test_unknown_trip_message_or_widget_is_404(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id, seq = await _trip_with(db_session, [DAYLIGHT])
    other_trip = await create_trip(db_session)
    await db_session.flush()
    bodies = [
        (trip_id, {"message_seq": seq + 5, "widget_index": 0}),  # no such message
        (trip_id, {"message_seq": seq, "widget_index": 3}),  # no such widget
        (trip_id, {"message_seq": 1, "widget_index": 0}),  # a traveller message holds no widget
        (other_trip, {"message_seq": seq, "widget_index": 0}),  # another trip's message
        ("A" * 22, {"message_seq": seq, "widget_index": 0}),  # no such trip
    ]
    answers = []
    for path_id, body in bodies:
        response = await db_client.post(f"/v1/trips/{path_id}/pinned", json=body)
        assert response.status_code == 404
        answers.append(response.json())
    # The same answer each time: nothing says which part was missing.
    assert all(answer == answers[0] for answer in answers)


async def test_the_sample_trip_cannot_be_pinned(db_client: httpx.AsyncClient) -> None:
    response = await db_client.post(
        "/v1/trips/sample-lisbon/pinned", json={"message_seq": 1, "widget_index": 0}
    )
    assert response.status_code == 404


@pytest.mark.parametrize("trip_id", ["short", "x" * 23, "has space aaaaaaaaaaaa", "a.b" * 8])
async def test_a_malformed_id_is_rejected(db_client: httpx.AsyncClient, trip_id: str) -> None:
    response = await db_client.post(
        f"/v1/trips/{trip_id}/pinned", json={"message_seq": 1, "widget_index": 0}
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"message_seq": 0, "widget_index": 0},
        {"message_seq": 1, "widget_index": -1},
        {"message_seq": 1, "widget_index": 0, "extra": True},
        # Past the database's integer range: refused here, never a database error (a 500).
        {"message_seq": 2**31, "widget_index": 0},
        {"message_seq": 1, "widget_index": 2**31},
    ],
)
async def test_a_bad_body_is_rejected(
    db_client: httpx.AsyncClient, db_session: AsyncSession, body: dict[str, Any]
) -> None:
    trip_id, _ = await _trip_with(db_session, [DAYLIGHT])
    response = await db_client.post(f"/v1/trips/{trip_id}/pinned", json=body)
    assert response.status_code == 422


async def test_the_log_line_has_kind_only(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    trip_id, seq = await _trip_with(db_session, [DAYLIGHT])
    with capture_logs() as logs:
        response = await db_client.post(
            f"/v1/trips/{trip_id}/pinned", json={"message_seq": seq, "widget_index": 0}
        )
    assert response.status_code == 200
    [line] = [entry for entry in logs if entry["event"] == "trip_widget_pinned"]
    assert line["kind"] == "daylight"
    assert line["trip"] != trip_id
    text = json.dumps(logs)
    assert trip_id not in text
    assert "Secretplace" not in text
    assert "Lisbon" not in text


async def test_pinning_one_sum_pins_only_that_card(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    """Working: two money cards of one reply are two positions, 0 and 1; only 0 is pinned."""
    money = _sample("money", "filled")
    trip_id, seq = await _trip_with(db_session, [money, money])
    response = await db_client.post(
        f"/v1/trips/{trip_id}/pinned", json={"message_seq": seq, "widget_index": 0}
    )
    assert [pin["widget_index"] for pin in response.json()] == [0]


def _listed(name: str, country: str) -> TripPlace:
    return about_place(next(p for p in places() if p.name == name and p.country == country))


def _advice(slug: str, about: TripPlace) -> dict[str, Any]:
    return {
        **_sample("advice_card", "filled"),
        "fcdo_url": f"https://www.gov.uk/foreign-travel-advice/{slug}",
        "about": {"id": about.id, "country": about.country},
    }


def _quoted(slug: str, about: TripPlace) -> dict[str, Any]:
    sample = _sample("passages", "filled")
    url = f"https://www.gov.uk/foreign-travel-advice/{slug}/entry-requirements#visa-requirements"
    return {
        **sample,
        "passages": [{**passage, "url": url} for passage in sample["passages"]],
        "about": {"id": about.id, "country": about.country},
    }


async def _pin(
    client: httpx.AsyncClient, session: AsyncSession, card: dict[str, Any], place: TripPlace
) -> int:
    trip_id, seq = await _trip_with(session, [card])
    await set_place(session, trip_id, place)
    response = await client.post(
        f"/v1/trips/{trip_id}/pinned", json={"message_seq": seq, "widget_index": 0}
    )
    return response.status_code


@pytest.mark.parametrize("card", [_advice, _quoted], ids=["card", "passages"])
@pytest.mark.parametrize(
    ("slug", "about", "place"),
    [
        # Yalta saved before it was listed under Ukraine: today's page is Ukraine's.
        ("ukraine", ("Kyiv", "Ukraine"), ("Yalta", "Ukraine", "Russia")),
        # Hong Kong saved under China has its own page.
        ("hong-kong", ("Hong Kong", None), ("Hong Kong", None, "China")),
        # Two places the one page covers.
        ("portugal", ("Porto", "Portugal"), ("Lisbon", "Portugal", "Portugal")),
    ],
)
async def test_advice_counts_for_a_trip_by_its_gov_uk_page(
    db_client: httpx.AsyncClient,
    db_session: AsyncSession,
    card: Callable[[str, TripPlace], dict[str, Any]],
    slug: str,
    about: tuple[str, str | None],
    place: tuple[str, str | None, str],
) -> None:
    def found(name: str, country: str | None) -> TripPlace:
        return about_place(
            next(p for p in places() if p.name == name and country in (None, p.country))
        )

    trip_place = found(place[0], place[1]).model_copy(update={"country": place[2]})

    assert await _pin(db_client, db_session, card(slug, found(*about)), trip_place) == 200


async def test_advice_from_the_saved_countrys_page_is_not_about_the_place(
    db_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    yalta = _listed("Yalta", "Ukraine").model_copy(update={"country": "Russia"})
    russia = _advice("russia", yalta)

    assert await _pin(db_client, db_session, russia, yalta) == 409
