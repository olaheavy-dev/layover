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
3. The supervisor's graph (or the baseline, one agent behind the same events) runs; each step is
   a `SUBAGENT_STARTED` and `SUBAGENT_FINISHED`. On a first message, once the route is known, the
   trip is created and the message saved, and
   `trip_created` is sent; a `not_travel` first message creates nothing and sends none.
4. The reply, the brief and what the reply says about the trip's place are saved together, once
   per traveller message. A change to the trip's place, month or name is then sent as
   `trip_update`.
5. The reply's text and widgets, then `RUN_FINISHED`.

Any failure ends the run with `RUN_ERROR` and saves no reply: no half message is kept, and "Try
again" runs the message again. Errors are logged by type only: their text can hold the
traveller's words.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.baseline import Baseline, BaselineError
from app.agents.brief import BriefAgentError
from app.agents.classifier import ClassifierError, TurnSummary
from app.agents.models import MonthlyBudgetExhausted
from app.agents.place_steps import open_airport_question
from app.agents.research import ResearchError
from app.agents.supervisor import STEP_NAMES, Reply, Route, Supervisor, Team, Turn
from app.brief.state import BriefState
from app.chat.offer import PlaceState, trip_state
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    ReplySaved,
    ReplySavedValue,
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
    TripUpdate,
    UserMessage,
)
from app.contract.intent import Departure
from app.contract.widgets import Widget
from app.contract.widgets.choices import Choices
from app.contract.widgets.place_offer import PlaceOffer
from app.facts.service import read_back
from app.trips.store import (
    StoredFact,
    StoredMessage,
    StoredTrip,
    append_message,
    append_reply,
    create_trip,
    decline_place,
    delete_brief,
    is_latest_traveller_message,
    load_facts,
    load_trip,
    new_trip_id,
    reply_to,
    save_brief,
    set_open_question,
    set_place,
)
from app.trips.stored_widgets import read_stored_widget

log = structlog.get_logger()

# Errors the agents raise with a fixed message from code (for example "no brief step").
AGENT_ERRORS = (BaselineError, ClassifierError, BriefAgentError, ResearchError)

ERROR_TEXT = "Layover could not finish that just now. Try again."
OVERTAKEN_TEXT = (
    "A later message has already been answered, so Layover won't answer this one now. "
    "Send it again if you still need it."
)
BUDGET_TEXT = "Layover has used its model budget for this month. Try again next month."
_SENTENCE = re.compile(r"(?<=[.?!])\s+")


def _today() -> date:
    return datetime.now(UTC).date()


def read_widgets(stored: Sequence[object]) -> list[Widget]:
    """Every stored widget, read as the trip route reads it: one that no longer loads (or is not a
    card at all) comes back as `unloadable`, so a replayed reply matches a reload and one bad card
    can't stop every later message to the trip (#289)."""
    return [read_stored_widget(raw) for raw in stored]


async def _is_latest(
    sessions: async_sessionmaker[AsyncSession], trip_id: str, client_message_id: str
) -> bool:
    async with sessions() as session:
        return await is_latest_traveller_message(session, trip_id, client_message_id)


def pending_choices(messages: Sequence[StoredMessage]) -> tuple[Departure, ...]:
    """The options of a "which one?" question still waiting: the latest message is Layover's, and
    it holds a `choices` widget."""
    if not messages or messages[-1].role != "layover":
        return ()
    for widget in read_widgets(messages[-1].widgets):
        if isinstance(widget, Choices) and widget.options:
            return tuple(o.departure for o in widget.options if o.departure is not None)
    return ()


def _asked(message: StoredMessage) -> str:
    """The message as the models read it, with a question about the place that is only in its
    widget (the reply's text may be empty)."""
    questions = [
        widget.question
        for widget in read_widgets(message.widgets)
        if isinstance(widget, PlaceOffer)
        or (isinstance(widget, Choices) and any(o.place for o in widget.options or []))
    ]
    return " ".join([message.text, *(q for q in questions if q)]).strip()


def history_of(messages: Sequence[StoredMessage]) -> list[TurnSummary]:
    return [TurnSummary(m.role, _asked(m)) for m in messages]


def reply_events(message_id: str, text: str, widgets: Sequence[Widget]) -> list[ChatEvent]:
    """The reply as events: the text in sentence-sized deltas, then each widget under an ID of its
    own (`<message_id>-w<index>`)."""
    events: list[ChatEvent] = []
    if text:
        events.append(TextMessageStart(message_id=message_id))
        parts = _SENTENCE.split(text)
        for index, part in enumerate(parts):
            delta = part if index == len(parts) - 1 else part + " "
            events.append(TextMessageContent(message_id=message_id, delta=delta))
        events.append(TextMessageEnd(message_id=message_id))
    # Each widget has its own ID: the website replaces a part that shares an ID, so a widget under
    # the text's ID would erase the text (Codex round 2). The IDs follow from the reply's ID and
    # the widget's place, so a replayed reply gets the same ones and nothing needs storing.
    events += [
        ActivitySnapshot(message_id=f"{message_id}-w{index}", activity_type=w.kind, content=w)
        for index, w in enumerate(widgets)
    ]
    return events


async def run_chat(
    sessions: async_sessionmaker[AsyncSession],
    team: Team | Baseline,
    trip_id: str | None,
    message: UserMessage,
    run_id: str,
    *,
    new_id: str | None = None,
    rejoin: bool = False,
) -> AsyncIterator[ChatEvent]:
    """Run one message. `trip_id` is None for a first message (`POST /v1/chat`), whose trip, if
    kept, gets `new_id` (made here when not given). The route has already checked that an
    existing trip exists, and holds the trip's run lease. `rejoin` marks a retried first message
    that found its trip (#178): the run goes on that trip and sends `trip_created` again, so the
    website learns the ID."""
    thread_id = trip_id or new_id or new_trip_id()
    yield RunStarted(thread_id=thread_id, run_id=run_id)
    if rejoin:
        yield TripCreated(name="trip_created", value=TripCreatedValue(trip_id=thread_id))
    created = False
    try:
        stored: StoredTrip | None = None
        if trip_id is not None:
            async with sessions() as session:
                await append_message(session, trip_id, "traveller", message.content, [], message.id)
                saved = await reply_to(session, trip_id, message.id)
                stored = await load_trip(session, trip_id)
                await session.commit()
            overtaken = saved is None and not await _is_latest(sessions, trip_id, message.id)
            if overtaken:
                # A retried message that a newer one has overtaken: answering it now would put an
                # out-of-order reply after the newer one, and its older turn could undo the newer
                # brief or open choice. Nothing runs and nothing is saved (Codex round 1).
                for event in reply_events(f"{run_id}-reply", OVERTAKEN_TEXT, []):
                    yield event
                yield RunFinished(thread_id=thread_id, run_id=run_id)
                return
            if saved is not None:
                # The replayed reply is the one kept earlier: it carries its original position.
                yield ReplySaved(name="reply_saved", value=ReplySavedValue(message_seq=saved.seq))
                now = trip_state(stored, _today())
                if now.place or now.name or now.month_key or now.passed_key:
                    yield TripUpdate(name="trip_update", value=now)
                # What was Live when saved is Cached now (decision 0025).
                widgets = [read_back(w, saved.created_at) for w in read_widgets(saved.widgets)]
                for event in reply_events(f"{run_id}-reply", saved.text, widgets):
                    yield event
                yield RunFinished(thread_id=thread_id, run_id=run_id)
                return

        # The conversation before this message. On a resend it is already saved: the run reads its
        # saved text (a resend with other words under the same ID can't change what was kept), and
        # only the messages before it.
        all_messages = stored.messages if stored else []
        this = next((m for m in all_messages if m.client_message_id == message.id), None)
        text = this.text if this is not None else message.content
        messages = [m for m in all_messages if this is None or m.seq < this.seq]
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

        # The trip is bound here, on the server: the web search checks against this trip only.
        today = _today()
        places = PlaceState.from_stored(
            messages,
            stored.place if stored else None,
            stored.declined_places if stored else (),
            asked_town=bool(stored and stored.open_question == "place"),
        )
        if brief.origin is None:
            places = replace(places, airports=open_airport_question(messages, today))
        facts: tuple[StoredFact, ...] = ()
        if stored is not None and stored.place is not None:
            async with sessions() as session:
                facts = tuple(
                    await load_facts(session, stored.id, stored.place.id, stored.place.country)
                )
        turn = Turn(
            text,
            history_of(messages),
            brief,
            routed=keep,
            trip_id=thread_id,
            places=places,
            today=today,
            saved=facts,
        )
        reply: Reply | None = None
        graph = team if isinstance(team, Baseline) else Supervisor(team)
        async for step in graph.run(turn):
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
                    yield TripCreated(
                        name="trip_created", value=TripCreatedValue(trip_id=thread_id)
                    )
            else:
                reply = step.value
        if reply is None:
            raise RuntimeError("the graph gave no reply")

        # One line in the trace for each fact looked up (spec 6c).
        for number, line in enumerate(reply.checked):
            sub_id = f"{run_id}-place_fact-{number}"
            yield SubagentStarted(subagent_run_id=sub_id, name="place_fact", description=line)
            yield SubagentFinished(subagent_run_id=sub_id)

        kept_seq: int | None = None
        changed: TripUpdate | None = None
        if trip_id is not None or created:
            async with sessions() as session:
                saved_now = await append_reply(
                    session,
                    thread_id,
                    message.id,
                    reply.text,
                    [w.model_dump(mode="json") for w in reply.widgets],
                )
                latest = await is_latest_traveller_message(session, thread_id, message.id)
                # Only the newest turn changes the brief and the place: a retried older message
                # gets its reply, but can't overwrite what a newer one saved (Codex round 1).
                # Any brief the turn returns is kept, an empty one too: a correction that clears
                # the last field must not leave the old value to come back (Codex round 2). An
                # empty brief removes the saved one (`reply.brief is None` means unchanged).
                if saved_now and latest and reply.brief is not None:
                    if reply.brief.has_fields:
                        await save_brief(
                            session, thread_id, reply.brief.summary(), reply.brief.origin
                        )
                    else:
                        await delete_brief(session, thread_id)
                if saved_now and latest:
                    if reply.set_place is not None:
                        await set_place(session, thread_id, reply.set_place)
                    for place_id in reply.declined:
                        await decline_place(session, thread_id, place_id)
                    # The question about a town is open for the next message only.
                    was_asked = bool(stored and stored.open_question)
                    if reply.ask_town or was_asked:
                        await set_open_question(
                            session, thread_id, "place" if reply.ask_town else None
                        )
                    now = trip_state(await load_trip(session, thread_id), today)
                    if now != trip_state(stored, today):
                        changed = TripUpdate(name="trip_update", value=now)
                # The streamed reply is the saved one only when this run saved it. If another
                # request saved a reply for this message first, the streamed reply is a different
                # one, and no position is sent (the website then offers no "Add to trip").
                if saved_now:
                    kept = await reply_to(session, thread_id, message.id)
                    kept_seq = kept.seq if kept is not None else None
                await session.commit()
        if kept_seq is not None:
            yield ReplySaved(name="reply_saved", value=ReplySavedValue(message_seq=kept_seq))
        if changed is not None:
            yield changed
        for event in reply_events(f"{run_id}-{uuid.uuid4().hex[:8]}", reply.text, reply.widgets):
            yield event
        yield RunFinished(thread_id=thread_id, run_id=run_id)
    except Exception as exc:  # every failure ends the run the same way, with no text of its own
        budget = isinstance(exc, MonthlyBudgetExhausted)
        # The reason is logged only for Layover's own agent errors: their messages are fixed
        # strings in code, never the traveller's words. Any other exception keeps its class name.
        reason = {"reason": str(exc)} if isinstance(exc, AGENT_ERRORS) else {}
        log.warning("chat_run_failed", error=type(exc).__name__, **reason)
        yield RunError(
            message=BUDGET_TEXT if budget else ERROR_TEXT,
            code="model_budget_used_up" if budget else "run_failed",
        )
