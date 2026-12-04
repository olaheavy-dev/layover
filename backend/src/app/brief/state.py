"""The brief's state and its next step, in tested code (build plan 2, Task 10).

The brief agent's model only reads the traveller's words (app/agents/brief.py). Everything that
decides what happens next lives here, with no model: which field to ask for, when to offer a
"which one?" choice, when to show the summary, and when the brief is confirmed. A departure always
comes from `find_departure` and a budget from `parse_budget`, never from the model's own values.

Required fields: departure, when, nights, adults, budget and feel (journey design §5 step 1).
Children are recorded when the traveller gives them, never assumed to be zero.

`brief_state` while the brief is saved: "editing" while fields are gathered or corrected,
"waiting" once the summary is shown for the traveller to confirm, "confirmed" after they confirm.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Literal

from app.brief.budget import BudgetParse, OtherCurrency, Pounds, Unclear
from app.contract.common import MoneyValue
from app.contract.intent import Departure
from app.contract.widgets.brief_summary import BriefSummary
from app.tools.airports import Choose, DepartureMatch, Found, NoMatch, NotUK, find_departure

Field = Literal["origin", "when", "nights", "adults", "budget", "feel"]
REQUIRED: tuple[Field, ...] = ("origin", "when", "nights", "adults", "budget", "feel")
BriefStateName = Literal["editing", "waiting", "confirmed"]
Problem = Literal["not_uk", "no_match", "too_many", "other_currency", "unclear_budget"]

# The `choices` widget holds 2 to 8 options (contract); more matches ask the traveller to narrow
# them (owner, 29 Nov 2026, register).
MAX_OPTIONS = 8


@dataclass(frozen=True)
class BriefState:
    """The brief so far."""

    origin: Departure | None = None
    when: str | None = None
    nights: int | None = None
    adults: int | None = None
    children: int | None = None
    budget: MoneyValue | None = None
    feel: str | None = None
    brief_state: BriefStateName = "editing"
    # A "which one?" question waiting for a pick: the options offered, in order.
    pending_choices: tuple[Departure, ...] = ()
    # The trip's name, when it has one: kept as saved, and never sent in a web search (INTENT-05).
    trip_name: str | None = None

    @property
    def missing(self) -> list[Field]:
        return [name for name in REQUIRED if getattr(self, name) is None]

    @property
    def has_fields(self) -> bool:
        return any(
            getattr(self, name) is not None
            for name in ("origin", "when", "nights", "adults", "children", "budget", "feel")
        )

    def summary(self) -> BriefSummary:
        """The brief as the `brief_summary` widget: the traveller's own content, so no source."""
        return BriefSummary(
            kind="brief_summary",
            state="filled",
            sources=[],
            trip_name=self.trip_name,
            origin=self.origin.label if self.origin else None,
            when=self.when,
            nights=self.nights,
            adults=self.adults,
            children=self.children,
            budget=self.budget,
            feel=self.feel,
            brief_state=self.brief_state,
        )

    @classmethod
    def from_stored(
        cls,
        brief: BriefSummary | None,
        departure: Departure | None,
        pending: tuple[Departure, ...] = (),
    ) -> BriefState:
        if brief is None:
            return cls(pending_choices=pending)
        return cls(
            origin=departure,
            when=brief.when,
            nights=brief.nights,
            adults=brief.adults,
            children=brief.children,
            budget=brief.budget,
            feel=brief.feel,
            brief_state=brief.brief_state or "editing",
            pending_choices=pending,
            trip_name=brief.trip_name,
        )


@dataclass(frozen=True)
class Extracted:
    """What the traveller's latest message gave, already checked by the tools: a departure
    match from `find_departure`, a budget from `parse_budget`. None means "not mentioned"."""

    origin: DepartureMatch | None = None
    when: str | None = None
    nights: int | None = None
    adults: int | None = None
    children: int | None = None
    budget: BudgetParse | None = None
    feel: str | None = None
    confirms: bool = False


@dataclass(frozen=True)
class BriefStep:
    """What Layover does next."""

    state: BriefState
    action: Literal["ask", "choose", "summary", "confirmed"]
    ask: Field | None = None
    problem: Problem | None = None
    options: tuple[Departure, ...] = field(default=())


def _clean(text: str | None) -> str | None:
    if text is None:
        return None
    text = " ".join(text.split())
    return text or None


def next_step(state: BriefState, reply: Extracted) -> BriefStep:
    """Apply the traveller's reply to the brief and decide the next step."""
    changes: dict[str, object] = {}
    problem: Problem | None = None
    problem_field: Field | None = None
    # An open "which one?" stays open until a departure is picked or the traveller names another
    # place (Codex round 1): an answer about another field never drops it.
    options: tuple[Departure, ...] = state.pending_choices

    # Any departure the traveller names replaces the old one. Until it resolves to one airport or
    # group, the brief holds none, so a summary can never fall back to the old airport (BRIEF-02).
    match reply.origin:
        case Found(departure=departure):
            changes["origin"], options = departure, ()
        case Choose(options=matches) if len(matches) > MAX_OPTIONS:
            changes["origin"], options = None, ()
            problem, problem_field = "too_many", "origin"
        case Choose(options=matches):
            changes["origin"], options = None, tuple(matches)
        case NotUK():
            changes["origin"], options = None, ()
            problem, problem_field = "not_uk", "origin"
        case NoMatch():
            changes["origin"], options = None, ()
            problem, problem_field = "no_match", "origin"

    match reply.budget:
        case Pounds(value=value):
            changes["budget"] = value
        # A budget the traveller gives replaces the old one even when it can't be used: it is asked
        # for again, never silently kept (the same rule as a departure).
        case OtherCurrency():
            changes["budget"] = None
            problem, problem_field = problem or "other_currency", problem_field or "budget"
        case Unclear():
            changes["budget"] = None
            problem, problem_field = problem or "unclear_budget", problem_field or "budget"

    if (when := _clean(reply.when)) is not None:
        changes["when"] = when
    if (feel := _clean(reply.feel)) is not None:
        changes["feel"] = feel
    if reply.nights is not None and reply.nights >= 1:
        changes["nights"] = reply.nights
    if reply.adults is not None and reply.adults >= 1:
        changes["adults"] = reply.adults
    if reply.children is not None and reply.children >= 0:
        changes["children"] = reply.children

    changed = any(getattr(state, name) != value for name, value in changes.items())
    new = replace(state, **changes, pending_choices=())  # type: ignore[arg-type]
    if changed or problem or options:
        new = replace(new, brief_state="editing")

    if options:
        # The choice comes first: the open departure is what blocks the summary. A budget problem
        # in the same message is said with it, and the budget is asked for after the pick.
        return BriefStep(
            replace(new, pending_choices=options), "choose", problem=problem, options=options
        )
    if problem is not None:
        return BriefStep(new, "ask", ask=problem_field, problem=problem)
    if new.missing:
        return BriefStep(new, "ask", ask=new.missing[0])
    if state.brief_state == "confirmed" and not changed:
        return BriefStep(new, "confirmed")
    if reply.confirms and state.brief_state == "waiting" and not changed:
        return BriefStep(replace(new, brief_state="confirmed"), "confirmed")
    return BriefStep(replace(new, brief_state="waiting"), "summary")


_CONFIRM = re.compile(
    r"^(confirm|confirmed|yes|yes please|that's right|that is right|correct)[.!]?$"
)


def is_confirmation(text: str) -> bool:
    """The website's Confirm button sends "Confirm"; a plain yes counts too."""
    return bool(_CONFIRM.match(" ".join(text.casefold().split())))


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def match_choice(text: str, options: tuple[Departure, ...]) -> Departure | None:
    """A typed answer that picks one of the offered options (`BRIEF-04`): the option's label (what
    a tap sends), an airport's code or name ("LGW", "Gatwick"), or "any" for the group. None when
    the text picks none of them, or more than one."""
    if not options:
        return None
    words = _words(text)
    for option in options:
        if words == _words(option.label):
            return option
    groups = [option for option in options if option.kind == "city_group"]
    # Only these words, or "any <group> airport" below: "any idea about the weather?" is no pick.
    if groups and words in {"any", "any of them", "any airport", "any airports", "either"}:
        return groups[0] if len(groups) == 1 else None
    match find_departure(text):
        case Found(departure=departure) if departure in options:
            return departure
        case Choose(options=found) if groups and found and found[0] in groups:
            return found[0] if words.startswith("any") else None
    return None
