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
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal, get_args

import structlog
from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.contract.facts import DATED_KINDS, FactKind, params_month
from app.contract.intent import Departure
from app.contract.place import TRIP_PLACE_KINDS, PlaceRef, PlaceWidget, TripPlace
from app.contract.trip import Pin
from app.contract.widgets import Widget
from app.contract.widgets.advice_card import AdviceCard
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.passages import Passages
from app.contract.widgets.web_results import upgrade_stored_widget
from app.sources.fcdo_pages import advice_page, page_url, quoted_page
from app.tools.place_match import same_place
from app.trips.models import Trip, TripBrief, TripFact, TripMessage, TripPin
from app.trips.stored_widgets import read_stored_widget

Role = Literal["traveller", "layover"]
OpenQuestion = Literal["place"]
log = structlog.get_logger()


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
    place: TripPlace | None = None
    declined_places: tuple[str, ...] = ()
    open_question: OpenQuestion | None = None


@dataclass(frozen=True)
class StoredFact:
    kind: str
    params: str
    widget: Widget | None  # None: the fact does not apply to the place
    fetched_at: datetime


class Unpinnable(Exception):
    """The widget exists but is not a side answer that can be pinned. Carries its kind only."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


# Kinds that never go to the trip's place: web results stay in the chat (decision 0011, 0017), a
# card that failed to load has nothing to show, and the rest are the chat's own questions and the
# trip's own sections rather than facts about the place.
UNPINNABLE_KINDS = frozenset(
    {"web_results", "unloadable", "choices", "brief_summary", "booking_approval", "place_offer"}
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
        place=_stored_place(trip.place),
        declined_places=tuple(trip.declined_places),
        open_question=trip.open_question,  # type: ignore[arg-type]
    )


def _stored_place(stored: dict[str, Any] | None) -> TripPlace | None:
    """The trip's saved place. One that no longer reads as today's contract counts as none, so
    the trip still opens; only the error's type is logged, never the saved value."""
    if stored is None:
        return None
    try:
        return TripPlace.model_validate(stored)
    except ValidationError as error:
        log.warning("stored_place_unreadable", error=type(error).__name__)
        return None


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
            place_id=r.place_id or None,
            place_name=r.place_name,
        )
        for r in rows
    ]


async def pin_widget(
    session: AsyncSession, trip_id: str, message_seq: int, widget_index: int
) -> list[Pin]:
    """Pin the stored widget at (`message_seq`, `widget_index`) and return the trip's pins.

    It points at the stored widget and never copies it, and names the trip's place at the time.
    A pin never moves: pinning the same widget again under the same place changes nothing, and
    under another place makes a second pin, so each place shows its own.

    Raises LookupError for an unknown trip, message or widget (the caller must not say which), and
    `Unpinnable` for a widget that cannot be pinned: a kind in `UNPINNABLE_KINDS`, a card in the
    `error` state or one that is never drawn, or, once the trip has a place, a card that is not
    about it (`_is_about`). The check is made on every request, under the trip's lock, so it also
    holds for a repeated request and for one that meets a change of place. The caller commits."""
    await _lock_trip(session, trip_id)
    stored = await session.scalar(
        select(TripMessage.widgets).where(
            TripMessage.trip_id == trip_id, TripMessage.seq == message_seq
        )
    )
    if stored is None or not 0 <= widget_index < len(stored):
        raise LookupError("unknown widget")
    widget = read_stored_widget(stored[widget_index])
    hidden = isinstance(widget, Passages) and widget.hidden
    if widget.kind in UNPINNABLE_KINDS or widget.state == "error" or hidden:
        raise Unpinnable(widget.kind)
    place = _stored_place(await session.scalar(select(Trip.place).where(Trip.id == trip_id)))
    if place and not _is_about(widget, place):
        raise Unpinnable(widget.kind)
    await session.execute(
        insert(TripPin)
        .values(
            trip_id=trip_id,
            message_seq=message_seq,
            widget_index=widget_index,
            kind=widget.kind,
            place_id=place.id if place else "",
            place_name=place.name if place else None,
            pinned_at=func.clock_timestamp(),
        )
        .on_conflict_do_nothing(
            index_elements=["trip_id", "message_seq", "widget_index", "place_id"]
        )
    )
    return await _pins(session, trip_id)


def _is_about(widget: Widget, place: TripPlace) -> bool:
    """Whether a card may go to a trip about `place`. Travel advice, the card or its quoted
    passages, is about a GOV.UK page, so it must be the page the place takes today; any other card
    with `about` must be about the place itself. A card of those kinds that does not say its place
    is not about it. Other kinds have no `about`."""
    if not isinstance(widget, PlaceWidget):
        return True
    if widget.about is None:
        return False
    quoted, page = _advice_page_of(widget), advice_page(place)
    if quoted is not None and page is not None:
        return quoted == page_url(page.slug)
    return same_place(widget.about, PlaceRef(id=place.id, country=place.country))


def _advice_page_of(widget: Widget) -> str | None:
    """The one GOV.UK travel advice page a card links to or quotes from."""
    if isinstance(widget, AdviceCard):
        return quoted_page(str(widget.fcdo_url))
    if isinstance(widget, Passages):
        pages = {quoted_page(str(passage.url)) for passage in widget.passages}
        return pages.pop() if len(pages) == 1 else None
    return None


async def set_place(session: AsyncSession, trip_id: str, place: TripPlace) -> None:
    """Make `place` the trip's place. Only the traveller's yes to an offer may lead here.

    Raises ValueError for a country or a region, and LookupError for an unknown trip.
    """
    if place.kind not in TRIP_PLACE_KINDS:
        raise ValueError("only a town or an island can be a trip's place")
    await _lock_trip(session, trip_id)
    await _update_trip(session, trip_id, place=place.model_dump(mode="json"))


async def decline_place(session: AsyncSession, trip_id: str, place_id: str) -> None:
    """Remember that the traveller said "Not yet" to this place. Raises LookupError."""
    await _lock_trip(session, trip_id)
    declined = await session.scalar(select(Trip.declined_places).where(Trip.id == trip_id))
    if place_id not in (declined or []):
        await _update_trip(session, trip_id, declined_places=[*(declined or []), place_id])


async def set_open_question(
    session: AsyncSession, trip_id: str, question: OpenQuestion | None
) -> None:
    """Keep the question the next message may answer, or clear it. Raises LookupError."""
    await _lock_trip(session, trip_id)
    await _update_trip(session, trip_id, open_question=question)


async def _update_trip(session: AsyncSession, trip_id: str, **values: Any) -> None:
    await session.execute(
        update(Trip).where(Trip.id == trip_id).values(updated_at=func.clock_timestamp(), **values)
    )


async def save_fact(
    session: AsyncSession,
    trip_id: str,
    place_id: str,
    kind: FactKind,
    params: str,
    widget: Widget | None,
) -> None:
    """Keep one fact about one place, replacing the one kept before. A dated fact's `params` start
    with the month key it was fetched for (`params_month`); a clock fact's releases follow it.
    `widget` None means the fact does not apply.

    Raises ValueError for a card of another kind or a card not about `place_id`, and LookupError
    for an unknown trip.
    """
    if widget is not None:
        if widget.kind != kind:
            raise ValueError("the card's kind is not the fact's kind")
        about = widget.about if isinstance(widget, PlaceWidget) else None
        if about is None or about.id != place_id:
            raise ValueError("the card is not about the fact's place")
    await _lock_trip(session, trip_id)
    values = {
        "params": params,
        "widget": widget.model_dump(mode="json") if widget else None,
    }
    await session.execute(
        insert(TripFact)
        .values(trip_id=trip_id, place_id=place_id, kind=kind, **values)
        .on_conflict_do_update(
            index_elements=["trip_id", "place_id", "kind"],
            set_={**values, "fetched_at": func.clock_timestamp()},
        )
    )


async def load_facts(
    session: AsyncSession, trip_id: str, place_id: str, country: str | None = None
) -> list[StoredFact]:
    """The facts kept for one of the trip's places, in `FactKind`'s order. A saved card that no
    longer reads as today's contract is left out, so it is fetched again; so is one about another
    listing of the place (`country`: Jerusalem is listed under two)."""
    rows = (
        await session.scalars(
            select(TripFact).where(TripFact.trip_id == trip_id, TripFact.place_id == place_id)
        )
    ).all()
    order = get_args(FactKind)
    found = []
    for row in sorted(rows, key=lambda r: order.index(r.kind) if r.kind in order else len(order)):
        widget = None if row.widget is None else read_stored_widget(row.widget)
        about = widget.about if isinstance(widget, PlaceWidget) else None
        here = None if country is None else PlaceRef(id=place_id, country=country)
        if here is not None and about is not None and not same_place(about, here):
            continue
        if widget is None or widget.kind != "unloadable":
            found.append(StoredFact(row.kind, row.params, widget, row.fetched_at))
    return found


def facts_to_show(facts: Sequence[StoredFact], month_key: str | None) -> list[Widget]:
    """The cards of `facts` for a trip travelling at `month_key`: a fact that does not apply has
    none, and a dated fact fetched for other dates is left out."""
    return [
        fact.widget
        for fact in facts
        if fact.widget is not None
        and (fact.kind not in DATED_KINDS or params_month(fact.params) == month_key)
    ]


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
