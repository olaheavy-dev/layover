"""The intent classifier: one structured-output call that sorts a message into one of six intents.

The model answers in `ClassifierReply`, a loose shape, and tested code turns it into the contract's
`IntentResult` (app/contract/intent.py): a confident reply must name an intent, and an unsure one
names none and asks one question (`INTENT-06`). The model's question is never shown: Layover
writes its own (app/agents/clarify.py). Anything else is a `ClassifierError`, as is an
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
from app.tools.search_query import PlaceAsk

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
    # The places the message names (for a planning or place question, and for a web search) and
    # the web search's topic. Never used as written: both are checked against Layover's lists.
    search_places: list[PlaceAsk] = []
    search_topic: str | None = None


@dataclass(frozen=True)
class Classified:
    """The intent result, the places the model read (for the intents that use one, and for an
    unsure result) and, for `unsupported_travel` only, the topic."""

    result: IntentResult
    places: tuple[PlaceAsk, ...] = ()
    topic: str | None = None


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


# The intents whose places are kept: a web search, and the trip's place (step 3, spec 6a.1).
_PLACE_INTENTS = frozenset({"plan_trip", "itinerary", "destination_facts", "unsupported_travel"})


def to_classified(reply: ClassifierReply) -> Classified:
    """`to_result`, plus the places for the intents that use them and for an unsure result
    (Layover names them in its own question), and the search topic only for
    `unsupported_travel`."""
    result = to_result(reply)
    if result.intent is not None and result.intent not in _PLACE_INTENTS:
        return Classified(result)
    topic = reply.search_topic if result.intent == "unsupported_travel" else None
    return Classified(result, tuple(reply.search_places), topic)


def conversation(text: str, history: Sequence[TurnSummary]) -> str:
    """The text the model reads: the last few turns, then the message to sort."""
    lines = ["Earlier turns, oldest first:"] if history else []
    for turn in history[-HISTORY_TURNS:]:
        speaker = "Traveller" if turn.role == "traveller" else "Layover"
        lines.append(f"{speaker}: {turn.text[:TURN_CHARS]}")
    lines.append(f"Latest message from the traveller: {text}")
    return "\n".join(lines)


async def classify(text: str, history: Sequence[TurnSummary], *, models: AgentModels) -> Classified:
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
    return to_classified(reply)
