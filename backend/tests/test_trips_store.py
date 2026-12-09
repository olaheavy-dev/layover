"""The store for working trips: messages in order, the brief, and a resent message saved once."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import timedelta

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.contract.common import MoneyValue
from app.contract.intent import Departure
from app.contract.widgets.brief_summary import BriefSummary
from app.db import create_engine
from app.problems import install_problem_handlers
from app.settings import Settings
from app.trips.models import Trip
from app.trips.store import append_message, create_trip, load_trip, save_brief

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
    from sqlalchemy import text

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
