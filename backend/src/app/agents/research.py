"""The research agent (build step 3, spec 6c): answers one question about one place with the same
fact sources as the trip's panel.

Code chooses the place and binds it to Layover's MCP server, the model picks which facts to get,
and code writes every sentence from the cards (`sentences`; register, 24 Dec 2026). No word the
model writes reaches the traveller. Entry and safety questions get one fixed answer and the
official link. Nothing here changes the trip. The traveller's words go to the model and nowhere
else.

The wording is listed in the PR for the owner's copy review.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from typing import Literal

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict, HttpUrl

from app.agents.classifier import TurnSummary, conversation
from app.agents.models import ANONYMOUS, AgentModels
from app.agents.place_steps import Reply
from app.agents.sentences import sentence
from app.brief.travel_time import TravelTime
from app.chat.offer import month_text
from app.contract.facts import FactKind
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.facts.asking import PlaceBinding, bind_place
from app.llm.core.errors import SchemaMismatch
from app.llm.maf.mcp import mcp_tools
from app.llm.maf.prompts import load_prompt
from app.trips.store import StoredFact

FEATURE = "research"

NOT_KNOWN_TEXT = "Layover doesn't know that."
ADVICE_TEXT = "Layover can't answer that yet."
NEEDS_MONTH_TEXT = "Tell Layover when you would go to see the weather, daylight and holidays."
NEEDS_YEAR_TEXT = "Which year do you mean? Say the month and year together, for example May 2028."
LOOKS_AHEAD_TEXT = (
    "Layover can only look up months to come. "
    "Say the month and year together, for example May 2028."
)
NEEDS_TOWN_TEXT = (
    "Weather, sea, daylight and the time difference need a town. Ask about a town in {name}."
)
ASK_ABOUT_INSTEAD = "Ask about the weather, money, public holidays or the time difference"
# What each card is about, for a place a source has nothing for.
WHAT: dict[FactKind, str] = {
    "map": "map",
    "place_intro": "introduction",
    "climate_chart": "typical weather",
    "sea_conditions": "sea temperature",
    "daylight": "daylight times",
    "time_difference": "time difference",
    "public_holidays": "public holiday list",
    "money": "exchange rate",
}
NOTHING_FOR_TEXT = "Layover has no {what} for {name}."

# Questions that never reach the model: they get the fixed answer (spec 6c.5). A question caught
# by mistake only gets the official link; one missed can only get fact cards.
_ADVICE = re.compile(
    r"\b(?:visas?|passports?|vaccin\w*|jabs?|inject\w*|immuni[sz]\w*|malaria|etias|esta|eta"
    r"|electronic travel authori[sz]ation|(?:un)?safe(?:r|st|ty|ly)?|danger\w*|dodgy|risk\w*"
    r"|crimes?|criminals?|pickpocket\w*|mugg\w*|theft|scam\w*|terroris\w*"
    r"|entry (?:requirements?|rules?)|travel advice|id cards?|identity cards?|my id"
    r"|(?:what|which|any) (?:documents?|paperwork|papers)"
    r"|how long (?:can|may|could) (?:i|we|you) (?:stay|remain|visit))\b"
    r"|\b(?:walk\w*|alone|solo|on my own|by myself)\b.{0,60}\b(?:night|after dark|late)\b"
    r"|\b(?:night|after dark)\b.{0,60}\b(?:walk\w*|alone|solo|on my own|by myself)\b"
)
# Letters of other alphabets that look like Latin ones.
_LOOK_ALIKES = str.maketrans(
    "\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0456\u0455\u0458\u0501\u03bf\u03b1\u03b5\u03b9\u03bd\u03c1\u0131",
    "aeopcxyisjdoaeivpi",
)


class ResearchReply(BaseModel):
    """The model's structured answer: which facts answer, and what the question is about."""

    model_config = ConfigDict(extra="forbid")

    show: list[FactKind]
    about: Literal["facts", "entry_or_safety", "other"]


class ResearchError(Exception):
    """The research agent gave no usable answer. The message is fixed wording from code."""


def _plain(text: str) -> str:
    """The words without the tricks that hide them: odd forms of letters, accents, characters of
    no width and letters of other alphabets that look like ours."""
    spread = unicodedata.normalize("NFKD", text)
    kept = "".join(c for c in spread if unicodedata.category(c) not in ("Cf", "Mn"))
    return " ".join(kept.casefold().translate(_LOOK_ALIKES).split())


def asks_advice(question: str) -> bool:
    return _ADVICE.search(_plain(question)) is not None


def _not_known(
    missing: str,
    reason: str,
    instead: str,
    link: str | None = None,
    place: TripPlace | None = None,
) -> NotKnown:
    return NotKnown(
        kind="not_known",
        state="not_known",
        sources=[],
        missing=missing,
        reason=reason,
        instead=instead,
        link=None if link is None else HttpUrl(link),
        about=None if place is None else PlaceRef(id=place.id, country=place.country),
    )


def advice_reply() -> Reply:
    widget = _not_known(
        "Entry and safety advice",
        "Layover can't answer that yet",
        "Read the official travel advice",
        TRAVEL_ADVICE,
    )
    return Reply(ADVICE_TEXT, [widget])


def nothing_found(place: TripPlace | None = None) -> Reply:
    widget = _not_known(
        "An answer to that question",
        "Layover's sources don't give it",
        ASK_ABOUT_INSTEAD,
        place=place,
    )
    return Reply(NOT_KNOWN_TEXT, [widget])


def _without_cards(binding: PlaceBinding, place: TripPlace) -> Reply:
    """No card: a source had nothing for the place, or Layover needs a town or a month first, or
    it does not know."""
    reason = "Layover needs more to look it up"
    if binding.missing:
        what = WHAT[binding.missing[0]]
        widget = _not_known(
            f"The {what} for {place.name}",
            "Layover's sources don't give it",
            ASK_ABOUT_INSTEAD,
            place=place,
        )
        said = _nothing_for(binding, place) + _still_needed(binding, place)
        return Reply(" ".join(said), [widget])
    if binding.needs_town:
        widget = _not_known(
            "Weather, sea, daylight and time", reason, "Ask about a town", place=place
        )
        return Reply(NEEDS_TOWN_TEXT.format(name=place.name), [widget])
    if binding.month_passed:
        widget = _not_known("A month to come", reason, "Say the month and year", place=place)
        return Reply(LOOKS_AHEAD_TEXT, [widget])
    if binding.needs_year:
        widget = _not_known("The year you mean", reason, "Say the month and year", place=place)
        return Reply(NEEDS_YEAR_TEXT, [widget])
    if binding.needs_month:
        widget = _not_known("A travel month", reason, "Say a month, for example May", place=place)
        return Reply(NEEDS_MONTH_TEXT, [widget])
    return nothing_found(place)


def _still_needed(binding: PlaceBinding, place: TripPlace) -> list[str]:
    """What the traveller must say before the rest can be looked up, one thing at a time."""
    if binding.needs_town:
        return [NEEDS_TOWN_TEXT.format(name=place.name)]
    # Before the year: its words ask for a month and year, which answers that question too.
    if binding.month_passed:
        return [LOOKS_AHEAD_TEXT]
    if binding.needs_year:
        return [NEEDS_YEAR_TEXT]
    return [NEEDS_MONTH_TEXT] if binding.needs_month else []


def _nothing_for(binding: PlaceBinding, place: TripPlace) -> list[str]:
    return [
        NOTHING_FOR_TEXT.format(what=WHAT[kind], name=place.name)
        for kind in dict.fromkeys(binding.missing)
    ]


def compose(answer: ResearchReply, binding: PlaceBinding, place: TripPlace) -> Reply:
    """The reply from the facts the model picked and the cards its calls found. Every word is
    Layover's own. A choice of nothing shows every card there is, so the reply is never empty."""
    if answer.about == "entry_or_safety":
        return advice_reply()
    if not binding.cards:
        return nothing_found(place) if answer.about == "other" else _without_cards(binding, place)
    found = list(binding.cards.items())
    cards = [
        card for kind in dict.fromkeys(answer.show) for key, card in found if key[0] == kind
    ] or [card for _, card in found]
    said = [sentence(card, place=place.name, today=binding.today) for card in cards]
    said += _nothing_for(binding, place)
    said += _still_needed(binding, place)
    return Reply(" ".join(said), cards)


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
    on_tool: Callable[[FactKind, bool], None],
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
    except* SchemaMismatch:  # the MCP client's task group wraps what is raised inside it
        raise ResearchError("SchemaMismatch") from None
    if not isinstance(answer, ResearchReply):
        raise ResearchError("no structured answer")
    for kind, got in binding.asked:
        on_tool(kind, got)
    return compose(answer, binding, place)
