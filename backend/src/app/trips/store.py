"""Working trips in PostgreSQL: the trip, its messages in order and the brief.

The store never commits: the caller commits once its turn is done. It has no FastAPI in it.
A traveller message sent again with the same `client_message_id` (the "Try again" button) is
saved once: the second call returns the first one's `seq`.

Widgets are read back in today's shape (`_widgets`): web results saved before decision 0017 are
read with the Web search label, so a trip saved then still loads. The rows are not rewritten.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract.intent import Departure
from app.contract.trip import Pin
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.web_results import upgrade_stored_widget
from app.trips.models import Trip, TripBrief, TripMessage, TripPin
from app.trips.stored_widgets import read_stored_widget

Role = Literal["traveller", "layover"]


@dataclass(frozen=True)
class StoredMessage:
    seq: int
    role: Role
    text: str
    widgets: list[dict[str, Any]]
    client_message_id: str | None
    created_at: datetime


@dataclass(frozen=True)
class StoredTrip:
    id: str
    messages: list[StoredMessage]
    brief: BriefSummary | None
    departure: Departure | None
    pinned: list[Pin] = field(default_factory=list)


class Unpinnable(Exception):
    """The widget exists but is not a side answer that can be pinned. Carries its kind only."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


# Kinds that never go to the trip's place: web results stay in the chat (decision 0011, 0017), a
# card that failed to load has nothing to show, and the rest are the chat's own questions and the
# trip's own sections rather than facts about the place.
UNPINNABLE_KINDS = frozenset(
    {"web_results", "unloadable", "choices", "brief_summary", "booking_approval"}
)


def new_trip_id() -> str:
    """An unguessable trip ID: 16 random bytes, 22 URL-safe characters."""
    return secrets.token_urlsafe(16)


async def create_trip(session: AsyncSession, trip_id: str | None = None) -> str:
    """Make a trip with an unguessable ID (`new_trip_id`), or with one made earlier by
    `new_trip_id` (the chat names the trip in `RUN_STARTED` before it knows whether to keep it)."""
    trip_id = trip_id or new_trip_id()
    session.add(Trip(id=trip_id))
    await session.flush()
    return trip_id


RETRY_WINDOW = timedelta(minutes=15)


def _is_canonical_uuid(value: str) -> bool:
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


async def find_retried_trip(
    session: AsyncSession, client_message_id: str, text: str, now: datetime | None = None
) -> str | None:
    """The trip whose first traveller message (`seq == 1`) has this `client_message_id` and exactly
    this text, saved within the last 15 minutes (#178: "Try again" on a first message).

    The trip ID is the only key to a trip, so the lookup needs the random message ID, the exact
    words and a recent first message: a guess can't reach someone else's trip. The server can't
    make the client's IDs random, so only a canonical UUID (lower case, with hyphens: what the
    website's `crypto.randomUUID()` makes) can rejoin; any other ID returns None, and the chat
    makes a new trip, as it did before #178.

    The window is measured in the database, with its own `now()`, because `created_at` is the
    database's clock too. Tests may pass `now` instead."""
    if not _is_canonical_uuid(client_message_id):
        return None
    cutoff = (now - RETRY_WINDOW) if now is not None else (func.now() - RETRY_WINDOW)
    return await session.scalar(
        select(TripMessage.trip_id).where(
            TripMessage.client_message_id == client_message_id,
            TripMessage.seq == 1,
            TripMessage.role == "traveller",
            TripMessage.text == text,
            TripMessage.created_at >= cutoff,
        )
    )


async def append_message(
    session: AsyncSession,
    trip_id: str,
    role: Role,
    text: str,
    widgets: list[dict[str, Any]],
    client_message_id: str | None = None,
    reply_to_client_message_id: str | None = None,
) -> int:
    """Save a message at the next position and return its `seq` (starting at 1). A Layover reply
    names the traveller message it answers in `reply_to_client_message_id` (see `append_reply`).

    Raises LookupError for an unknown trip. The trip's row is locked until the caller commits, so
    two writers to one trip take their positions one after the other: never hold the transaction
    across a model call (.claude/rules/fastapi.md); commit first.
    """
    await _lock_trip(session, trip_id)
    if client_message_id is not None:
        existing = await session.scalar(
            select(TripMessage.seq).where(
                TripMessage.trip_id == trip_id,
                TripMessage.client_message_id == client_message_id,
            )
        )
        if existing is not None:
            return existing
    last = await session.scalar(
        select(TripMessage.seq)
        .where(TripMessage.trip_id == trip_id)
        .order_by(TripMessage.seq.desc())
        .limit(1)
    )
    seq = (last or 0) + 1
    await session.execute(
        insert(TripMessage).values(
            trip_id=trip_id,
            seq=seq,
            role=role,
            client_message_id=client_message_id,
            reply_to_client_message_id=reply_to_client_message_id,
            text=text,
            widgets=widgets,
        )
    )
    await session.execute(
        update(Trip).where(Trip.id == trip_id).values(updated_at=func.clock_timestamp())
    )
    return seq


async def reply_to(
    session: AsyncSession, trip_id: str, client_message_id: str
) -> StoredMessage | None:
    """Layover's saved reply to the traveller message with this `client_message_id`, found by the
    link the reply carries, wherever it sits in the conversation. None when there is none yet."""
    row = await session.scalar(
        select(TripMessage).where(
            TripMessage.trip_id == trip_id,
            TripMessage.reply_to_client_message_id == client_message_id,
        )
    )
    if row is None:
        return None
    return StoredMessage(
        seq=row.seq,
        role="layover",
        text=row.text,
        widgets=_widgets(row.widgets),
        client_message_id=row.client_message_id,
        created_at=row.created_at,
    )


async def is_latest_traveller_message(
    session: AsyncSession, trip_id: str, client_message_id: str
) -> bool:
    """Whether no traveller message came after this one: only the newest turn may change the
    brief, so a retried older message can't overwrite what a newer one saved."""
    newest = await session.scalar(
        select(TripMessage.client_message_id)
        .where(TripMessage.trip_id == trip_id, TripMessage.role == "traveller")
        .order_by(TripMessage.seq.desc())
        .limit(1)
    )
    return newest == client_message_id


async def append_reply(
    session: AsyncSession,
    trip_id: str,
    client_message_id: str,
    text: str,
    widgets: list[dict[str, Any]],
) -> bool:
    """Save Layover's reply to one traveller message, once, linked to that message's ID: a reply
    already saved for it (a "Try again" after the client lost the end of the stream, or a retry of
    an older message after a newer one was answered) is kept and nothing is added. The unique
    constraint on the link backs this up. Returns whether this call saved it. Raises LookupError
    for an unknown trip."""
    await _lock_trip(session, trip_id)
    if await reply_to(session, trip_id, client_message_id) is not None:
        return False
    await append_message(
        session, trip_id, "layover", text, widgets, reply_to_client_message_id=client_message_id
    )
    return True


async def load_trip(session: AsyncSession, trip_id: str) -> StoredTrip | None:
    """The trip with its messages in order and its brief, or None when there is no such trip."""
    trip = await session.get(Trip, trip_id)
    if trip is None:
        return None
    rows = (
        await session.scalars(
            select(TripMessage).where(TripMessage.trip_id == trip_id).order_by(TripMessage.seq)
        )
    ).all()
    stored = await session.get(TripBrief, trip_id)
    brief = BriefSummary.model_validate(stored.brief) if stored else None
    departure = Departure.model_validate(stored.departure) if stored and stored.departure else None
    pins = await _pins(session, trip_id)
    return StoredTrip(
        id=trip_id,
        messages=[
            StoredMessage(
                seq=r.seq,
                role=r.role,  # type: ignore[arg-type]
                text=r.text,
                widgets=_widgets(r.widgets),
                client_message_id=r.client_message_id,
                created_at=r.created_at,
            )
            for r in rows
        ],
        brief=brief,
        departure=departure,
        pinned=pins,
    )


async def _pins(session: AsyncSession, trip_id: str) -> list[Pin]:
    rows = (
        await session.scalars(
            select(TripPin)
            .where(TripPin.trip_id == trip_id)
            .order_by(TripPin.pinned_at, TripPin.message_seq, TripPin.widget_index)
        )
    ).all()
    return [
        Pin(
            message_seq=r.message_seq,
            widget_index=r.widget_index,
            kind=r.kind,
            pinned_at=r.pinned_at,
        )
        for r in rows
    ]


async def pin_widget(
    session: AsyncSession, trip_id: str, message_seq: int, widget_index: int
) -> list[Pin]:
    """Pin the stored widget at (`message_seq`, `widget_index`) and return the trip's pins.

    It points at the stored widget and never copies it. Pinning the same widget again changes
    nothing. Raises LookupError for an unknown trip, message or widget (the caller must not say
    which), and `Unpinnable` for a widget that cannot be pinned: a kind in `UNPINNABLE_KINDS`, or
    a card in the `error` state. The caller commits."""
    await _lock_trip(session, trip_id)
    stored = await session.scalar(
        select(TripMessage.widgets).where(
            TripMessage.trip_id == trip_id, TripMessage.seq == message_seq
        )
    )
    if stored is None or not 0 <= widget_index < len(stored):
        raise LookupError("unknown widget")
    widget = read_stored_widget(stored[widget_index])
    if widget.kind in UNPINNABLE_KINDS or widget.state == "error":
        raise Unpinnable(widget.kind)
    await session.execute(
        insert(TripPin)
        .values(
            trip_id=trip_id, message_seq=message_seq, widget_index=widget_index, kind=widget.kind
        )
        .on_conflict_do_nothing(index_elements=["trip_id", "message_seq", "widget_index"])
    )
    return await _pins(session, trip_id)


async def save_brief(
    session: AsyncSession,
    trip_id: str,
    brief: BriefSummary,
    departure: Departure | None,
) -> None:
    """Keep the brief (and where the traveller leaves from), replacing any earlier one.

    Raises LookupError for an unknown trip.
    """
    await _lock_trip(session, trip_id)
    values = {
        "brief": brief.model_dump(mode="json"),
        "state": brief.brief_state,
        "departure": departure.model_dump(mode="json") if departure else None,
    }
    await session.execute(
        insert(TripBrief)
        .values(trip_id=trip_id, **values)
        .on_conflict_do_update(
            index_elements=["trip_id"], set_={**values, "updated_at": func.clock_timestamp()}
        )
    )
    await session.execute(
        update(Trip).where(Trip.id == trip_id).values(updated_at=func.clock_timestamp())
    )


async def delete_brief(session: AsyncSession, trip_id: str) -> None:
    """Remove the trip's brief: a turn cleared its last field. Raises LookupError for an unknown
    trip."""
    await _lock_trip(session, trip_id)
    await session.execute(delete(TripBrief).where(TripBrief.trip_id == trip_id))
    await session.execute(
        update(Trip).where(Trip.id == trip_id).values(updated_at=func.clock_timestamp())
    )


def _widgets(stored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [upgrade_stored_widget(w) if isinstance(w, dict) else w for w in stored]


async def _lock_trip(session: AsyncSession, trip_id: str) -> None:
    locked = await session.scalar(select(Trip.id).where(Trip.id == trip_id).with_for_update())
    if locked is None:
        raise LookupError("unknown trip")
