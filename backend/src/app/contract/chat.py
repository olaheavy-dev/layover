"""The streamed chat: the request body and the AG-UI events the server sends back.

Layover writes these events itself, following the AG-UI protocol (`@ag-ui/core` 1.0.5): the
field names are camelCase on the wire and the `type` strings are AG-UI's. Python code uses
snake_case; `model_dump(by_alias=True)` and `model_validate` use the wire names.

A widget travels as an `ACTIVITY_SNAPSHOT` whose `activityType` is the widget's `kind` and
whose `content` is the widget. A new trip is announced by AG-UI's `CUSTOM` event named
`trip_created`, whose `value` is `{"tripId": ...}`; a saved reply is identified by `reply_saved`,
whose `value` is `{"messageSeq": ...}` (3c: what "Add to trip" points at). A change to the trip's
place, month or name is sent as `trip_update`. For `trip_created`, `RUN_STARTED` comes first,
before Layover knows
whether the message is about travel, so its `threadId` alone can't say a trip was made (plan,
Task 11). A `not_travel` first message creates no trip and sends no `trip_created`. On
`POST /v1/trips/{trip_id}/chat` the path's `trip_id` wins: a body `threadId` that differs is a 422
problem (checked by the route).

A reply's text comes before its widgets (#182). A saved reply is one message with its text and a
list of widgets, so a reload draws the text first; the live stream sends them in that order too,
so the two read the same.

Which part is working uses `SUBAGENT_STARTED` and `SUBAGENT_FINISHED`, not `STEP_*`: they carry
the part's name and a run id that other events can point at.
"""

from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)
from pydantic.alias_generators import to_camel

from app.contract.place import TripPlace
from app.contract.widgets import WIDGET_KINDS, Widget

MAX_MESSAGE_LENGTH = 4000

# A literal of every widget kind, so the exported schema lists them.
WidgetKind = Literal[*WIDGET_KINDS]  # type: ignore[valid-type]


def _wire_schema(schema: dict[str, Any]) -> None:
    """Shape the exported schema like AG-UI's: optional means absent (never null), and the
    `type` tag is required."""
    required: list[str] = schema.setdefault("required", [])
    for name, prop in schema.get("properties", {}).items():
        options = prop.get("anyOf")
        if options and any(o == {"type": "null"} for o in options):
            kept = [o for o in options if o != {"type": "null"}]
            del prop["anyOf"]
            prop.update(kept[0] if len(kept) == 1 else {"anyOf": kept})
            if prop.get("default", 0) is None:
                del prop["default"]
        if name == "type" and name not in required:
            required.insert(0, name)
    if not required:
        del schema["required"]


class _Wire(BaseModel):
    """Base for everything here: strict, frozen, camelCase on the wire.

    An optional field that is not set is left out when dumped, never written as `null`:
    AG-UI's schemas reject `null` for optional fields.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        alias_generator=to_camel,
        populate_by_name=True,
        json_schema_extra=_wire_schema,
    )

    @model_serializer(mode="wrap")
    def _drop_none(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        return {key: value for key, value in data.items() if value is not None}


class UserMessage(_Wire):
    id: Annotated[str, Field(min_length=1, max_length=200)]  # the database column's size
    # No NUL (0x00): PostgreSQL text cannot hold it, so the insert would fail with a 500.
    content: Annotated[
        str, Field(min_length=1, max_length=MAX_MESSAGE_LENGTH, pattern=r"^[^\x00]*$")
    ]


class ChatInput(_Wire):
    """The body of both chat routes: `POST /v1/chat` (a new trip) and
    `POST /v1/trips/{trip_id}/chat`."""

    # A trip ID (22 URL-safe characters); absent on the first message of a new trip.
    thread_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{22}$")] | None = None
    run_id: Annotated[str, Field(min_length=1, max_length=200)]
    message: UserMessage


class RunStarted(_Wire):
    type: Literal["RUN_STARTED"] = "RUN_STARTED"
    thread_id: str
    run_id: str


class RunFinished(_Wire):
    type: Literal["RUN_FINISHED"] = "RUN_FINISHED"
    thread_id: str
    run_id: str


class RunError(_Wire):
    type: Literal["RUN_ERROR"] = "RUN_ERROR"
    message: Annotated[str, Field(min_length=1)]  # for a person to read
    code: str | None = None  # an open string, not a fixed list


class TextMessageStart(_Wire):
    type: Literal["TEXT_MESSAGE_START"] = "TEXT_MESSAGE_START"
    message_id: str
    role: Literal["assistant"] = "assistant"


class TextMessageContent(_Wire):
    type: Literal["TEXT_MESSAGE_CONTENT"] = "TEXT_MESSAGE_CONTENT"
    message_id: str
    delta: Annotated[str, Field(min_length=1)]  # AG-UI allows "", Layover never sends it


class TextMessageEnd(_Wire):
    type: Literal["TEXT_MESSAGE_END"] = "TEXT_MESSAGE_END"
    message_id: str


class ActivitySnapshot(_Wire):
    """A widget: `activity_type` is the widget's kind and `content` is the widget."""

    type: Literal["ACTIVITY_SNAPSHOT"] = "ACTIVITY_SNAPSHOT"
    message_id: str
    activity_type: WidgetKind
    content: Widget

    @model_validator(mode="after")
    def _kind_matches(self) -> Self:
        if self.activity_type != self.content.kind:
            raise ValueError(
                f"activity_type {self.activity_type!r} must equal the widget's kind "
                f"{self.content.kind!r}"
            )
        return self


class SubagentStarted(_Wire):
    """One part of the agent team (for example the fares part) starts work."""

    type: Literal["SUBAGENT_STARTED"] = "SUBAGENT_STARTED"
    subagent_run_id: str
    name: Annotated[str, Field(min_length=1)]
    description: str | None = None


class SubagentFinished(_Wire):
    type: Literal["SUBAGENT_FINISHED"] = "SUBAGENT_FINISHED"
    subagent_run_id: str


class TripCreatedValue(_Wire):
    trip_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{22}$")]


class TripCreated(_Wire):
    """AG-UI's `CUSTOM` event, used for one thing: a first message created a working trip."""

    type: Literal["CUSTOM"] = "CUSTOM"
    name: Literal["trip_created"]  # required on the wire, so no default
    value: TripCreatedValue


class ReplySavedValue(_Wire):
    message_seq: Annotated[int, Field(ge=1)]


class ReplySaved(_Wire):
    """AG-UI's `CUSTOM` event, used for one thing: the reply that follows is the one saved at
    `messageSeq` in the trip (a pin points at that position). It is sent only when the streamed
    reply is the saved one: a fresh reply that was kept, or a replay of the reply kept earlier
    (which carries its original position). A reply that was not kept sends none."""

    type: Literal["CUSTOM"] = "CUSTOM"
    name: Literal["reply_saved"]  # required on the wire, so no default
    value: ReplySavedValue


class TripUpdateValue(BaseModel):
    """The trip's current state after a change: its place, name, travel month and past date,
    all always present, with null for one that is not set (so a cleared month is said, not left
    out). Not a `_Wire` model, which leaves nulls out. The place keeps snake_case, as widgets
    do."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, alias_generator=to_camel, populate_by_name=True
    )

    place: TripPlace | None
    name: str | None
    month_key: str | None  # `app.brief.travel_time.month_key`
    # Set when the trip's words name a date that is past (`app.brief.travel_time.passed_key`):
    # "2026-12" when the month is over, "2026-12-12" when only the day is. Worked out when it is
    # sent, never stored. `month_key` is null then.
    passed_key: str | None


class TripUpdate(_Wire):
    """AG-UI's `CUSTOM` event, used for one thing: the trip's place, travel month or name
    changed."""

    type: Literal["CUSTOM"] = "CUSTOM"
    name: Literal["trip_update"]  # required on the wire, so no default
    value: TripUpdateValue


# All are `CUSTOM` events, told apart by their `name`.
CustomEvent = Annotated[TripCreated | ReplySaved | TripUpdate, Field(discriminator="name")]

ChatEvent = Annotated[
    RunStarted
    | RunFinished
    | RunError
    | TextMessageStart
    | TextMessageContent
    | TextMessageEnd
    | ActivitySnapshot
    | SubagentStarted
    | SubagentFinished
    | CustomEvent,
    Field(discriminator="type"),
]

__all__ = [
    "MAX_MESSAGE_LENGTH",
    "ActivitySnapshot",
    "ChatEvent",
    "ChatInput",
    "ReplySaved",
    "ReplySavedValue",
    "RunError",
    "RunFinished",
    "RunStarted",
    "SubagentFinished",
    "SubagentStarted",
    "TextMessageContent",
    "TextMessageEnd",
    "TextMessageStart",
    "TripCreated",
    "TripCreatedValue",
    "TripUpdate",
    "TripUpdateValue",
    "UserMessage",
]
