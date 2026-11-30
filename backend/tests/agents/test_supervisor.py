"""The supervisor's graph with a scripted team: no model (build plan 2, Task 11).

The classifier and the brief agent's reading are replaced by fixed answers, so these tests check
the routing and the replies, not the model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest

from app.agents.classifier import TurnSummary
from app.agents.supervisor import (
    DECLINE_TEXT,
    Reply,
    Route,
    Supervisor,
    Team,
    Turn,
)
from app.brief.state import BriefState, Extracted
from app.contract.intent import Intent, IntentResult
from app.contract.widgets.not_known import NotKnown
from app.tools.airports import Choose, find_departure

pytestmark = pytest.mark.anyio


@dataclass
class Script:
    """A team that answers from a script and remembers what it was asked."""

    result: IntentResult
    extracted: Extracted = field(default_factory=Extracted)
    classified: list[str] = field(default_factory=list)
    extracts: list[str] = field(default_factory=list)

    def team(self) -> Team:
        async def classify(text: str, history: Sequence[TurnSummary]) -> IntentResult:
            self.classified.append(text)
            return self.result

        async def extract(text: str, state: BriefState, last: str | None) -> Extracted:
            self.extracts.append(text)
            return self.extracted

        return Team(classify=classify, extract=extract)


def sure(intent: Intent) -> IntentResult:
    return IntentResult(intent=intent, confident=True)


async def run(
    script: Script, text: str, brief: BriefState | None = None
) -> tuple[Reply, list[str], list[Route]]:
    routes: list[Route] = []

    async def routed(route: Route) -> None:
        routes.append(route)

    steps: list[str] = []
    reply: Reply | None = None
    async for event in Supervisor(script.team()).run(
        Turn(text, [], brief or BriefState(), routed=routed)
    ):
        if event.kind == "started":
            steps.append(event.step_id)
        elif event.kind == "output":
            reply = event.value
    assert reply is not None
    return reply, steps, routes


async def test_not_travel_is_declined_without_a_tool() -> None:
    """INTENT-02 and INTENT-04: a polite decline, and the brief agent (a tool user) never runs."""
    script = Script(sure("not_travel"))
    reply, steps, routes = await run(script, "Should I buy shares?")
    assert reply.text == DECLINE_TEXT
    assert steps == ["classify", "decline"]
    assert routes == ["decline"]
    assert script.extracts == []


@pytest.mark.parametrize(
    "intent", ["destination_facts", "itinerary", "fares_and_transport", "unsupported_travel"]
)
async def test_later_routes_say_not_yet_with_not_known(intent: Intent) -> None:
    """Owner, 29 Nov 2026: "Honest 'not yet'". WIDGET-16: what is missing, why, and instead."""
    reply, steps, _ = await run(Script(sure(intent)), "a question")
    assert steps == ["classify", "not_yet"]
    [widget] = reply.widgets
    assert isinstance(widget, NotKnown)
    assert widget.missing
    assert widget.reason
    assert widget.instead


async def test_unsure_message_asks_one_question_and_runs_no_tool() -> None:
    """INTENT-06."""
    script = Script(IntentResult(intent=None, confident=False, clarifying_question="Which one?"))
    reply, steps, _ = await run(script, "Lisbon or Porto?")
    assert reply.text == "Which one?"
    assert reply.widgets == []
    assert steps == ["classify", "clarify"]
    assert script.extracts == []


async def test_plan_trip_starts_the_brief() -> None:
    script = Script(sure("plan_trip"), Extracted(when="May"))
    reply, steps, routes = await run(script, "A trip in May")
    assert steps == ["classify", "brief"]
    assert routes == ["brief"]
    assert reply.brief is not None
    assert reply.brief.when == "May"
    assert reply.text == "Which UK airport would you fly from?"


async def test_a_typed_pick_skips_the_models() -> None:
    """BRIEF-04: "Gatwick" answers the "which one?" question with no model call."""
    london = find_departure("London")
    assert isinstance(london, Choose)
    script = Script(sure("not_travel"))
    pending = BriefState(pending_choices=tuple(london.options))
    reply, steps, _ = await run(script, "Gatwick", pending)
    assert script.classified == []
    assert script.extracts == []
    assert steps == ["classify", "brief"]
    assert reply.brief is not None
    assert reply.brief.origin is not None
    assert reply.brief.origin.codes == ["LGW"]


async def test_confirm_on_a_waiting_summary_skips_the_models() -> None:
    man = find_departure("MAN")
    from app.contract.common import MoneyValue
    from app.tools.airports import Found

    assert isinstance(man, Found)
    waiting = BriefState(
        origin=man.departure,
        when="May",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm",
        brief_state="waiting",
    )
    script = Script(sure("not_travel"))
    reply, _, _ = await run(script, "Confirm", waiting)
    assert script.classified == []
    assert reply.brief is not None
    assert reply.brief.brief_state == "confirmed"


async def test_a_failing_step_raises_from_the_run() -> None:
    async def classify(text: str, history: Sequence[TurnSummary]) -> IntentResult:
        raise RuntimeError("model down")

    async def extract(text: str, state: BriefState, last: str | None) -> Extracted:
        raise AssertionError("never called")

    with pytest.raises(RuntimeError):
        async for _ in Supervisor(Team(classify, extract)).run(Turn("hi", [], BriefState())):
            pass
