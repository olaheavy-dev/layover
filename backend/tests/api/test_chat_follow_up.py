"""A question that names no place, after Layover asked for the month (#434).

The real chat, agents and research tool, with the models' choices scripted and the made-up facts
of `app.facts.scripted`. Today is 22 Dec 2026, so "August" is August 2027.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from fastapi import FastAPI

from app.api import trips as trips_api
from app.chat import run as chat_run
from app.contract.chat import ChatEvent, UserMessage
from app.llm.maf import scripted
from app.settings import Settings

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 22)


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"chat_replies": "scripted"})


@pytest.fixture(autouse=True)
def today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_run, "_today", lambda: TODAY)
    monkeypatch.setattr(trips_api, "_today", lambda: TODAY)


def classified(intent: str, *places: str) -> dict[str, Any]:
    return {
        "intent": intent,
        "confident": True,
        "clarifying_question": None,
        "search_places": [{"name": name, "country": None} for name in places],
        "search_topic": None,
    }


def looks(kind: str, month: int | None = None) -> dict[str, Any]:
    arguments: dict[str, Any] = {"kind": kind} | ({"month": month} if month else {})
    return {
        "show": [kind],
        "about": "facts",
        "tool_calls": [{"name": "place_fact", "arguments": arguments}],
    }


PLAN = "A holiday in Lisbon"
ABOUT = "What's Porto like?"
WEATHER = "What's the weather in Porto?"
AUGUST = "In August"
SCRIPT: dict[str, dict[str, Any]] = {
    "classifier": {
        PLAN: classified("plan_trip", "Lisbon"),
        ABOUT: classified("destination_facts", "Porto"),
        WEATHER: classified("destination_facts", "Porto"),
        AUGUST: classified("destination_facts"),
    },
    "brief": {
        PLAN: {
            **dict.fromkeys(
                ("origin_text", "when", "nights", "adults", "children", "budget_text", "feel")
            ),
            "confirms": False,
        }
    },
    "research": {
        ABOUT: looks("place_intro"),
        WEATHER: looks("climate_chart"),
        AUGUST: looks("climate_chart", 8),
    },
}


@pytest.mark.parametrize(
    "before",
    [[PLAN, "Yes, use Lisbon"], [], [ABOUT, "Not yet"]],
    ids=["trip-about-lisbon", "no-trip-place", "after-not-yet-to-porto"],
)
@pytest.mark.usefixtures("db_client")
async def test_the_month_given_next_is_about_the_place_asked_about(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch, before: list[str]
) -> None:
    monkeypatch.setattr(scripted, "load_script", lambda: SCRIPT)
    trip_id: str | None = None

    async def say(text: str) -> list[ChatEvent]:
        nonlocal trip_id
        message = UserMessage(id=f"m-{len(sent)}", content=text)
        sent.append(text)
        stream: AsyncIterator[ChatEvent] = chat_run.run_chat(
            app.state.sessionmaker, app.state.team, trip_id, message, f"run-{len(sent)}"
        )
        events = [event async for event in stream]
        assert events[-1].type == "RUN_FINISHED", events[-1]
        trip_id = trip_id or events[0].thread_id  # type: ignore[union-attr]
        return events

    sent: list[str] = []
    for text in before:
        await say(text)
    asked = await say(WEATHER)
    [needed] = [w for w in cards(asked) if w.kind == "not_known"]
    assert needed.about is not None

    answered = await say(AUGUST)

    [chart] = [w for w in cards(answered) if w.kind == "climate_chart"]
    assert (chart.place, chart.highlight_month) == ("Porto", 8)


def cards(events: list[ChatEvent]) -> list[Any]:
    return [event.content for event in events if event.type == "ACTIVITY_SNAPSHOT"]
