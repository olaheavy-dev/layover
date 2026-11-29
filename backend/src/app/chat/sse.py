"""Server-sent events: each chat event is one `data: <json>` frame, then a blank line.

The JSON uses the wire names (camelCase, `type` tags) of `app.contract.chat`, and leaves out
fields that are not set, as AG-UI's schemas require.
"""

from __future__ import annotations

from pydantic import TypeAdapter

from app.contract.chat import ChatEvent

_EVENTS: TypeAdapter[ChatEvent] = TypeAdapter(ChatEvent)

MEDIA_TYPE = "text/event-stream"


def encode_event(event: ChatEvent) -> bytes:
    """One event as an SSE frame."""
    return b"data: " + _EVENTS.dump_json(event, by_alias=True) + b"\n\n"
