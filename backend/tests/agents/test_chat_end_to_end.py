"""One first message through the real route, the supervisor, the classifier and the brief agent,
on recorded model answers (build plan 2, Task 11)."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from pydantic import TypeAdapter

from app.contract.chat import ChatEvent
from app.settings import Settings

pytestmark = pytest.mark.anyio

EVENTS: TypeAdapter[ChatEvent] = TypeAdapter(ChatEvent)


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"chat_replies": "agents"})


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_trip_request_starts_a_trip_and_asks_what_is_missing(
    db_client: httpx.AsyncClient,
) -> None:
    """The §5a plan_trip example gives everything but the nights, so the brief asks for them.
    Working: "about £800" is 80,000 pence (parse_budget). Source: the traveller's words."""
    body: dict[str, Any] = {
        "runId": "run-1",
        "message": {
            "id": "m-1",
            "content": "Somewhere warm in May, about £800 for two, from Manchester",
        },
    }
    response = await db_client.post("/v1/chat", json=body)
    frames = [f for f in response.text.split("\n\n") if f]
    events = [EVENTS.validate_json(f.removeprefix("data: ")) for f in frames]
    assert events[-1].type == "RUN_FINISHED", events[-1]
    [created] = [e for e in events if e.type == "CUSTOM" and e.name == "trip_created"]
    trip = (await db_client.get(f"/v1/trips/{created.value.trip_id}")).json()
    assert trip["departure"]["codes"] == ["MAN"]
    assert trip["brief"]["budget"] == {"amount_minor": 80_000, "currency": "GBP"}
    assert trip["brief"]["adults"] == 2
    assert trip["messages"][1]["text"] == "How many nights would you like to stay?"
