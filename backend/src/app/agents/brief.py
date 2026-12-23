"""The brief agent: reads the traveller's words, then tested code decides what Layover says.

The model makes one structured-output run (`BriefExtraction`) with two tools it may call to check
what it reads: `find_departure`, served by Layover's MCP server through MAF's MCP tool (Task 17),
and `check_budget` (`parse_budget`), a function. The values
it hands back are never used as they are: its departure and budget words go through the same two
functions again here, and `app.brief.state.next_step` decides the next step (Task 10, step 2).

The questions and the summary are fixed wording in this module, not model text, so Layover never
says something the brief does not hold. They are listed in the PR for the owner's copy review.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict

from app.agents.models import ANONYMOUS, AgentModels
from app.brief.budget import OtherCurrency, Pounds, format_pounds, parse_budget
from app.brief.state import BriefState, BriefStep, Extracted, Field
from app.contract.widgets import Widget
from app.contract.widgets.choices import ChoiceOption, Choices
from app.llm.core.errors import SchemaMismatch
from app.llm.maf.mcp import mcp_tools
from app.llm.maf.prompts import load_prompt
from app.tools.airports import (
    find_departure,
    group_value,
    source_labels,
)

FEATURE = "brief"


class BriefExtraction(BaseModel):
    """What the model copies out of the traveller's latest message."""

    model_config = ConfigDict(extra="forbid")

    origin_text: str | None
    when: str | None
    nights: int | None
    adults: int | None
    children: int | None
    budget_text: str | None
    feel: str | None
    confirms: bool


class BriefAgentError(Exception):
    """The model's answer could not be read."""


def check_budget(text: str) -> str:
    """Check whether the traveller's words are a clear total budget in pounds.

    Returns "clear amount in pounds", "another currency" or "unclear"."""
    match parse_budget(text):
        case Pounds():
            return "clear amount in pounds"
        case OtherCurrency():
            return "another currency"
        case _:
            return "unclear"


def checked(extraction: BriefExtraction) -> Extracted:
    """The model's values, with the departure and the budget read again by the tools."""
    return Extracted(
        origin=find_departure(extraction.origin_text) if extraction.origin_text else None,
        when=extraction.when,
        nights=extraction.nights,
        adults=extraction.adults,
        children=extraction.children,
        budget=parse_budget(extraction.budget_text) if extraction.budget_text else None,
        feel=extraction.feel,
        confirms=extraction.confirms,
    )


def brief_so_far(state: BriefState) -> str:
    summary = state.summary().model_dump(
        mode="json", exclude={"kind", "state", "sources", "missing", "trip_name", "brief_state"}
    )
    return json.dumps({k: v for k, v in summary.items() if v is not None})


async def extract(
    text: str,
    state: BriefState,
    last_question: str | None,
    *,
    models: AgentModels,
    server: MCPServer,
) -> Extracted:
    gateway = await models.gateway("brief")
    prompt = load_prompt("brief")
    message = "\n".join(
        [
            f"Brief so far: {brief_so_far(state)}",
            f"Layover asked last: {last_question or '(nothing yet)'}",
            f"Traveller's latest message: {text}",
        ]
    )
    try:
        async with mcp_tools(server, allowed=["find_departure"]) as departures:
            agent = gateway.agent(
                [departures, check_budget], instructions=prompt.text, name="brief"
            )
            with gateway.call_options(ANONYMOUS, FEATURE, prompt):
                response = await agent.run(message, options={"response_format": BriefExtraction})
        value = response.value
    except SchemaMismatch:
        raise BriefAgentError("SchemaMismatch") from None
    if not isinstance(value, BriefExtraction):
        raise BriefAgentError("no structured answer")
    return checked(value)


# Fixed wording (listed in the PR for the owner's copy review).
QUESTIONS: dict[Field, str] = {
    "origin": "Which UK airport would you fly from?",
    "when": "When would you like to go? A month is enough.",
    "nights": "How many nights would you like to stay?",
    "adults": "How many adults are going, and how many children?",
    "budget": "What is your total budget in pounds?",
    "feel": "What kind of trip would you like? For example: warm, beach, good food.",
}
PROBLEMS = {
    "not_uk": "Layover plans trips from UK airports only.",
    "no_match": "I couldn't find a UK airport with that name.",
    "too_many": "That matches too many UK airports to list.",
    "other_currency": "Layover plans budgets in pounds only, and it won't convert a budget.",
    "unclear_budget": "I couldn't read that as one total in pounds.",
}
CHOOSE_TEXT = (
    "That place has more than one UK airport, so I will not guess. "
    "Nothing is searched until you pick one."
)
CHOOSE_QUESTION = "Which airport would you fly from?"
SUMMARY_TEXT = "Is that right? Nothing is searched until you confirm."
CONFIRMED_TEXT = (
    "Brief confirmed. Comparing places comes next, but it isn't built yet, "
    "so Layover has kept your brief for now."
)
# Once the trip has a place its facts are already looked up, so these three never say that
# nothing is searched yet, or that comparing places comes next (spec 6f).
CHOOSE_TEXT_WITH_PLACE = "That place has more than one UK airport, so I will not guess. Pick one."
SUMMARY_TEXT_WITH_PLACE = "Is that right? Confirm it, or tell Layover what to change."
CONFIRMED_TEXT_WITH_PLACE = "Brief confirmed. Your trip is about {name}."


@dataclass(frozen=True)
class BriefReply:
    text: str
    widgets: list[Widget]
    state: BriefState


def _people(state: BriefState) -> str | None:
    if state.adults is None:
        return None
    parts = [f"{state.adults} adult{'s' if state.adults != 1 else ''}"]
    if state.children:
        parts.append(f"{state.children} child{'ren' if state.children != 1 else ''}")
    return ", ".join(parts)


def summary_sentence(state: BriefState) -> str:
    """The brief restated in one line from its own values, for the traveller to check."""
    parts = [
        f"from {state.origin.label}" if state.origin else None,
        state.when,
        f"{state.nights} night{'s' if state.nights != 1 else ''}" if state.nights else None,
        _people(state),
        f"{format_pounds(state.budget)} in total" if state.budget else None,
        state.feel,
    ]
    return "I read that as: " + "; ".join(p for p in parts if p) + "."


def choices_widget(step: BriefStep) -> Choices:
    """The "which one?" widget: every option is a departure from the data file, with its source."""
    return Choices(
        kind="choices",
        state="filled",
        question=CHOOSE_QUESTION,
        options=[
            ChoiceOption(label=option.label, value=group_value(option), departure=option)
            for option in step.options
        ],
        sources=source_labels(any(o.kind == "city_group" for o in step.options)),
    )


def reply_for(step: BriefStep, place: str | None = None) -> BriefReply:
    """Layover's words and widgets for a brief step. `place` names the trip's place, if it has
    one."""
    if step.action == "ask":
        question = QUESTIONS[step.ask or "origin"]
        text = f"{PROBLEMS[step.problem]} {question}" if step.problem else question
        return BriefReply(text, [], step.state)
    if step.action == "choose":
        choose = CHOOSE_TEXT_WITH_PLACE if place else CHOOSE_TEXT
        text = f"{PROBLEMS[step.problem]} {choose}" if step.problem else choose
        return BriefReply(text, [choices_widget(step)], step.state)
    if step.action == "summary":
        ask = SUMMARY_TEXT_WITH_PLACE if place else SUMMARY_TEXT
        return BriefReply(
            f"{summary_sentence(step.state)} {ask}", [step.state.summary()], step.state
        )
    confirmed = CONFIRMED_TEXT_WITH_PLACE.format(name=place) if place else CONFIRMED_TEXT
    return BriefReply(confirmed, [step.state.summary()], step.state)


def last_question(state: BriefState, asked_before: bool = True) -> str | None:
    """What Layover asked last, as the model is told it: None before Layover has said anything."""
    if not asked_before:
        return None
    if state.pending_choices:
        return CHOOSE_QUESTION
    if state.brief_state == "waiting":
        return "Is this summary right?"
    return QUESTIONS[state.missing[0]] if state.missing else None
