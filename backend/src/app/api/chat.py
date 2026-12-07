"""The chat routes: each message runs through the supervisor (app/chat/run.py), always.

Layover has no accounts (decision register, 19 Nov 2026), so these routes deliberately do not use
`CurrentUser` (an exception to .claude/rules/fastapi.md): the unguessable trip ID is the only key,
and the gateway's budget and user tag use one fixed subject, `anonymous`. Until step 7's limits the
routes are closed (503) in production.

`Settings.chat_mode` (CHAT_REPLIES) only chooses the model behind the agents: the real one, or the
scripted one the website's end-to-end tests use (no model call, no Tavily call). The route and the
workflow are the same in both.

- `POST /v1/chat` runs a first message. A message about travel creates the trip (the
  `trip_created` event); a `not_travel` one creates nothing.
- `POST /v1/trips/{trip_id}/chat` runs a message on an existing trip.

What a run saves, and when, is in app/chat/run.py.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from app.api.trips import TripId
from app.chat.run import run_chat
from app.chat.runs import RunInProgress, RunLease, acquire_run
from app.chat.sse import MEDIA_TYPE, encode_event
from app.contract.chat import ChatInput
from app.problems import Problem
from app.trips.store import load_trip, new_trip_id

router = APIRouter(tags=["chat"])

RETRY_AFTER = {"Retry-After": "300"}
RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"description": "No such trip."},
    409: {"description": "The trip already has a run streaming."},
    415: {"description": "The body is not JSON."},
    503: {"description": "Chat is closed in production."},
}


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


def _streaming(body: AsyncIterator[bytes], lease: RunLease | None) -> StreamingResponse:
    # The background task lets go of the trip even if the stream was never read.
    return StreamingResponse(
        body,
        media_type=MEDIA_TYPE,
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
        background=BackgroundTask(lease.release) if lease else None,
    )


async def _agent_stream(
    request: Request, lease: RunLease, trip_id: str | None, body: ChatInput, new_id: str | None
) -> AsyncIterator[bytes]:
    try:
        async for event in run_chat(
            request.app.state.sessionmaker,
            request.app.state.team,
            trip_id,
            body.message,
            body.run_id,
            new_id=new_id,
        ):
            yield encode_event(event)
    finally:
        lease.release()


@router.post(
    "/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {MEDIA_TYPE: {}}}, **RESPONSES},
    description=(
        "Starts a new trip's first run and streams the events (server-sent events). A message "
        "about travel creates the trip (the `trip_created` event); a `not_travel` one creates "
        "nothing."
    ),
)
async def chat(request: Request, _: Gate, body: ChatInput) -> StreamingResponse:
    trip_id = new_trip_id()
    lease = acquire_run(trip_id)
    return _streaming(_agent_stream(request, lease, None, body, trip_id), lease)


@router.post(
    "/trips/{trip_id}/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {MEDIA_TYPE: {}}}, **RESPONSES},
    description=(
        "Sends a message to an existing trip and streams the events (server-sent events). The "
        "body's `threadId`, when given, must equal the path's `trip_id`."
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
    return _streaming(_agent_stream(request, lease, trip_id, body, None), lease)
