"""The store for working trips: messages in order, the brief, and a resent message saved once."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import timedelta
from typing import Any, get_args

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr, TypeAdapter
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool
from structlog.testing import capture_logs

from app.contract.common import MoneyValue
from app.contract.intent import Departure
from app.contract.place import PlaceWidget, TripPlace
from app.contract.trip import Pin
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.db import create_engine
from app.problems import install_problem_handlers
from app.settings import DEFAULT_SAMPLES_DIR, Settings
from app.trips.models import Trip, TripFact, TripPin
from app.trips.store import (
    Unpinnable,
    append_message,
    create_trip,
    decline_place,
    facts_to_show,
    load_facts,
    load_trip,
    pin_widget,
    save_brief,
    save_fact,
    set_open_question,
    set_place,
)

pytestmark = pytest.mark.anyio


async def test_messages_keep_their_order(db_session: AsyncSession) -> None:
    trip_id = await create_trip(db_session)
    seqs = [
        await append_message(db_session, trip_id, "traveller", "First", []),
        await append_message(db_session, trip_id, "layover", "Second", [{"kind": "x"}]),
        await append_message(db_session, trip_id, "traveller", "Third", []),
    ]
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert seqs == [1, 2, 3]
    assert [m.text for m in trip.messages] == ["First", "Second", "Third"]
    assert [m.role for m in trip.messages] == ["traveller", "layover", "traveller"]
    assert trip.messages[1].widgets == [{"kind": "x"}]
    assert trip.brief is None


async def test_unknown_trip_is_none(db_session: AsyncSession) -> None:
    assert await load_trip(db_session, "no-such-trip") is None


async def test_brief_round_trips(db_session: AsyncSession) -> None:
    trip_id = await create_trip(db_session)
    # Working: £800 is 800 x 100 pence = 80000 minor units.
    # Source: the pence-per-pound rule in the contract's MoneyValue (integer minor units).
    brief = BriefSummary(
        kind="brief_summary",
        state="filled",
        sources=[],
        trip_name="Lisbon in May",
        budget=MoneyValue(amount_minor=80000, currency="GBP"),
        nights=4,
        adults=2,
        children=1,
        brief_state="editing",
    )
    departure = Departure(kind="city_group", codes=["LGW", "LHR"], label="London")
    await save_brief(db_session, trip_id, brief, departure)
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert trip.brief == brief
    assert trip.departure == departure
    # Saving again replaces the brief, and a missing departure stays None.
    await save_brief(db_session, trip_id, brief, None)
    again = await load_trip(db_session, trip_id)
    assert again is not None
    assert again.departure is None


async def test_trip_ids_are_unguessable(db_session: AsyncSession) -> None:
    # token_urlsafe(16) is 16 random bytes in base64url without padding: 22 characters.
    ids = {await create_trip(db_session) for _ in range(5)}
    assert len(ids) == 5
    for trip_id in ids:
        assert len(trip_id) == 22
        assert re.fullmatch(r"[A-Za-z0-9_-]+", trip_id)


async def test_resent_message_is_saved_once(db_session: AsyncSession) -> None:
    trip_id = await create_trip(db_session)
    first = await append_message(db_session, trip_id, "traveller", "Hi", [], "msg-1")
    other = await append_message(db_session, trip_id, "traveller", "Next", [], "msg-2")
    again = await append_message(db_session, trip_id, "traveller", "Hi", [], "msg-1")
    assert (first, other, again) == (1, 2, 1)
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert [m.text for m in trip.messages] == ["Hi", "Next"]


async def test_unknown_trip_cannot_take_a_message_or_a_brief(db_session: AsyncSession) -> None:
    brief = BriefSummary(kind="brief_summary", state="filled", sources=[], brief_state="waiting")
    with pytest.raises(LookupError):
        await append_message(db_session, "no-such-trip", "traveller", "Hi", [])
    with pytest.raises(LookupError):
        await save_brief(db_session, "no-such-trip", brief, None)


async def test_writing_bumps_the_trips_updated_at(db_session: AsyncSession) -> None:
    trip_id = await create_trip(db_session)
    brief = BriefSummary(kind="brief_summary", state="filled", sources=[], brief_state="waiting")

    async def updated_at() -> object:
        row = await db_session.get(Trip, trip_id)
        assert row is not None
        await db_session.refresh(row)
        return row.updated_at

    first = await updated_at()
    await append_message(db_session, trip_id, "traveller", "Hi", [])
    second = await updated_at()
    await save_brief(db_session, trip_id, brief, None)
    third = await updated_at()
    assert first < second < third  # type: ignore[operator]


async def test_two_sessions_adding_to_one_trip_get_distinct_positions(database_url: str) -> None:
    # Two real connections, committed work: the trip's row lock makes the second writer wait for
    # the first to commit, so each takes its own seq. Cleaned up by hand: no rollback here.
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with AsyncSession(engine, expire_on_commit=False) as setup:
        trip_id = await create_trip(setup)
        await setup.commit()
    try:

        async def add(name: str) -> int:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                seq = await append_message(session, trip_id, "traveller", name, [])
                await session.commit()
                return seq

        seqs = await asyncio.gather(*(add(f"m{i}") for i in range(6)))
        assert sorted(seqs) == [1, 2, 3, 4, 5, 6]
    finally:
        async with AsyncSession(engine) as cleanup:
            await cleanup.execute(delete(Trip).where(Trip.id == trip_id))
            await cleanup.commit()
        await engine.dispose()


async def test_concurrent_resend_with_the_same_message_id_saves_one_message(
    database_url: str,
) -> None:
    # Two real connections send the same client message ID. A barrier forces the overlap: session A
    # takes the trip's row lock and saves the message but does not commit; session B starts, and
    # we wait until Postgres shows B's own backend (by PID) waiting on a lock; only then does A
    # commit. B then finds A's message and returns the same seq. Cleaned up by hand: no rollback.
    from app.trips.models import TripMessage

    engine = create_async_engine(database_url, poolclass=NullPool)
    async with AsyncSession(engine, expire_on_commit=False) as setup:
        trip_id = await create_trip(setup)
        await setup.commit()
    message_id = str(uuid.uuid4())
    try:
        async with AsyncSession(engine, expire_on_commit=False) as first:
            seq_a = await append_message(
                first, trip_id, "traveller", "hello", [], client_message_id=message_id
            )

            second_pid: asyncio.Future[int] = asyncio.get_running_loop().create_future()

            async def resend() -> int:
                async with AsyncSession(engine, expire_on_commit=False) as second:
                    # The second session's own backend PID, so the barrier watches only its wait.
                    second_pid.set_result(await second.scalar(text("select pg_backend_pid()")))
                    seq = await append_message(
                        second, trip_id, "traveller", "hello", [], client_message_id=message_id
                    )
                    await second.commit()
                    return seq

            second_call = asyncio.create_task(resend())
            pid = await asyncio.wait_for(second_pid, timeout=10)
            async with AsyncSession(engine) as watcher:
                for _ in range(200):  # up to 10 seconds
                    waiting = await watcher.scalar(
                        text("select count(*) from pg_locks where pid = :pid and not granted"),
                        {"pid": pid},
                    )
                    if waiting:
                        break
                    await asyncio.sleep(0.05)
                else:
                    pytest.fail("the second call never waited on the trip's lock")
            assert not second_call.done()
            await first.commit()
        seq_b = await asyncio.wait_for(second_call, timeout=10)

        assert seq_a == seq_b == 1
        async with AsyncSession(engine) as check:
            saved = await check.scalar(
                select(func.count()).select_from(TripMessage).where(TripMessage.trip_id == trip_id)
            )
        assert saved == 1
    finally:
        async with AsyncSession(engine) as cleanup:
            await cleanup.execute(delete(Trip).where(Trip.id == trip_id))
            await cleanup.commit()
        await engine.dispose()


async def test_a_rejected_insert_hides_its_text_and_trip_id_from_the_error_and_the_log(
    database_url: str, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """A real insert that PostgreSQL rejects (NUL in a text column, which the contract normally
    stops first). Expected failure before the fix: the engine showed the bound parameters (the
    traveller's text and the trip's ID), and the 500 handler logged them with the traceback."""
    plans = "Lisbon\x00private plans"
    engine = create_engine(
        settings.model_copy(update={"database_url": SecretStr(database_url)}), pool_size=2
    )
    async with AsyncSession(engine, expire_on_commit=False) as setup:
        trip_id = await create_trip(setup)
        await setup.commit()
    try:
        app = FastAPI()
        install_problem_handlers(app)

        @app.post("/trips/{trip_id}/raw")
        async def raw(trip_id: str) -> None:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                await append_message(session, trip_id, "traveller", plans, [])
                await session.commit()

        # The engine alone: the error has no bound values in it.
        async with AsyncSession(engine) as session:
            with pytest.raises(DBAPIError) as caught:
                await append_message(session, trip_id, "traveller", plans, [])
        assert "[SQL parameters hidden" in str(caught.value)
        assert trip_id not in str(caught.value)
        assert "private plans" not in str(caught.value)

        # Through the 500 handler: neither the answer nor the log holds them.
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(f"/trips/{trip_id}/raw")
        assert response.status_code == 500
        out = re.sub(r"\x1b\[[0-9;]*m", "", capsys.readouterr().out)
        assert "unhandled_error" in out
        for hidden in (trip_id, "private plans", "Lisbon"):
            assert hidden not in out
            assert hidden not in response.text
    finally:
        async with AsyncSession(engine) as cleanup:
            await cleanup.execute(delete(Trip).where(Trip.id == trip_id))
            await cleanup.commit()
        await engine.dispose()


async def test_a_reply_is_found_by_its_message_id_not_its_position(
    db_session: AsyncSession,
) -> None:
    """Codex round 1 (comment 4754754073): message A failed, B was answered, then A is retried.
    A's reply lands after B's, and must still be found as A's reply, and saved only once."""
    from app.trips.store import append_reply, reply_to

    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "July", [], "a")
    await append_message(db_session, trip_id, "traveller", "June", [], "b")
    assert await append_reply(db_session, trip_id, "b", "Reply to B", [])
    assert await append_reply(db_session, trip_id, "a", "Reply to A", [])
    reply = await reply_to(db_session, trip_id, "a")
    assert reply is not None
    assert reply.text == "Reply to A"
    assert not await append_reply(db_session, trip_id, "a", "Reply to A again", [])
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert [m.text for m in trip.messages].count("Reply to A") == 1
    assert "Reply to A again" not in [m.text for m in trip.messages]


async def test_find_retried_trip_matches_id_text_first_message_and_window(
    db_session: AsyncSession,
) -> None:
    from datetime import UTC, datetime, timedelta

    from app.trips.store import find_retried_trip

    first_id, second_id = str(uuid.uuid4()), str(uuid.uuid4())
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "June please", [], first_id)
    await append_message(db_session, trip_id, "traveller", "second", [], second_id)
    await db_session.commit()
    now = datetime.now(UTC)
    assert await find_retried_trip(db_session, first_id, "June please", now) == trip_id
    assert await find_retried_trip(db_session, first_id, "July please", now) is None
    assert await find_retried_trip(db_session, second_id, "second", now) is None  # seq 2
    later = now + timedelta(minutes=15, seconds=1)
    # Working: 15 min + 1 s is 1 s past the 15-minute window, so there is no match.
    # Source: RETRY_WINDOW (15 minutes), the agent's call of 7 Dec 2026 in docs/decisions/README.md
    # and "Why both the text and the time window" in the E1 design.
    assert await find_retried_trip(db_session, first_id, "June please", later) is None


async def test_find_retried_trip_uses_the_database_clock_when_no_time_is_given(
    db_session: AsyncSession,
) -> None:
    """The window compares `created_at` (the database's clock) with the database's own `now()`,
    never the app's clock (two hosts can disagree). Expected failure before the fix: `now` was
    required, so a call without it raised TypeError."""
    from sqlalchemy import update

    from app.trips.models import TripMessage
    from app.trips.store import find_retried_trip

    message_id = str(uuid.uuid4())
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "June please", [], message_id)
    await db_session.commit()
    assert await find_retried_trip(db_session, message_id, "June please") == trip_id
    # Working: a message saved 16 minutes ago is 1 minute past the 15-minute window.
    # Source: RETRY_WINDOW and the register line of 7 Dec 2026 (docs/decisions/README.md).
    await db_session.execute(
        update(TripMessage)
        .where(TripMessage.client_message_id == message_id)
        .values(created_at=func.now() - timedelta(minutes=16))
    )
    await db_session.commit()
    assert await find_retried_trip(db_session, message_id, "June please") is None


async def test_find_retried_trip_ignores_an_id_that_is_not_a_uuid(
    db_session: AsyncSession,
) -> None:
    from app.trips.store import find_retried_trip

    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "June please", [], "m-1")
    await db_session.commit()
    assert await find_retried_trip(db_session, "m-1", "June please") is None


def _place(place_id: str, name: str, kind: str = "town") -> TripPlace:
    return TripPlace.model_validate(
        {
            "id": place_id,
            "name": name,
            "country": "Portugal",
            "country_code": "PT",
            "kind": kind,
            "position": None,
            "facts_at": None,
        }
    )


# IDs from backend/src/app/data/places.json.
LISBON = _place("Q597", "Lisbon")
PORTO = _place("Q36433", "Porto")

_WIDGET: TypeAdapter[Widget] = TypeAdapter(Widget)
# Q45 is Portugal's Wikidata ID.
ABOUT_LISBON = {"id": "Q597", "country": "Portugal"}
ABOUT_PORTUGAL = {"id": "Q45", "country": "Portugal"}
LOADING = {"state": "loading", "sources": [], "place": "Lisbon", "about": ABOUT_LISBON}
CLIMATE = _WIDGET.validate_python({"kind": "climate_chart", **LOADING})
INTRO = _WIDGET.validate_python({"kind": "place_intro", **LOADING})
ADVICE = {
    "kind": "advice_card",
    **LOADING,
    "place": "Portugal",
    "about": ABOUT_PORTUGAL,
    "fcdo_url": "https://www.gov.uk/foreign-travel-advice/portugal",
}
OFFER = {"kind": "place_offer", "state": "loading", "sources": []}
PASSAGES = {"kind": "passages", **LOADING}


async def _trip_with(session: AsyncSession, *widgets: dict[str, Any]) -> tuple[str, int]:
    trip_id = await create_trip(session)
    seq = await append_message(session, trip_id, "layover", "Here.", list(widgets))
    return trip_id, seq


async def test_pins_and_facts_come_back_with_their_place(db_session: AsyncSession) -> None:
    trip_id, seq = await _trip_with(db_session, ADVICE)
    await set_place(db_session, trip_id, LISBON)
    [pin] = await pin_widget(db_session, trip_id, seq, 0)
    assert (pin.place_id, pin.place_name) == ("Q597", "Lisbon")
    await save_fact(db_session, trip_id, "Q597", "place_intro", "", INTRO)

    await set_place(db_session, trip_id, PORTO)
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert trip.place == PORTO
    assert await load_facts(db_session, trip_id, "Q36433") == []
    [pin] = trip.pinned
    assert (pin.place_id, pin.place_name) == ("Q597", "Lisbon")

    await set_place(db_session, trip_id, LISBON)
    [fact] = await load_facts(db_session, trip_id, "Q597")
    assert (fact.kind, fact.params, fact.widget) == ("place_intro", "", INTRO)


def _places(pins: list[Pin]) -> list[str | None]:
    return [pin.place_id for pin in pins]


async def test_a_pin_never_moves_and_each_place_has_its_own(db_session: AsyncSession) -> None:
    """Advice for a country pinned under Lisbon, then Porto, then Lisbon again: each place keeps
    its pin, so it shows each time."""
    trip_id, seq = await _trip_with(db_session, ADVICE)
    await set_place(db_session, trip_id, LISBON)
    [first] = await pin_widget(db_session, trip_id, seq, 0)
    await set_place(db_session, trip_id, PORTO)
    pins = await pin_widget(db_session, trip_id, seq, 0)
    assert _places(pins) == ["Q597", "Q36433"]
    assert pins[0] == first
    await set_place(db_session, trip_id, LISBON)
    assert await pin_widget(db_session, trip_id, seq, 0) == pins


async def test_a_pin_made_before_any_place_keeps_no_place(db_session: AsyncSession) -> None:
    trip_id, seq = await _trip_with(db_session, ADVICE)
    [pin] = await pin_widget(db_session, trip_id, seq, 0)
    assert (pin.place_id, pin.place_name) == (None, None)
    assert await pin_widget(db_session, trip_id, seq, 0) == [pin]
    await set_place(db_session, trip_id, LISBON)
    pins = await pin_widget(db_session, trip_id, seq, 0)
    assert _places(pins) == [None, "Q597"]
    assert pins[0] == pin


async def test_a_late_card_about_another_place_is_not_pinned(db_session: AsyncSession) -> None:
    weather = {"kind": "climate_chart", **LOADING}
    trip_id, seq = await _trip_with(db_session, weather)
    await set_place(db_session, trip_id, LISBON)
    await set_place(db_session, trip_id, PORTO)
    with pytest.raises(Unpinnable):
        await pin_widget(db_session, trip_id, seq, 0)
    await set_place(db_session, trip_id, LISBON)
    assert _places(await pin_widget(db_session, trip_id, seq, 0)) == ["Q597"]


async def test_advice_about_another_town_of_the_country_can_be_pinned(
    db_session: AsyncSession,
) -> None:
    advice = {**ADVICE, "about": {"id": "Q597", "country": "Portugal"}}
    trip_id, seq = await _trip_with(db_session, advice)
    await set_place(db_session, trip_id, PORTO)
    assert _places(await pin_widget(db_session, trip_id, seq, 0)) == ["Q36433"]


async def test_a_place_listed_in_two_countries_keeps_each_listing_s_cards_apart(
    db_session: AsyncSession,
) -> None:
    """Jerusalem is one ID under Israel and Palestine (owner, 24 Dec 2026): a card about one
    listing is neither a saved fact nor a pin for the other."""
    about = {"id": "Q1218", "country": "Israel"}
    card = {"kind": "climate_chart", **LOADING, "place": "Jerusalem", "about": about}
    trip_id, seq = await _trip_with(db_session, card)
    jerusalem = _place("Q1218", "Jerusalem")
    israel = jerusalem.model_copy(update={"country": "Israel", "country_code": "IL"})
    palestine = jerusalem.model_copy(update={"country": "Palestine", "country_code": "PS"})
    await set_place(db_session, trip_id, israel)
    widget = _WIDGET.validate_python(card)
    await save_fact(db_session, trip_id, "Q1218", "climate_chart", "", widget)
    assert len(await load_facts(db_session, trip_id, "Q1218", "Israel")) == 1
    assert await load_facts(db_session, trip_id, "Q1218", "Palestine") == []

    await set_place(db_session, trip_id, palestine)
    with pytest.raises(Unpinnable):
        await pin_widget(db_session, trip_id, seq, 0)


async def _pin_count(session: AsyncSession, trip_id: str) -> int:
    count = await session.scalar(select(func.count()).where(TripPin.trip_id == trip_id))
    return count or 0


@pytest.mark.parametrize(
    "about",
    [{"id": "Q142", "country": "France"}, {"id": "Q597", "country": "France"}],
    ids=["another_country", "the_places_id_but_another_country"],
)
async def test_advice_about_another_country_is_not_pinned(
    db_session: AsyncSession, about: dict[str, str]
) -> None:
    france = {
        **ADVICE,
        "place": "France",
        "about": about,
        "fcdo_url": "https://www.gov.uk/foreign-travel-advice/france",
    }
    trip_id, seq = await _trip_with(db_session, france)
    await set_place(db_session, trip_id, LISBON)
    with pytest.raises(Unpinnable):
        await pin_widget(db_session, trip_id, seq, 0)
    assert await _pin_count(db_session, trip_id) == 0


# Every kind whose contract has `about`. Each states facts about one place.
PLACE_KINDS = sorted(
    get_args(kind.model_fields["kind"].annotation)[0] for kind in PlaceWidget.__subclasses__()
)


@pytest.mark.parametrize("missing", ["left_out", "null"])
@pytest.mark.parametrize("kind", PLACE_KINDS)
async def test_a_card_that_does_not_say_its_place_is_pinned_only_before_the_trip_has_one(
    db_session: AsyncSession, kind: str, missing: str
) -> None:
    path = DEFAULT_SAMPLES_DIR / "widgets" / kind / "filled.json"
    card = json.loads(path.read_text())
    card.pop("about", None)
    if missing == "null":
        card["about"] = None
    trip_id, seq = await _trip_with(db_session, card)
    await set_place(db_session, trip_id, LISBON)
    with pytest.raises(Unpinnable):
        await pin_widget(db_session, trip_id, seq, 0)
    assert await _pin_count(db_session, trip_id) == 0

    other, other_seq = await _trip_with(db_session, card)
    assert _places(await pin_widget(db_session, other, other_seq, 0)) == [None]


async def test_a_repeated_pin_is_checked_against_the_place_the_trip_has_now(
    db_session: AsyncSession,
) -> None:
    trip_id, seq = await _trip_with(db_session, {"kind": "climate_chart", **LOADING})
    await set_place(db_session, trip_id, LISBON)
    pins = await pin_widget(db_session, trip_id, seq, 0)
    assert await pin_widget(db_session, trip_id, seq, 0) == pins
    await set_place(db_session, trip_id, PORTO)
    with pytest.raises(Unpinnable):
        await pin_widget(db_session, trip_id, seq, 0)
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert trip.pinned == pins


async def test_a_pin_waits_for_a_change_of_place_and_is_checked_against_the_new_one(
    database_url: str,
) -> None:
    # Two real connections. A changes the place and does not commit; B pins a card about the old
    # place and must wait on the trip's row, then see the new place. Cleaned up by hand.
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with AsyncSession(engine, expire_on_commit=False) as setup:
        trip_id, seq = await _trip_with(setup, {"kind": "climate_chart", **LOADING})
        await set_place(setup, trip_id, LISBON)
        await setup.commit()
    try:
        async with AsyncSession(engine, expire_on_commit=False) as first:
            await set_place(first, trip_id, PORTO)
            second_pid: asyncio.Future[int] = asyncio.get_running_loop().create_future()

            async def pin() -> None:
                async with AsyncSession(engine, expire_on_commit=False) as second:
                    second_pid.set_result(await second.scalar(text("select pg_backend_pid()")))
                    await pin_widget(second, trip_id, seq, 0)
                    await second.commit()

            pinning = asyncio.create_task(pin())
            pid = await second_pid
            waiting = text(
                "select count(*) from pg_stat_activity "
                "where pid = :pid and wait_event_type = 'Lock'"
            )
            async with AsyncSession(engine) as watcher:
                for _ in range(200):
                    if await watcher.scalar(waiting, {"pid": pid}):
                        break
                    await watcher.rollback()
                    await asyncio.sleep(0.02)
                else:
                    pytest.fail("the pin did not wait for the place change")
            await first.commit()
            with pytest.raises(Unpinnable):
                await pinning
        async with AsyncSession(engine) as check:
            assert await _pin_count(check, trip_id) == 0
    finally:
        async with AsyncSession(engine) as cleanup:
            await cleanup.execute(delete(Trip).where(Trip.id == trip_id))
            await cleanup.commit()
        await engine.dispose()


async def test_an_unreadable_stored_place_reads_as_no_place(db_session: AsyncSession) -> None:
    trip_id, seq = await _trip_with(db_session, ADVICE)
    await db_session.execute(
        update(Trip).where(Trip.id == trip_id).values(place={"id": "Q597", "name": "Secretville"})
    )
    with capture_logs() as logs:
        trip = await load_trip(db_session, trip_id)
        [pin] = await pin_widget(db_session, trip_id, seq, 0)
    assert trip is not None
    assert trip.place is None
    assert pin.place_id is None
    assert {"event": "stored_place_unreadable", "error": "ValidationError"}.items() <= logs[
        0
    ].items()
    assert "Secretville" not in str(logs)


async def test_a_fact_is_saved_only_under_its_own_kind(db_session: AsyncSession) -> None:
    trip_id = await create_trip(db_session)
    with pytest.raises(ValueError, match="kind"):
        await save_fact(db_session, trip_id, "Q597", "daylight", "2027-05", CLIMATE)
    assert await load_facts(db_session, trip_id, "Q597") == []


@pytest.mark.parametrize(
    "about",
    [None, {"id": "Q36433", "country": "Portugal"}],
    ids=["no_place_said", "about_another_place"],
)
async def test_a_fact_is_saved_only_under_the_place_its_card_is_about(
    db_session: AsyncSession, about: dict[str, str] | None
) -> None:
    trip_id = await create_trip(db_session)
    card = _WIDGET.validate_python({"kind": "place_intro", **LOADING, "about": about})
    with pytest.raises(ValueError, match="about"):
        await save_fact(db_session, trip_id, "Q597", "place_intro", "", card)
    assert await load_facts(db_session, trip_id, "Q597") == []


async def test_facts_for_an_old_month_are_left_out(db_session: AsyncSession) -> None:
    """Working: a trip in May 2027 has the month key "2027-05". A climate fact saved for
    "2027-06" is for another month and is left out; the introduction needs no month.

    Source: issue #429, `WorkingTrip.facts`.
    """
    trip_id = await create_trip(db_session)
    await save_fact(db_session, trip_id, "Q597", "climate_chart", "2027-06", CLIMATE)
    await save_fact(db_session, trip_id, "Q597", "place_intro", "", INTRO)
    facts = await load_facts(db_session, trip_id, "Q597")
    assert facts_to_show(facts, "2027-05") == [INTRO]
    assert facts_to_show(facts, None) == [INTRO]
    assert facts_to_show(facts, "2027-06") == [INTRO, CLIMATE]


async def test_a_fact_saved_with_its_releases_still_shows_for_its_month(
    db_session: AsyncSession,
) -> None:
    """Working: the params of a clock fact are the month, a space, then the releases (#444).

    Source: issue #444.
    """
    trip_id = await create_trip(db_session)
    params = "2027-06 tzdata=2026.6 map=4.2026.6"
    await save_fact(db_session, trip_id, "Q597", "climate_chart", params, CLIMATE)
    facts = await load_facts(db_session, trip_id, "Q597")
    assert facts_to_show(facts, "2027-06") == [CLIMATE]
    assert facts_to_show(facts, "2027-05") == []
    assert facts_to_show(facts, None) == []


async def test_saving_a_fact_again_replaces_it_and_none_means_it_does_not_apply(
    db_session: AsyncSession,
) -> None:
    trip_id = await create_trip(db_session)
    await save_fact(db_session, trip_id, "Q597", "climate_chart", "2027-05", CLIMATE)
    await save_fact(db_session, trip_id, "Q597", "climate_chart", "2027-06", None)
    [fact] = await load_facts(db_session, trip_id, "Q597")
    assert (fact.params, fact.widget) == ("2027-06", None)
    assert facts_to_show([fact], "2027-06") == []
    # "Does not apply" is SQL NULL, never the JSON value null.
    assert await db_session.scalar(select(func.count()).where(TripFact.widget.is_(None))) == 1


async def test_a_saved_fact_that_no_longer_reads_is_fetched_again(
    db_session: AsyncSession,
) -> None:
    trip_id = await create_trip(db_session)
    db_session.add(
        TripFact(
            trip_id=trip_id,
            place_id="Q597",
            kind="daylight",
            params="2027-05",
            widget={"kind": "daylight", "credit_url": "https://sunrise-sunset.org/"},
        )
    )
    await db_session.flush()
    assert await load_facts(db_session, trip_id, "Q597") == []


async def test_an_offer_cannot_be_pinned(db_session: AsyncSession) -> None:
    trip_id, seq = await _trip_with(db_session, OFFER, PASSAGES)
    with pytest.raises(Unpinnable):
        await pin_widget(db_session, trip_id, seq, 0)
    [pin] = await pin_widget(db_session, trip_id, seq, 1)
    assert pin.kind == "passages"


async def test_declined_places_and_the_open_question_are_kept(db_session: AsyncSession) -> None:
    trip_id = await create_trip(db_session)
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert (trip.place, trip.declined_places, trip.open_question) == (None, (), None)
    for place_id in ("Q597", "Q36433", "Q597"):
        await decline_place(db_session, trip_id, place_id)
    await set_open_question(db_session, trip_id, "place")
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert trip.declined_places == ("Q597", "Q36433")
    assert trip.open_question == "place"
    await set_open_question(db_session, trip_id, None)
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert trip.open_question is None


@pytest.mark.parametrize("kind", ["country", "region"])
async def test_only_a_town_or_island_becomes_the_trips_place(
    db_session: AsyncSession, kind: str
) -> None:
    trip_id = await create_trip(db_session)
    with pytest.raises(ValueError, match="town or an island"):
        await set_place(db_session, trip_id, _place("Q45", "Portugal", kind))


async def test_the_new_writes_need_a_trip(db_session: AsyncSession) -> None:
    with pytest.raises(LookupError):
        await set_place(db_session, "no-such-trip", LISBON)
    with pytest.raises(LookupError):
        await decline_place(db_session, "no-such-trip", "Q597")
    with pytest.raises(LookupError):
        await set_open_question(db_session, "no-such-trip", None)
    with pytest.raises(LookupError):
        await save_fact(db_session, "no-such-trip", "Q597", "money", "", None)


@pytest.mark.parametrize(
    ("place_id", "name", "country", "code"),
    [("Q128499", "Yalta", "Russia", "RU"), ("Q842810", "Smara", "Morocco", "MA")],
)
async def test_a_trip_saved_before_a_disputed_place_moved_still_loads(
    db_session: AsyncSession, place_id: str, name: str, country: str, code: str
) -> None:
    """#287 moved these places to another country. The trip keeps the place as it was saved."""
    saved = TripPlace.model_validate(
        {
            "id": place_id,
            "name": name,
            "country": country,
            "country_code": code,
            "kind": "town",
            "position": None,
            "facts_at": None,
        }
    )
    trip_id = await create_trip(db_session)
    await set_place(db_session, trip_id, saved)
    trip = await load_trip(db_session, trip_id)
    assert trip is not None
    assert trip.place == saved
