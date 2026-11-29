"""The chat routes. Until the agents exist (build step 2, PR B) they stream a sample run, so the
website can be built against real routes.

Layover has no accounts (decision register, 19 Nov 2026), so these routes deliberately do not use
`CurrentUser` (an exception to .claude/rules/fastapi.md): the unguessable trip ID is the only key,
and the gateway's budget and user tag will use one fixed subject, `anonymous`. Until step 7's
limits the routes are closed (503) in production.

Which sample streams: `POST /v1/chat` streams `NEW_TRIP_SAMPLE` (a first message), and
`POST /v1/trips/{trip_id}/chat` streams `TRIP_SAMPLE`. PR B replaces both with the real run.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from app.api.trips import TripId
from app.chat.runs import RunInProgress, RunLease, acquire_run
from app.chat.sse import MEDIA_TYPE, encode_event
from app.contract.chat import ChatEvent, ChatInput
from app.contract.samples import SamplesUnavailable, load_sample_chat
from app.problems import Problem
from app.trips.store import load_trip

router = APIRouter(tags=["chat"])

NEW_TRIP_SAMPLE = "brief-first-message"
TRIP_SAMPLE = "brief-confirmed"

RETRY_AFTER = {"Retry-After": "300"}
RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"description": "No such trip."},
    409: {"description": "The trip already has a run streaming."},
    415: {"description": "The body is not JSON."},
    503: {"description": "Chat is closed in production, or sample data is missing."},
}


async def no_pause() -> None:
    await asyncio.sleep(0)


# Called between events. Tests replace it to hold a stream open; PR B drops it.
between_events = no_pause


async def _gate(request: Request) -> None:
    """A dependency, so it runs before the route's code, but FastAPI reads and decodes the JSON
    body first: malformed JSON gets a 422 even where chat is closed (503). A body that is not JSON
    at all is refused here (415) before it is parsed as a ChatInput."""
    if request.app.state.settings.app_env == "production":
        raise Problem(503, detail="Chat is not open yet.", headers=RETRY_AFTER)
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        raise Problem(415, detail="Send the message as application/json.")


Gate = Annotated[None, Depends(_gate)]


async def _stream(events: list[ChatEvent], lease: RunLease | None) -> AsyncIterator[bytes]:
    try:
        for event in events:
            yield encode_event(event)
            await between_events()
    finally:
        if lease:
            lease.release()


def _response(request: Request, name: str, lease: RunLease | None) -> StreamingResponse:
    try:
        events = load_sample_chat(request.app.state.settings.samples_dir, name)
    except SamplesUnavailable as exc:
        if lease:
            lease.release()
        raise Problem(503, detail="Sample data is not available.", headers=RETRY_AFTER) from exc
    # The background task lets go of the trip even if the stream was never read.
    return StreamingResponse(
        _stream(events, lease),
        media_type=MEDIA_TYPE,
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
        background=BackgroundTask(lease.release) if lease else None,
    )


@router.post(
    "/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {MEDIA_TYPE: {}}}, **RESPONSES},
    description=(
        "Starts a new trip's first run and streams the events (server-sent events). For now this "
        "streams a sample run and saves nothing."
    ),
)
async def chat(request: Request, _: Gate, body: ChatInput) -> StreamingResponse:
    return _response(request, NEW_TRIP_SAMPLE, None)


@router.post(
    "/trips/{trip_id}/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {MEDIA_TYPE: {}}}, **RESPONSES},
    description=(
        "Sends a message to an existing trip and streams the events (server-sent events). The "
        "body's `threadId`, when given, must equal the path's `trip_id`. For now this streams a "
        "sample run."
    ),
)
async def trip_chat(
    request: Request, trip_id: TripId, _: Gate, body: ChatInput
) -> StreamingResponse:
    if body.thread_id is not None and body.thread_id != trip_id:
        raise Problem(422, detail="threadId must be the trip in the path.")
    # A short session of its own, closed before streaming starts (no connection held while it runs).
    async with request.app.state.sessionmaker() as session:
        trip = await load_trip(session, trip_id)
    if trip is None:
        raise Problem(404, detail="No such trip.")
    try:
        lease = acquire_run(trip_id)
    except RunInProgress as exc:
        raise Problem(409, detail="This trip already has a run in progress.") from exc
    return _response(request, TRIP_SAMPLE, lease)
