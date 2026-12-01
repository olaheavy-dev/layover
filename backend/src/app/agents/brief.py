"""The brief agent: reads the traveller's words, then tested code decides what Layover says.

The model makes one structured-output run (`BriefExtraction`) with two tools it may call to check
what it reads: `check_departure` (`find_departure`) and `check_budget` (`parse_budget`). The values
it hands back are never used as they are: its departure and budget words go through the same two
functions again here, and `app.brief.state.next_step` decides the next step (Task 10, step 2).

The questions and the summary are fixed wording in this module, not model text, so Layover never
says something the brief does not hold. They are listed in the PR for the owner's copy review.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from app.agents.models import ANONYMOUS, AgentModels
from app.brief.budget import OtherCurrency, Pounds, format_pounds, parse_budget
from app.brief.state import BriefState, BriefStep, Extracted, Field
from app.contract.widgets import Widget
from app.contract.widgets.choices import ChoiceOption, Choices
from app.llm.core.errors import SchemaMismatch
from app.llm.maf.prompts import load_prompt
from app.tools.airports import (
    Choose,
    Found,
    NoMatch,
    NotUK,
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


def check_departure(place: str) -> str:
    """Check whether the traveller's words name a UK airport Layover knows.

    Returns "one UK airport", "several UK airports", "outside the UK" or "not found"."""
    match find_departure(place):
        case Found():
            return "one UK airport"
        case Choose():
            return "several UK airports"
        case NotUK():
            return "outside the UK"
        case NoMatch():
            return "not found"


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


def _brief_so_far(state: BriefState) -> str:
    summary = state.summary().model_dump(
        mode="json", exclude={"kind", "state", "sources", "missing", "trip_name", "brief_state"}
    )
    return json.dumps({k: v for k, v in summary.items() if v is not None})


async def extract(
    text: str, state: BriefState, last_question: str | None, *, models: AgentModels
) -> Extracted:
    gateway = await models.gateway("brief")
    prompt = load_prompt("brief")
    agent = gateway.agent([check_departure, check_budget], instructions=prompt.text, name="brief")
    message = "\n".join(
        [
            f"Brief so far: {_brief_so_far(state)}",
            f"Layover asked last: {last_question or '(nothing yet)'}",
            f"Traveller's latest message: {text}",
        ]
    )
    try:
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


def reply_for(step: BriefStep) -> BriefReply:
    """Layover's words and widgets for a brief step."""
    if step.action == "ask":
        question = QUESTIONS[step.ask or "origin"]
        text = f"{PROBLEMS[step.problem]} {question}" if step.problem else question
        return BriefReply(text, [], step.state)
    if step.action == "choose":
        text = f"{PROBLEMS[step.problem]} {CHOOSE_TEXT}" if step.problem else CHOOSE_TEXT
        return BriefReply(text, [choices_widget(step)], step.state)
    if step.action == "summary":
        return BriefReply(
            f"{summary_sentence(step.state)} {SUMMARY_TEXT}", [step.state.summary()], step.state
        )
    return BriefReply(CONFIRMED_TEXT, [step.state.summary()], step.state)


def last_question(state: BriefState, asked_before: bool = True) -> str | None:
    """What Layover asked last, as the model is told it: None before Layover has said anything."""
    if not asked_before:
        return None
    if state.pending_choices:
        return CHOOSE_QUESTION
    if state.brief_state == "waiting":
        return "Is this summary right?"
    return QUESTIONS[state.missing[0]] if state.missing else None
