"""The chat routes. Until the agents exist (build step 2, PR B) they stream a sample run, so the
website can be built against real routes.

Layover has no accounts (decision register, 19 Nov 2026), so these routes deliberately do not use
`CurrentUser` (an exception to .claude/rules/fastapi.md): the unguessable trip ID is the only key,
and the gateway's budget and user tag will use one fixed subject, `anonymous`. Until step 7's
limits the routes are closed (503) in production.

Which sample streams: `POST /v1/chat` streams `NEW_TRIP_SAMPLE` (a first message), and
`POST /v1/trips/{trip_id}/chat` streams `TRIP_SAMPLE`. PR B replaces both with the real run.

Both routes save as a real run would (so the website's reload works against them): the traveller's
message before the first event, and the sample reply's text and widgets as one Layover message
before `RUN_FINISHED` (a `RUN_ERROR` sample saves none). Each save is a short session of its own,
committed at once: no transaction is open while the stream runs. The sample's `threadId` is
replaced by the real trip's ID, and the body's `runId` is echoed.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.background import BackgroundTask

from app.api.trips import TripId
from app.chat.runs import RunInProgress, RunLease, acquire_run
from app.chat.sse import MEDIA_TYPE, encode_event
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    ChatInput,
    RunError,
    RunFinished,
    RunStarted,
    TextMessageContent,
)
from app.contract.samples import SamplesUnavailable, load_sample_chat
from app.problems import Problem
from app.trips.store import append_message, create_trip, load_trip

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


def _for_trip(events: list[ChatEvent], trip_id: str, run_id: str) -> list[ChatEvent]:
    """The sample's events with the real trip's ID and the request's run ID in the run's start
    and end."""
    return [
        e.model_copy(update={"thread_id": trip_id, "run_id": run_id})
        if isinstance(e, RunStarted | RunFinished)
        else e
        for e in events
    ]


def _reply(events: list[ChatEvent]) -> tuple[str, list[dict[str, Any]]] | None:
    """The sample reply's text and widgets as one Layover message; None for a run that ended in an
    error (nothing is saved) or said nothing."""
    if any(isinstance(e, RunError) for e in events):
        return None
    text = "".join(e.delta for e in events if isinstance(e, TextMessageContent))
    widgets = [e.content.model_dump(mode="json") for e in events if isinstance(e, ActivitySnapshot)]
    return (text, widgets) if text or widgets else None


async def _save(
    sessions: async_sessionmaker[AsyncSession],
    trip_id: str,
    role: str,
    text: str,
    widgets: list[dict[str, Any]],
    client_message_id: str | None,
) -> None:
    async with sessions() as session:
        await append_message(
            session,
            trip_id,
            role,  # type: ignore[arg-type]
            text,
            widgets,
            client_message_id,
        )
        await session.commit()


async def _stream(
    events: list[ChatEvent],
    lease: RunLease | None,
    sessions: async_sessionmaker[AsyncSession],
    trip_id: str,
) -> AsyncIterator[bytes]:
    reply = _reply(events)
    try:
        for event in events:
            if isinstance(event, RunFinished) and reply is not None:
                # Saved (and committed) before the client sees the run finish.
                await _save(sessions, trip_id, "layover", *reply, None)
            yield encode_event(event)
            await between_events()
    finally:
        if lease:
            lease.release()


def _response(
    request: Request, name: str, lease: RunLease | None, trip_id: str, run_id: str
) -> StreamingResponse:
    try:
        events = load_sample_chat(request.app.state.settings.samples_dir, name)
    except SamplesUnavailable as exc:
        if lease:
            lease.release()
        raise Problem(503, detail="Sample data is not available.", headers=RETRY_AFTER) from exc
    # The background task lets go of the trip even if the stream was never read.
    return StreamingResponse(
        _stream(_for_trip(events, trip_id, run_id), lease, request.app.state.sessionmaker, trip_id),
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
        "streams a sample run; the trip, the message and the sample reply are saved."
    ),
)
async def chat(request: Request, _: Gate, body: ChatInput) -> StreamingResponse:
    sessions = request.app.state.sessionmaker
    async with sessions() as session:
        trip_id = await create_trip(session)
        await append_message(
            session, trip_id, "traveller", body.message.content, [], body.message.id
        )
        await session.commit()
    return _response(request, NEW_TRIP_SAMPLE, acquire_run(trip_id), trip_id, body.run_id)


@router.post(
    "/trips/{trip_id}/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {MEDIA_TYPE: {}}}, **RESPONSES},
    description=(
        "Sends a message to an existing trip and streams the events (server-sent events). The "
        "body's `threadId`, when given, must equal the path's `trip_id`. For now this streams a "
        "sample run; the message and the sample reply are saved."
    ),
)
async def trip_chat(
    request: Request, trip_id: TripId, _: Gate, body: ChatInput
) -> StreamingResponse:
    if body.thread_id is not None and body.thread_id != trip_id:
        raise Problem(422, detail="threadId must be the trip in the path.")
    # Short sessions of their own, closed before streaming starts (no connection or transaction is
    # held while it runs).
    async with request.app.state.sessionmaker() as session:
        trip = await load_trip(session, trip_id)
    if trip is None:
        raise Problem(404, detail="No such trip.")
    try:
        lease = acquire_run(trip_id)
    except RunInProgress as exc:
        raise Problem(409, detail="This trip already has a run in progress.") from exc
    try:
        await _save(
            request.app.state.sessionmaker,
            trip_id,
            "traveller",
            body.message.content,
            [],
            body.message.id,
        )
    except BaseException:
        lease.release()
        raise
    return _response(request, TRIP_SAMPLE, lease, trip_id, body.run_id)
