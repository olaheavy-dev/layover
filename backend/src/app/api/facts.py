"""`POST /v1/trips/{trip_id}/facts`: gather the facts a trip's panel is missing and stream each
card as it arrives, as server-sent events (step 3 design, 6b). No model is called.

Anonymous like the chat routes (the unguessable trip ID is the only key), and closed (503) in
production until step 7's limits, as chat is. A trip has one run at a time for each place, so a
change of place never waits for the old one. Every finished card is saved, under the place the run
started with, before it is sent.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter
from starlette.background import BackgroundTask

from app.api.trips import TripId
from app.brief.travel_time import month_key, travel_time
from app.chat.runs import RunInProgress, RunLease, acquire_run
from app.chat.sse import MEDIA_TYPE
from app.contract.facts import (
    FactAbsent,
    FactEvent,
    FactReady,
    FactsDone,
    FactsRequest,
    FactsStart,
)
from app.contract.widgets import Widget
from app.explore.cache import SourceCache
from app.facts import FactContext, FactSource
from app.facts.service import due, expected, gather
from app.problems import Problem
from app.trips.store import StoredFact, load_facts, load_trip, save_fact

router = APIRouter(prefix="/trips", tags=["facts"])

RETRY_AFTER = {"Retry-After": "300"}
_EVENTS: TypeAdapter[FactEvent] = TypeAdapter(FactEvent)


class EventStreamResponse(StreamingResponse):
    """So the OpenAPI description lists the events under `text/event-stream`."""

    media_type = MEDIA_TYPE


def _today() -> date:
    return datetime.now(UTC).date()


def run_key(trip_id: str, place_id: str) -> str:
    """The name of one trip's run for one place (a chat run's name is the trip ID alone)."""
    return f"facts:{trip_id}:{place_id}"


def _encode(event: FactEvent) -> bytes:
    return b"data: " + _EVENTS.dump_json(event) + b"\n\n"


async def _gate(request: Request) -> None:
    """Refuse a request this route may not serve.

    A dependency, so it runs before the route's code, but FastAPI reads and decodes the JSON body
    first: malformed JSON gets a 422 even where the route is closed (503). A body that is not JSON
    at all is refused here (415) before it is parsed as a FactsRequest.
    """
    if request.app.state.settings.app_env == "production":
        raise Problem(503, detail="Trip facts are not open yet.", headers=RETRY_AFTER)
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        raise Problem(415, detail="Send the request as application/json.")


async def _stream(
    request: Request,
    trip_id: str,
    ctx: FactContext,
    sources: Sequence[FactSource],
    stored: Sequence[StoredFact],
    lease: RunLease,
) -> AsyncGenerator[bytes]:
    place_id = ctx.place.id
    saving = asyncio.Lock()  # one save at a time: they all lock the same trip anyway

    async def keep(source: FactSource, widget: Widget | None) -> None:
        async with saving, request.app.state.sessionmaker() as session:
            await save_fact(session, trip_id, place_id, source.kind, source.params(ctx), widget)
            await session.commit()

    try:
        start = FactsStart(
            type="start",
            place_id=place_id,
            month_key=month_key(ctx.when),
            kinds=expected(ctx, sources),
        )
        yield _encode(start)
        async with aclosing(gather(ctx, sources, stored=stored, keep=keep)) as results:
            async for kind, widget in results:
                if widget is None:
                    yield _encode(FactAbsent(type="absent", place_id=place_id, kind=kind))
                else:
                    yield _encode(FactReady(type="fact", place_id=place_id, widget=widget))
        yield _encode(FactsDone(type="done", place_id=place_id))
    finally:
        lease.release()


@router.post(
    "/{trip_id}/facts",
    response_class=EventStreamResponse,
    responses={
        # The schema is that of one event's data, not of the whole stream.
        200: {"model": FactEvent, "description": "Server-sent events, each one a `FactEvent`."},
        404: {"description": "No such trip."},
        409: {
            "description": "The trip has no place, its place has just changed, or a run for it "
            "is already going."
        },
        415: {"description": "The body is not JSON."},
        503: {"description": "Closed in production."},
    },
    description=(
        "Fetches the facts about the trip's place that are missing, old or failed (with "
        "`retry`, only that one) and streams them as server-sent events: `start` with the cards "
        "to expect, one `fact` or `absent` for each as it arrives, then `done`. A fetch that "
        "fails over a good saved card sends the saved card."
    ),
)
async def trip_facts(
    request: Request,
    trip_id: TripId,
    _: Annotated[None, Depends(_gate)],
    body: FactsRequest,
) -> EventStreamResponse:
    today = _today()
    # A short session, closed before anything slow or streamed.
    async with request.app.state.sessionmaker() as session:
        trip = await load_trip(session, trip_id)
        if trip is None:
            raise Problem(404, detail="No such trip.")
        if trip.place is None:
            raise Problem(409, detail="This trip has no place yet.")
    place_id = trip.place.id
    try:
        lease = acquire_run(run_key(trip_id, place_id))
    except RunInProgress as exc:
        raise Problem(409, detail="This trip's facts are already being fetched.") from exc
    try:
        # Read again now the run is held: a run that has just ended may have saved facts.
        async with request.app.state.sessionmaker() as session:
            trip = await load_trip(session, trip_id)
            if trip is None:
                raise Problem(404, detail="No such trip.")
            if trip.place is None or trip.place.id != place_id:
                raise Problem(409, detail="This trip's place has just changed.")
            stored = await load_facts(session, trip_id, place_id, trip.place.country)
        ctx = FactContext(
            place=trip.place,
            when=travel_time(trip.brief.when if trip.brief else None, today),
            client=request.app.state.facts_client,
            cache=SourceCache(request.app.state.sessionmaker),
            today=today,
        )
        sources = due(request.app.state.fact_sources, stored, ctx, body.retry)
    except BaseException:
        lease.release()
        raise
    events = _stream(request, trip_id, ctx, sources, stored, lease)

    async def close() -> None:
        # Lets go even if the stream was never read, or was left part way.
        await events.aclose()
        lease.release()

    return EventStreamResponse(
        events,
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
        background=BackgroundTask(close),
    )
