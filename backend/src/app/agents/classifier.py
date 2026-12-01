"""The intent classifier: one structured-output call that sorts a message into one of six intents.

The model answers in `ClassifierReply`, a loose shape, and tested code turns it into the contract's
`IntentResult` (app/contract/intent.py): a confident reply must name an intent, and an unsure one
names none and asks one question (`INTENT-06`). Anything else is a `ClassifierError`, as is an
answer that does not parse (the gateway's `SchemaMismatch`); the chat run turns it into a
`RUN_ERROR` (Task 11). The model comes from `CLASSIFIER_MODEL`, through the gateway only.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.agents.models import ANONYMOUS, AgentModels
from app.contract.intent import Intent, IntentResult
from app.llm.core.errors import SchemaMismatch
from app.llm.maf.prompts import load_prompt

# How many earlier turns the classifier sees, and how much of each: enough to know what Layover
# last asked, without sending the whole conversation every time.
HISTORY_TURNS = 6
TURN_CHARS = 500
FEATURE = "classify"


@dataclass(frozen=True)
class TurnSummary:
    """One earlier turn of the conversation, as the classifier sees it."""

    role: Literal["traveller", "layover"]
    text: str


class ClassifierReply(BaseModel):
    """What the model writes. Checked by `to_result`, never trusted as it is."""

    model_config = ConfigDict(extra="forbid")

    intent: Intent | None
    confident: bool
    clarifying_question: str | None


class ClassifierError(Exception):
    """The model's answer can't be used: it did not parse, or broke the intent result's rules."""


def to_result(reply: ClassifierReply) -> IntentResult:
    """The contract's result, or ClassifierError. A confident reply keeps no question; an unsure
    one drops any intent it named (that would be a guess) and must ask."""
    try:
        if reply.confident:
            return IntentResult(intent=reply.intent, confident=True)
        return IntentResult(
            intent=None, confident=False, clarifying_question=reply.clarifying_question
        )
    except ValidationError as exc:
        raise ClassifierError(type(exc).__name__) from None


def conversation(text: str, history: Sequence[TurnSummary]) -> str:
    """The text the model reads: the last few turns, then the message to sort."""
    lines = ["Earlier turns, oldest first:"] if history else []
    for turn in history[-HISTORY_TURNS:]:
        speaker = "Traveller" if turn.role == "traveller" else "Layover"
        lines.append(f"{speaker}: {turn.text[:TURN_CHARS]}")
    lines.append(f"Latest message from the traveller: {text}")
    return "\n".join(lines)


async def classify(
    text: str, history: Sequence[TurnSummary], *, models: AgentModels
) -> IntentResult:
    gateway = await models.gateway("classifier")
    prompt = load_prompt("classifier")
    agent = gateway.agent(instructions=prompt.text, name="classifier")
    try:
        with gateway.call_options(ANONYMOUS, FEATURE, prompt):
            response = await agent.run(
                conversation(text, history), options={"response_format": ClassifierReply}
            )
        reply = response.value
    except SchemaMismatch:
        raise ClassifierError("SchemaMismatch") from None
    if not isinstance(reply, ClassifierReply):
        raise ClassifierError("no structured answer")
    return to_result(reply)
