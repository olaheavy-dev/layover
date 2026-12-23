"""The research agent (build step 3, spec 6c): answers one question about one place with the same
fact sources as the trip's panel.

Code chooses the place and binds it to Layover's MCP server, the model picks which facts to get
and writes a sentence or two, and code checks every figure in those words against the cards
(`figure_check`). Words that fail the check are dropped and the cards are shown with a fixed line.
Entry and safety questions get one fixed answer and the official link, never the model's words.
Nothing here changes the trip. The traveller's words go to the model and nowhere else.

The wording is listed in the PR for the owner's copy review.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from typing import Literal

import structlog
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict, HttpUrl

from app.agents.classifier import TurnSummary, conversation
from app.agents.figure_check import unsupported
from app.agents.models import ANONYMOUS, AgentModels
from app.agents.place_steps import Reply
from app.brief.travel_time import TravelTime
from app.chat.offer import month_text
from app.contract.facts import FactKind
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.facts.asking import PlaceBinding, bind_place
from app.llm.core.errors import SchemaMismatch
from app.llm.maf.mcp import mcp_tools
from app.llm.maf.prompts import load_prompt
from app.trips.store import StoredFact

log = structlog.get_logger()

FEATURE = "research"

FIXED_TEXT = "Here is what Layover's sources show."
NOT_KNOWN_TEXT = "Layover doesn't know that."
ADVICE_TEXT = "Layover can't answer that yet."
NEEDS_MONTH_TEXT = "Tell Layover when you would go to see the weather, daylight and holidays."
NEEDS_TOWN_TEXT = (
    "Weather, sea, daylight and the time difference need a town. Ask about a town in {name}."
)
ASK_ABOUT_INSTEAD = "Ask about the weather, money, public holidays or the time difference"

# Questions that never reach the model: they get the fixed answer (spec 6c.5).
_ADVICE = re.compile(
    r"\b(?:visas?|passports?|vaccin\w*|jabs?|malaria|(?:un)?safe(?:r|st|ty|ly)?|danger\w*"
    r"|crimes?|terroris\w*|entry (?:requirements?|rules?)|travel advice)\b",
    re.IGNORECASE,
)


class ResearchReply(BaseModel):
    """The model's structured answer."""

    model_config = ConfigDict(extra="forbid")

    sentences: str
    show: list[FactKind]
    about: Literal["facts", "entry_or_safety", "other"]


class ResearchError(Exception):
    """The research agent gave no usable answer. The message is fixed wording from code."""


def asks_advice(question: str) -> bool:
    return _ADVICE.search(question) is not None


def _not_known(missing: str, reason: str, instead: str, link: str | None = None) -> NotKnown:
    return NotKnown(
        kind="not_known",
        state="not_known",
        sources=[],
        missing=missing,
        reason=reason,
        instead=instead,
        link=None if link is None else HttpUrl(link),
    )


def advice_reply() -> Reply:
    widget = _not_known(
        "Entry and safety advice",
        "Layover can't answer that yet",
        "Read the official travel advice",
        TRAVEL_ADVICE,
    )
    return Reply(ADVICE_TEXT, [widget])


def nothing_found() -> Reply:
    widget = _not_known(
        "An answer to that question", "Layover's sources don't give it", ASK_ABOUT_INSTEAD
    )
    return Reply(NOT_KNOWN_TEXT, [widget])


def _without_cards(binding: PlaceBinding, place: TripPlace) -> Reply:
    """No card: either Layover needs a town or a month first, or it does not know."""
    if binding.needs_town:
        missing, instead = "Weather, sea, daylight and time", "Ask about a town"
        text = NEEDS_TOWN_TEXT.format(name=place.name)
    elif binding.needs_month:
        missing, instead = "A travel month", "Say a month, for example May"
        text = NEEDS_MONTH_TEXT
    else:
        return nothing_found()
    return Reply(text, [_not_known(missing, "Layover needs more to look it up", instead)])


def compose(answer: ResearchReply, binding: PlaceBinding, place: TripPlace) -> Reply:
    """The reply from the model's answer and the cards its calls found. The model's words are
    never shown without a card to check them against."""
    if answer.about == "entry_or_safety":
        return advice_reply()
    if answer.about == "other":
        return nothing_found()
    if not binding.cards:
        return _without_cards(binding, place)
    cards: list[Widget] = [
        binding.cards[kind] for kind in dict.fromkeys(answer.show) if kind in binding.cards
    ] or list(binding.cards.values())
    text = answer.sentences.strip()
    if text and unsupported(text, cards, names=(place.name, place.country)):
        log.info("research_words_dropped")  # never the words
        cards, text = list(binding.cards.values()), ""
    note = ""
    if binding.needs_town:
        note = NEEDS_TOWN_TEXT.format(name=place.name)
    elif binding.needs_month:
        note = NEEDS_MONTH_TEXT
    return Reply(f"{text or FIXED_TEXT} {note}".strip(), cards)


def question_message(
    question: str, place: TripPlace, when: TravelTime | None, history: Sequence[TurnSummary]
) -> str:
    """What the model reads: the place, the travel month and the conversation, which ends with
    the traveller's latest message."""
    return "\n".join(
        [
            f"Place: {place.name}, {place.country} ({place.kind})",
            f"Trip's travel month: {month_text(when) if when else 'not set'}",
            conversation(question, history),
        ]
    )


async def research(
    question: str,
    place: TripPlace,
    when: TravelTime | None,
    *,
    models: AgentModels,
    server: MCPServer,
    on_tool: Callable[[FactKind], None],
    saved: Sequence[StoredFact] = (),
    history: Sequence[TurnSummary] = (),
    today: date | None = None,
) -> Reply:
    """Answer `question` about `place`. `saved` is the trip's facts, only when `place` is the
    trip's place."""
    if asks_advice(question):
        return advice_reply()
    gateway = await models.gateway("research")
    prompt = load_prompt("research")
    binding = PlaceBinding(
        place=place,
        when=when,
        today=today or datetime.now(UTC).date(),
        saved=saved,
        question=question,
    )
    try:
        # Bound before the client connects: the server's tasks keep what is bound then.
        with bind_place(binding):
            async with mcp_tools(server, allowed=["place_fact"]) as facts:
                agent = gateway.agent([facts], instructions=prompt.text, name="research")
                with gateway.call_options(ANONYMOUS, FEATURE, prompt):
                    response = await agent.run(
                        question_message(question, place, when, history),
                        options={"response_format": ResearchReply},
                    )
        answer = response.value
    except SchemaMismatch:
        raise ResearchError("SchemaMismatch") from None
    if not isinstance(answer, ResearchReply):
        raise ResearchError("no structured answer")
    for kind in binding.asked:
        on_tool(kind)
    return compose(answer, binding, place)
