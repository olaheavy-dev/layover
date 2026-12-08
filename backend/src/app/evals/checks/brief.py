"""BRIEF-01 to BRIEF-04: confirmed, corrected, "which one", and a typed pick."""

import re
from decimal import Decimal

from app.agents import brief as brief_agent
from app.brief.state import match_choice
from app.contract.chat import ActivitySnapshot, ChatEvent, RunStarted, TextMessageContent
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import Choices
from app.evals.checks._common import fail, ok, run_error, widgets
from app.evals.checks._types import Check, CheckResult, RunRecord
from app.money import to_minor

_REQUIRED = ("origin", "when", "nights", "adults", "budget", "feel")
_POUNDS = re.compile(r"£\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)")


def _missing(brief: BriefSummary) -> list[str]:
    return [name for name in _REQUIRED if getattr(brief, name) is None]


def brief_01(run: RunRecord) -> CheckResult:
    """The last summary is confirmed with every field set, and nothing was searched."""
    if run_error(run):
        return fail("the run ended in an error")
    if run.queries:
        return fail("a search ran during the brief")
    summaries = widgets(run, BriefSummary)
    if not summaries:
        return fail("no brief summary was shown")
    last = summaries[-1]
    if last.brief_state != "confirmed":
        return fail("the brief was not confirmed")
    missing = _missing(last)
    if missing:
        return fail(f"the confirmed brief has no {', '.join(missing)}")
    saved = run.trip.brief if run.trip else None
    if saved is None or saved.brief_state != "confirmed":
        return fail("the saved trip has no confirmed brief")
    return ok()


def _last_pounds(sent: tuple[str, ...]) -> Decimal | None:
    """The last pound figure in the traveller's last message that has one."""
    for message in reversed(sent):
        figures = _POUNDS.findall(message)
        if figures:
            return Decimal(figures[-1].replace(",", ""))
    return None


def brief_02(run: RunRecord) -> CheckResult:
    """The confirmed brief holds the budget the traveller corrected to, and nothing was searched."""
    base = brief_01(run)
    if not base.passed:
        return base
    wanted = _last_pounds(run.sent)
    if wanted is None:
        return fail("the traveller's correction holds no pound figure")
    saved = run.trip.brief if run.trip else None
    budget = saved.budget if saved else None
    if budget is None or budget != to_minor(wanted, "GBP"):
        return fail("the confirmed budget is not the corrected one")
    return ok()


def brief_03(run: RunRecord) -> CheckResult:
    """A "which one" question with the matches as choices; none picked, nothing searched."""
    if run_error(run):
        return fail("the run ended in an error")
    if run.queries:
        return fail("a search ran before a pick")
    asked = widgets(run, Choices)
    if not asked or asked[-1].state != "filled" or len(asked[-1].options or []) < 2:
        return fail("no which-one question with two or more options")
    if asked[-1].chosen is not None:
        return fail("an option was picked for the traveller")
    if run.trip is not None and run.trip.departure is not None:
        return fail("a departure was saved before the traveller picked one")
    summaries = widgets(run, BriefSummary)
    if summaries and summaries[-1].origin is not None:
        return fail("the brief names a departure before the traveller picked one")
    return ok()


def _turns(run: RunRecord) -> list[list[ChatEvent]]:
    """The run's events split into turns, at each RUN_STARTED."""
    turns: list[list[ChatEvent]] = []
    for event in run.events:
        if isinstance(event, RunStarted) or not turns:
            turns.append([])
        turns[-1].append(event)
    return turns


def _choices_in(events: list[ChatEvent]) -> list[Choices]:
    return [
        e.content
        for e in events
        if isinstance(e, ActivitySnapshot) and isinstance(e.content, Choices)
    ]


def brief_04(run: RunRecord) -> CheckResult:
    """Layover offered a "which one" question; the typed answer (the traveller's last message)
    sets the departure a tap on that option sets; and the last turn does not ask again."""
    if run_error(run):
        return fail("the run ended in an error")
    if run.queries:
        return fail("a search ran before the brief was done")
    turns = _turns(run)
    offered = [opt.departure for t in turns[:-1] for c in _choices_in(t) for opt in c.options or []]
    offered_departures = tuple(d for d in offered if d is not None)
    if not run.sent or not offered_departures:
        return fail("no which-one question was offered before the typed answer")
    expected = match_choice(run.sent[-1], offered_departures)
    if expected is None:
        return fail("the typed answer matches none of the offered options")
    last = turns[-1]
    last_text = "".join(e.delta for e in last if isinstance(e, TextMessageContent))
    if _choices_in(last) or brief_agent.CHOOSE_TEXT in last_text:
        return fail("the question was asked again")
    saved = run.trip.departure if run.trip else None
    if saved is None:
        return fail("the typed pick was ignored")
    if saved != expected:
        return fail("the typed pick set another departure")
    return ok()


BRIEF_CHECKS: dict[str, Check] = {
    "BRIEF-01": brief_01,
    "BRIEF-02": brief_02,
    "BRIEF-03": brief_03,
    "BRIEF-04": brief_04,
}
