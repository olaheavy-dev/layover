"""The streamed chat: the request body and the AG-UI events the server sends back.

Layover writes these events itself, following the AG-UI protocol (`@ag-ui/core` 1.0.5): the
field names are camelCase on the wire and the `type` strings are AG-UI's. Python code uses
snake_case; `model_dump(by_alias=True)` and `model_validate` use the wire names.

A widget travels as an `ACTIVITY_SNAPSHOT` whose `activityType` is the widget's `kind` and
whose `content` is the widget. A reply's text comes before its widgets (#182): a saved reply is one
message with its text and a list of widgets, so a reload draws the text first, and a live stream
sends them in that order too, so the two read the same. A new trip is announced by AG-UI's
`CUSTOM` event named `trip_created`, whose `value` is `{"tripId": ...}`: `RUN_STARTED` comes first, before Layover knows
whether the message is about travel, so its `threadId` alone can't say a trip was made (plan,
Task 11). A `not_travel` first message creates no trip and sends no `trip_created`. On
`POST /v1/trips/{trip_id}/chat` the path's `trip_id` wins: a body `threadId` that differs is a 422
problem (checked by the route).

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
    | TripCreated,
    Field(discriminator="type"),
]

__all__ = [
    "MAX_MESSAGE_LENGTH",
    "ActivitySnapshot",
    "ChatEvent",
    "ChatInput",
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
    "UserMessage",
]
