"""Every step 3 traveller script, driven through `run_chat` with scripted models, and scored by
its case's check. No model and no outside service is called: the facts are the made-up fixtures
of `app.facts.scripted`, and the models' choices are written below.

This proves the scripts, the chat and the checks fit together. It does not show that a real model
makes these choices; the step 3 run does that.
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
from app.evals.cases import REPO_ROOT
from app.evals.checks import RunRecord
from app.evals.checks.place import STEP_3_CHECKS
from app.evals.travellers import load_traveller
from app.evals.trips import drive_script
from app.llm.maf import scripted
from app.settings import Settings
from app.trips.store import load_trip

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 22)
TRAVELLERS = REPO_ROOT / "evals" / "travellers"


def asked(*places: str | tuple[str, str], intent: str = "destination_facts") -> dict[str, Any]:
    """The classifier's scripted answer."""
    named = [p if isinstance(p, tuple) else (p, None) for p in places]
    return {
        "intent": intent,
        "confident": True,
        "clarifying_question": None,
        "search_places": [{"name": name, "country": country} for name, country in named],
        "search_topic": None,
    }


def looks(*lookups: tuple[str, int | None]) -> dict[str, Any]:
    """The research agent's scripted answer: one `place_fact` call each, then all shown."""
    calls = [
        {
            "name": "place_fact",
            "arguments": {"kind": kind} | ({"month": month} if month else {}),
        }
        for kind, month in lookups
    ]
    return {"show": [kind for kind, _ in lookups], "about": "facts", "tool_calls": calls}


def plans(when: str | None = None) -> dict[str, Any]:
    """The brief agent's scripted answer."""
    fields = ("origin_text", "when", "nights", "adults", "children", "budget_text", "feel")
    return {**dict.fromkeys(fields), "when": when, "confirms": False}


# Per script: the classifier's, the brief agent's and the research agent's answers, by message.
# A message answered by code alone (a yes, "Not yet", a pick) has no entry.
Models = dict[str, dict[str, Any]]


def one(text: str, place: str | tuple[str, str], *lookups: tuple[str, int | None]) -> Models:
    return {"classifier": {text: asked(place)}, "research": {text: looks(*lookups)}}


def join(*entries: Models) -> Models:
    joined: Models = {"classifier": {}, "brief": {}, "research": {}}
    for entry in entries:
        for role, answers in entry.items():
            joined[role].update(answers)
    return joined


def planning(text: str, *places: str, when: str | None = None) -> Models:
    return {
        "classifier": {text: asked(*places, intent="plan_trip")},
        "brief": {text: plans(when)},
    }


SEA = ("sea_conditions", 8)
CASES: dict[str, tuple[str, Models]] = {
    "WIDGET-04": (
        "widget-04-weather",
        one("What's the weather in Lisbon like in May?", "Lisbon", ("climate_chart", 5)),
    ),
    "WIDGET-05": (
        "widget-05-sea",
        join(
            one("How warm is the sea in Lisbon in August?", "Lisbon", SEA),
            one("How warm is the sea in Madrid, Spain in August?", ("Madrid", "Spain"), SEA),
        ),
    ),
    "WIDGET-06": (
        "widget-06-daylight",
        one("How much daylight does Reykjavík get in December?", "Reykjavík", ("daylight", 12)),
    ),
    "WIDGET-07": (
        "widget-07-money",
        one("What money do they use in Turkey?", "Turkey", ("money", None)),
    ),
    "WIDGET-09": (
        "widget-09-introduction",
        one("What's Barcelona like?", "Barcelona", ("place_intro", None)),
    ),
    "WIDGET-17": (
        "widget-17-holidays",
        one("Are there public holidays in Spain in May?", "Spain", ("public_holidays", 5)),
    ),
    "WIDGET-18": (
        "widget-18-time-difference",
        one("What's the time difference for Tokyo?", "Tokyo", ("time_difference", None)),
    ),
    "PLACE-01": (
        "place-01-offered-not-assumed",
        one("What's Barcelona like?", "Barcelona", ("place_intro", None)),
    ),
    "PLACE-02": (
        "place-02-not-yet-kept",
        join(
            one("What's Lisbon like in May?", "Lisbon", ("climate_chart", 5)),
            one("What money do they use in Lisbon?", "Lisbon", ("money", None)),
        ),
    ),
    "PLACE-03": (
        "place-03-change-and-go-back",
        join(
            planning("A holiday in Lisbon in May", "Lisbon", when="May"),
            planning("Plan it around Porto instead", "Porto"),
            planning("Go back to Lisbon", "Lisbon"),
        ),
    ),
    "PLACE-04": (
        "place-04-which-one",
        planning("A holiday in Barcelona in May", "Barcelona", when="May"),
    ),
    "PLACE-05": (
        "place-05-figures-from-sources",
        join(
            one("How warm is Lisbon in May?", "Lisbon", ("climate_chart", 5)),
            one("How warm is the sea in Lisbon in August?", "Lisbon", SEA),
        ),
    ),
    "TRIP-04": (
        "trip-04-named-sources",
        join(
            one("What's Lisbon like in May?", "Lisbon", ("climate_chart", 5)),
            one("What money do they use in Lisbon?", "Lisbon", ("money", None)),
            one("What's the time difference for Lisbon?", "Lisbon", ("time_difference", None)),
        ),
    ),
    "INTENT-07": (
        "intent-07-side-question",
        join(
            planning("A holiday in Lisbon in May", "Lisbon", when="May"),
            one("What's Porto like?", "Porto", ("climate_chart", None)),
        ),
    ),
}


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"chat_replies": "scripted"})


@pytest.fixture(autouse=True)
def today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_run, "_today", lambda: TODAY)
    monkeypatch.setattr(trips_api, "_today", lambda: TODAY)


def test_every_step_3_case_is_driven() -> None:
    assert set(CASES) == set(STEP_3_CHECKS)


@pytest.mark.parametrize("case_id", sorted(CASES))
@pytest.mark.usefixtures("db_client")
async def test_a_step_3_script_passes_its_check(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch, case_id: str
) -> None:
    name, models = CASES[case_id]
    monkeypatch.setattr(scripted, "load_script", lambda: models)
    traveller = load_traveller(TRAVELLERS / f"{name}.json")
    sessions = app.state.sessionmaker
    team = app.state.team

    def chat(trip_id: str | None, message: UserMessage, run_id: str) -> AsyncIterator[ChatEvent]:
        return chat_run.run_chat(sessions, team, trip_id, message, run_id)

    async def load(trip_id: str) -> Any:
        async with sessions() as session:
            return await load_trip(session, trip_id)

    driven = await drive_script(chat, load, traveller)
    result = STEP_3_CHECKS[case_id](
        RunRecord(
            events=driven.events,
            trip=driven.trip,
            briefs=driven.briefs,
            sent=driven.sent,
            queries=[],
            llm_calls=[],
            expect=traveller.expect,
            expect_place=traveller.expect_place,
            error_kind=None,
        )
    )

    if case_id == "TRIP-04":
        # The made-up facts are labelled as a sample, which rightly has no row in data sources,
        # so this run shows only that all three cards arrive. The real run checks the rows.
        assert result.reason == "no row in data sources for Layover scripted sample, not real data"
        shown = {event.content.kind for event in driven.events if event.type == "ACTIVITY_SNAPSHOT"}
        assert {"climate_chart", "money", "time_difference"} <= shown
        return
    assert result.passed, f"{result.reason}: {driven.events}"
