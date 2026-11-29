"""The streamed chat: the request body and the AG-UI events the server sends back.

Layover writes these events itself, following the AG-UI protocol (`@ag-ui/core` 1.0.5): the
field names are camelCase on the wire and the `type` strings are AG-UI's. Python code uses
snake_case; `model_dump(by_alias=True)` and `model_validate` use the wire names.

A widget travels as an `ACTIVITY_SNAPSHOT` whose `activityType` is the widget's `kind` and
whose `content` is the widget. A new trip is announced by the first `RUN_STARTED`, whose
`threadId` is the new trip's id (no custom event). On `POST /v1/trips/{trip_id}/chat` the
path's `trip_id` wins: a body `threadId` that differs is a 422 problem (checked by the route).

Which part is working uses `SUBAGENT_STARTED` and `SUBAGENT_FINISHED`, not `STEP_*`: they carry
the part's name and a run id that other events can point at.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from app.contract.widgets import WIDGET_KINDS, Widget

MAX_MESSAGE_LENGTH = 4000

# A literal of every widget kind, so the exported schema lists them.
WidgetKind = Literal[*WIDGET_KINDS]  # type: ignore[valid-type]


class _Wire(BaseModel):
    """Base for everything here: strict, frozen, camelCase on the wire."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, alias_generator=to_camel, populate_by_name=True
    )


class UserMessage(_Wire):
    id: Annotated[str, Field(min_length=1)]
    content: Annotated[str, Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)]


class ChatInput(_Wire):
    """The body of `POST /v1/trips/{trip_id}/chat`."""

    thread_id: str | None = None  # absent on the first message of a new trip
    run_id: Annotated[str, Field(min_length=1)]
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


ChatEvent = Annotated[
    RunStarted
    | RunFinished
    | RunError
    | TextMessageStart
    | TextMessageContent
    | TextMessageEnd
    | ActivitySnapshot
    | SubagentStarted
    | SubagentFinished,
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
    "UserMessage",
]
