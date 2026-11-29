"""The store for working trips: messages in order, the brief, and a resent message saved once."""

from __future__ import annotations

import re

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract.intent import Departure
from app.contract.widgets.brief_summary import BriefSummary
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
    brief = BriefSummary(
        kind="brief_summary",
        state="filled",
        sources=[],
        trip_name="Lisbon in May",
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
