"""One chat run: the traveller's message in, AG-UI events out (build plan 2, Task 11).

    async for event in run_chat(sessions, team, trip_id, message, run_id):
        ...

Order of a run, and what is saved when (each save a short session of its own, committed at once:
no transaction is held across a model call, .claude/rules/fastapi.md):

1. `RUN_STARTED`. A first message has no trip yet, so its `threadId` is a new trip ID that is used
   only if the trip is kept.
2. An existing trip saves the traveller's message first (a resend with the same message ID is
   saved once). If Layover already replied to that message (the client lost the end of the
   stream and pressed "Try again"), the saved reply is sent again and nothing runs or is saved.
3. The supervisor's graph runs; each step is a `SUBAGENT_STARTED` and `SUBAGENT_FINISHED`. On a
   first message, once the route is known, the trip is created and the message saved, and
   `trip_created` is sent; a `not_travel` first message creates nothing and sends none.
4. The reply and the brief are saved together, once per traveller message.
5. The reply's text and widgets, then `RUN_FINISHED`.

Any failure ends the run with `RUN_ERROR` and saves no reply: no half message is kept, and "Try
again" runs the message again. Errors are logged by type only: their text can hold the
traveller's words.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator, Sequence

import structlog
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.classifier import TurnSummary
from app.agents.models import MonthlyBudgetExhausted
from app.agents.supervisor import STEP_NAMES, Reply, Route, Supervisor, Team, Turn
from app.brief.state import BriefState
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    RunError,
    RunFinished,
    RunStarted,
    SubagentFinished,
    SubagentStarted,
    TextMessageContent,
    TextMessageEnd,
    TextMessageStart,
    TripCreated,
    TripCreatedValue,
    UserMessage,
)
from app.contract.intent import Departure
from app.contract.widgets import Widget
from app.contract.widgets.choices import Choices
from app.trips.store import (
    StoredMessage,
    StoredTrip,
    append_message,
    append_reply,
    create_trip,
    load_trip,
    new_trip_id,
    reply_to,
    save_brief,
)

log = structlog.get_logger()

ERROR_TEXT = "Layover could not finish that just now. Try again."
BUDGET_TEXT = "Layover has used its model budget for this month. Try again next month."
_WIDGETS: TypeAdapter[list[Widget]] = TypeAdapter(list[Widget])
_SENTENCE = re.compile(r"(?<=[.?!])\s+")


def pending_choices(messages: Sequence[StoredMessage]) -> tuple[Departure, ...]:
    """The options of a "which one?" question still waiting: the latest message is Layover's, and
    it holds a `choices` widget."""
    if not messages or messages[-1].role != "layover":
        return ()
    for widget in _WIDGETS.validate_python(messages[-1].widgets):
        if isinstance(widget, Choices) and widget.options:
            return tuple(o.departure for o in widget.options if o.departure is not None)
    return ()


def history_of(messages: Sequence[StoredMessage]) -> list[TurnSummary]:
    return [TurnSummary(m.role, m.text) for m in messages]


def reply_events(message_id: str, text: str, widgets: Sequence[Widget]) -> list[ChatEvent]:
    """The reply as events: the text in sentence-sized deltas, then each widget."""
    events: list[ChatEvent] = []
    if text:
        events.append(TextMessageStart(message_id=message_id))
        parts = _SENTENCE.split(text)
        for index, part in enumerate(parts):
            delta = part if index == len(parts) - 1 else part + " "
            events.append(TextMessageContent(message_id=message_id, delta=delta))
        events.append(TextMessageEnd(message_id=message_id))
    events += [
        ActivitySnapshot(message_id=message_id, activity_type=w.kind, content=w) for w in widgets
    ]
    return events


async def run_chat(
    sessions: async_sessionmaker[AsyncSession],
    team: Team,
    trip_id: str | None,
    message: UserMessage,
    run_id: str,
    *,
    new_id: str | None = None,
) -> AsyncIterator[ChatEvent]:
    """Run one message. `trip_id` is None for a first message (`POST /v1/chat`), whose trip, if
    kept, gets `new_id` (made here when not given). The route has already checked that an
    existing trip exists, and holds the trip's run lease."""
    thread_id = trip_id or new_id or new_trip_id()
    yield RunStarted(thread_id=thread_id, run_id=run_id)
    created = False
    try:
        stored: StoredTrip | None = None
        if trip_id is not None:
            async with sessions() as session:
                await append_message(session, trip_id, "traveller", message.content, [], message.id)
                saved = await reply_to(session, trip_id, message.id)
                stored = await load_trip(session, trip_id)
                await session.commit()
            if saved is not None:
                for event in reply_events(
                    f"{run_id}-reply", saved.text, _WIDGETS.validate_python(saved.widgets)
                ):
                    yield event
                yield RunFinished(thread_id=thread_id, run_id=run_id)
                return

        # The conversation before this message (on a resend it is already saved: leave it out).
        messages = [
            m for m in (stored.messages if stored else []) if m.client_message_id != message.id
        ]
        brief = BriefState.from_stored(
            stored.brief if stored else None,
            stored.departure if stored else None,
            pending_choices(messages),
        )

        async def keep(route: Route) -> None:
            nonlocal created
            if trip_id is not None or route == "decline":
                return
            async with sessions() as session:
                await create_trip(session, thread_id)
                await append_message(
                    session, thread_id, "traveller", message.content, [], message.id
                )
                await session.commit()
            created = True

        turn = Turn(message.content, history_of(messages), brief, routed=keep)
        reply: Reply | None = None
        async for step in Supervisor(team).run(turn):
            sub_id = f"{run_id}-{step.step_id}"
            if step.kind == "started":
                yield SubagentStarted(
                    subagent_run_id=sub_id,
                    name=step.step_id,
                    description=STEP_NAMES.get(step.step_id),
                )
            elif step.kind == "finished":
                yield SubagentFinished(subagent_run_id=sub_id)
                if step.step_id == "classify" and created:
                    yield TripCreated(value=TripCreatedValue(trip_id=thread_id))
            else:
                reply = step.value
        if reply is None:
            raise RuntimeError("the graph gave no reply")

        if trip_id is not None or created:
            async with sessions() as session:
                saved_now = await append_reply(
                    session,
                    thread_id,
                    message.id,
                    reply.text,
                    [w.model_dump(mode="json") for w in reply.widgets],
                )
                if saved_now and reply.brief is not None and reply.brief.has_fields:
                    await save_brief(session, thread_id, reply.brief.summary(), reply.brief.origin)
                await session.commit()
        for event in reply_events(f"{run_id}-{uuid.uuid4().hex[:8]}", reply.text, reply.widgets):
            yield event
        yield RunFinished(thread_id=thread_id, run_id=run_id)
    except Exception as exc:  # every failure ends the run the same way, with no text of its own
        budget = isinstance(exc, MonthlyBudgetExhausted)
        log.warning("chat_run_failed", error=type(exc).__name__)
        yield RunError(
            message=BUDGET_TEXT if budget else ERROR_TEXT,
            code="model_budget_used_up" if budget else "run_failed",
        )
