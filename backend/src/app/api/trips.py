"""Read a working trip: its messages in order and its brief. Anonymous like the chat routes (see
`app.api.chat`): the unguessable trip ID is the only key."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime
from typing import Annotated, Literal

import structlog
from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from app.chat.offer import trip_state
from app.contract.intent import Departure
from app.contract.place import TripPlace
from app.contract.trip import Pin
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.db import SessionDep
from app.problems import Problem
from app.trips.store import Unpinnable, facts_to_show, load_facts, load_trip, pin_widget
from app.trips.stored_widgets import read_stored_widget

router = APIRouter(prefix="/trips", tags=["trips"])
log = structlog.get_logger()

# The IDs `create_trip` makes: 22 URL-safe characters. Anything else is a 422 problem.
TripId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{22}$")]


class WorkingMessage(BaseModel):
    seq: int
    role: Literal["traveller", "layover"]
    text: str
    widgets: list[Widget]
    created_at: datetime


class WorkingTrip(BaseModel):
    id: str
    messages: list[WorkingMessage]
    brief: BriefSummary | None
    departure: Departure | None
    pinned: list[Pin]
    place: TripPlace | None
    name: str | None
    month_key: str | None  # the travel month or dates read from the brief's "when"
    # "2026-12" when the brief's month is over, "2026-12-12" when only its day is; worked out
    # when read.
    passed_key: str | None
    facts: list[Widget]  # the saved facts about `place`


def _today() -> date:
    return datetime.now(UTC).date()


@router.get(
    "/{trip_id}",
    responses={404: {"description": "No such trip."}},
    description="Returns a working trip with its messages, brief, place and saved facts.",
)
async def get_trip(trip_id: TripId, session: SessionDep) -> WorkingTrip:
    trip = await load_trip(session, trip_id)
    if trip is None:
        raise Problem(404, detail="No such trip.")
    now = trip_state(trip, _today())
    facts = (
        await load_facts(session, trip.id, trip.place.id, trip.place.country) if trip.place else []
    )
    return WorkingTrip(
        id=trip.id,
        messages=[
            WorkingMessage(
                seq=m.seq,
                role=m.role,
                text=m.text,
                widgets=[read_stored_widget(w) for w in m.widgets],
                created_at=m.created_at,
            )
            for m in trip.messages
        ],
        brief=trip.brief,
        departure=trip.departure,
        pinned=trip.pinned,
        place=trip.place,
        name=now.name,
        month_key=now.month_key,
        passed_key=now.passed_key,
        facts=facts_to_show(facts, now.month_key),
    )


# The read-only sample trip's ID (the website's `SAMPLE_TRIP_ID`). It is not a working trip: a pin
# to it answers 404, as for any trip that does not exist.
SAMPLE_TRIP_ID = "sample-lisbon"
_TRIP_ID = re.compile(r"[A-Za-z0-9_-]{22}")
# The largest value the database's integer columns hold: a bigger position is a 422, not a 500.
_INT32_MAX = 2**31 - 1


class PinRequest(BaseModel):
    """Which stored widget to pin: the reply's position in the trip and the widget's index in it."""

    model_config = ConfigDict(extra="forbid")

    message_seq: int = Field(ge=1, le=_INT32_MAX)
    widget_index: int = Field(ge=0, le=_INT32_MAX)


@router.post(
    "/{trip_id}/pinned",
    responses={
        404: {"description": "No such trip, message or widget (the answer never says which)."},
        422: {"description": "The trip ID is not a working trip ID, or the body is bad."},
        409: {
            "description": "That card cannot be pinned: web results, choices, a brief, "
            "a booking, a card that failed, or a card about a place the trip is no longer about."
        },
    },
    description="Pins a stored widget to the trip's place and returns the trip's pinned list. "
    "Pinning the same widget again returns the same list. Only the holder of the working trip's "
    "ID may pin; the sample trip and share IDs are never accepted.",
)
async def pin(trip_id: str, body: PinRequest, session: SessionDep) -> list[Pin]:
    # `trip_id` is a plain string checked by hand, not the `TripId` path type: `sample-lisbon` is
    # not 22 characters, so the path type would answer it 422, but the plan says the read-only
    # sample answers 404 like an unknown trip. So the sample is refused first, then the shape.
    if trip_id == SAMPLE_TRIP_ID:
        raise Problem(404, detail="No such trip.")
    if not _TRIP_ID.fullmatch(trip_id):
        raise Problem(422, detail="That is not a trip ID.")
    try:
        pins = await pin_widget(session, trip_id, body.message_seq, body.widget_index)
    except LookupError:
        raise Problem(404, detail="No such trip.") from None
    except Unpinnable:
        raise Problem(409, detail="This card can't be added to the trip.") from None
    await session.commit()
    here = (body.message_seq, body.widget_index)
    kind = next(p.kind for p in pins if (p.message_seq, p.widget_index) == here)
    log.info(
        "trip_widget_pinned", trip=hashlib.sha256(trip_id.encode()).hexdigest()[:12], kind=kind
    )
    return pins
