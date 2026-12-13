"""Read a working trip: its messages in order and its brief. Anonymous like the chat routes (see
`app.api.chat`): the unguessable trip ID is the only key."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

import structlog
from fastapi import APIRouter, Path
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.contract.common import SourceLabel
from app.contract.intent import Departure
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.unloadable import Unloadable
from app.db import SessionDep
from app.problems import Problem
from app.trips.store import load_trip

router = APIRouter(prefix="/trips", tags=["trips"])
log = structlog.get_logger()
_WIDGET: TypeAdapter[Widget] = TypeAdapter(Widget)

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


# A stored kind as the API may echo and log it: a short snake_case name, as every kind is. Anything
# else (not text, too long, odd characters) is logged and returned as "unknown".
_KIND_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")


def _read_widget(stored: Any) -> Widget:
    """One stored widget as today's contract reads it (the store has already upgraded old web
    results). One that no longer validates, saved under an older shape or of a kind that no longer
    exists, comes back as `unloadable`, so the rest of the trip still loads (#267). Nothing is
    written back: the stored card stays as it was. The log line has the stored kind and the
    error's type only, never the trip's ID or any content."""
    try:
        return _WIDGET.validate_python(stored)
    except ValidationError as error:
        kind = stored.get("kind") if isinstance(stored, dict) else None
        original_kind = kind if isinstance(kind, str) and _KIND_NAME.fullmatch(kind) else "unknown"
        log.warning(
            "stored_widget_unloadable", original_kind=original_kind, error=type(error).__name__
        )
        return Unloadable(
            kind="unloadable",
            state="error",
            original_kind=original_kind,
            sources=[SourceLabel(status="unavailable", source="Layover")],
        )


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
                widgets=[_read_widget(w) for w in m.widgets],
                created_at=m.created_at,
            )
            for m in trip.messages
        ],
        brief=trip.brief,
        departure=trip.departure,
    )
