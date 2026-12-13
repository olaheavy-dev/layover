"""Read a working trip: its messages in order and its brief. Anonymous like the chat routes (see
`app.api.chat`): the unguessable trip ID is the only key."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Path
from pydantic import BaseModel

from app.contract.intent import Departure
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.db import SessionDep
from app.problems import Problem
from app.trips.store import load_trip
from app.trips.stored_widgets import read_stored_widget

router = APIRouter(prefix="/trips", tags=["trips"])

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


@router.get(
    "/{trip_id}",
    responses={404: {"description": "No such trip."}},
    description="Returns a working trip with its messages and brief.",
)
async def get_trip(trip_id: TripId, session: SessionDep) -> WorkingTrip:
    trip = await load_trip(session, trip_id)
    if trip is None:
        raise Problem(404, detail="No such trip.")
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
    )
