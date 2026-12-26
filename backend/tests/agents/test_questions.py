"""A summary waiting for a "yes" stops waiting once Layover's latest reply asks something else
(round 1 of the gate's review, finding 5): one shared step, for the team and the baseline."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.agents.baseline import Baseline
from app.agents.place_steps import Reply
from app.agents.supervisor import Supervisor, Turn
from app.chat.offer import PlaceState
from app.tools.place_match import about_place, places
from tests.agents.test_baseline import answer_of
from tests.agents.test_supervisor import Script, sure, waiting_brief

pytestmark = pytest.mark.anyio

# Every question Layover asks in words, filled in by hand.
QUESTIONS = [
    "Which place do you mean?",
    "Which year do you mean? Say the month and year together, for example May 2028.",
    "Layover can only look up months to come. Say the month and year together, for example "
    "May 2028.",
    "Tell Layover when you would go to see the weather, daylight and holidays.",
    "Weather, sea, daylight and the time difference need a town. Ask about a town in Spain.",
    "Layover has many places called Springfield. Say the name and the country together.",
    "Ask about one place at a time.",
    "Ask about one place at a time, and Layover will search for it.",
    "Which country is Valencia in? Tell Layover, and it will search for it.",
    "Do you want to plan a trip to Rome, or ask a question about it?",
    "What would you like Layover to help with?",
    # After other words in the same reply.
    "Layover has no exchange rate for Lisbon. Which year do you mean? Say the month and year "
    "together, for example May 2028.",
]


@pytest.mark.parametrize("question", QUESTIONS)
async def test_a_question_from_the_team_stops_the_summary_waiting(question: str) -> None:
    async def research(*_: object) -> Reply:
        return Reply(question)

    team = replace(Script(sure("destination_facts")).team(), research=research)
    lisbon = next(p for p in places() if (p.name, p.country) == ("Lisbon", "Portugal"))
    state = PlaceState(current=about_place(lisbon))
    turn = Turn("And Lisbon?", [], waiting_brief(), places=state)
    [reply] = [e.value async for e in Supervisor(team).run(turn) if e.kind == "output"]
    assert reply.brief is not None
    assert reply.brief.brief_state == "editing"


@pytest.mark.parametrize("question", QUESTIONS)
async def test_a_question_from_the_baseline_stops_the_summary_waiting(
    question: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def decide(*_: object) -> object:
        return answer_of("decline")

    monkeypatch.setattr(Baseline, "_decide", decide)
    monkeypatch.setattr(Baseline, "_reply", staticmethod(lambda *_: Reply(question)))
    baseline = Baseline.on(None, server=None, advise=None)  # type: ignore[arg-type]
    turn = Turn("And Lisbon?", [], waiting_brief())
    [reply] = [e.value async for e in baseline.run(turn) if e.kind == "output"]
    assert reply.brief is not None
    assert reply.brief.brief_state == "editing"


async def test_a_reply_that_asks_nothing_leaves_the_summary_waiting() -> None:
    team = Script(sure("not_travel")).team()
    turn = Turn("Write me a poem", [], waiting_brief())
    [reply] = [e.value async for e in Supervisor(team).run(turn) if e.kind == "output"]
    assert reply.brief is None
