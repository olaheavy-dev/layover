"""The intent classifier (build plan 2, Task 9) on recorded model answers.

`INTENT-01`: every example message in the journey design's §5a table
(docs/superpowers/specs/2026-11-19-layover-journey-design.md) gets the intent it is listed under.
The §5a row for `unsupported_travel` has no example message, so the test uses one travel question
that none of the other intents covers. `INTENT-04` (part): an investment question is `not_travel`.
`INTENT-06`: an unclear message names no intent and asks one question.
"""

from __future__ import annotations

import pytest

from app.agents.classifier import (
    ClassifierError,
    ClassifierReply,
    TurnSummary,
    classify,
    conversation,
    to_result,
)
from app.agents.models import AgentModels
from app.contract.intent import Intent

pytestmark = pytest.mark.anyio

SECTION_5A: list[tuple[str, Intent]] = [
    ("Somewhere warm in May, about £800 for two, from Manchester", "plan_trip"),
    ("Do I need a visa for Turkey?", "destination_facts"),
    ("What's Lisbon like in October?", "destination_facts"),
    ("How much is £500 in euros?", "destination_facts"),
    ("Three days in Porto", "itinerary"),
    ("Cheapest flights from Bristol to anywhere in March", "fares_and_transport"),
    ("How do I get to Gatwick?", "fares_and_transport"),
    ("Do I need travel insurance for a weekend in Rome?", "unsupported_travel"),
]


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
@pytest.mark.parametrize(("text", "intent"), SECTION_5A, ids=[i for _, i in SECTION_5A])
async def test_section_5a_examples_get_their_intent(
    text: str, intent: Intent, models: AgentModels
) -> None:
    """INTENT-01."""
    result = await classify(text, [], models=models)
    assert result.confident
    assert result.intent == intent


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_investment_question_is_not_travel(models: AgentModels) -> None:
    """INTENT-04 (part): declined later without a web search; here it is sorted as not_travel."""
    result = await classify("Should I buy shares?", [], models=models)
    assert result.intent == "not_travel"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_answer_to_the_brief_follows_the_conversation(models: AgentModels) -> None:
    """A bare town name answers Layover's last question, so it stays plan_trip."""
    history = [
        TurnSummary("traveller", "I'd like a beach holiday in June"),
        TurnSummary("layover", "Which UK airport would you fly from?"),
    ]
    result = await classify("Bristol", history, models=models)
    assert result.intent == "plan_trip"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_unclear_message_asks_one_question(models: AgentModels) -> None:
    """INTENT-06: no intent is guessed, and there is a question to ask."""
    result = await classify("Lisbon or Porto?", [], models=models)
    assert not result.confident
    assert result.intent is None
    assert result.clarifying_question
    assert result.clarifying_question.strip()


def test_an_unsure_reply_without_a_question_is_an_error() -> None:
    with pytest.raises(ClassifierError):
        to_result(ClassifierReply(intent=None, confident=False, clarifying_question=None))


def test_a_confident_reply_without_an_intent_is_an_error() -> None:
    with pytest.raises(ClassifierError):
        to_result(ClassifierReply(intent=None, confident=True, clarifying_question=None))


def test_an_unsure_reply_never_keeps_a_guessed_intent() -> None:
    result = to_result(
        ClassifierReply(intent="itinerary", confident=False, clarifying_question="Which one?")
    )
    assert result.intent is None
    assert result.clarifying_question == "Which one?"


def test_the_conversation_keeps_only_the_last_turns() -> None:
    history = [TurnSummary("traveller", f"turn {n}") for n in range(10)]
    text = conversation("now", history)
    assert "turn 3" not in text
    assert "turn 4" in text
    assert "turn 9" in text
    assert text.endswith("Latest message from the traveller: now")
