"""What a check reads and returns. Re-exported from `app.evals.checks`."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.contract.chat import ChatEvent
from app.contract.intent import Intent
from app.contract.widgets.brief_summary import BriefSummary
from app.tools.search_query import SearchQuery
from app.trips.store import StoredTrip

# The reason every check gives for a run that ended in an error. The runner extends exactly this
# reason with the error kind (step2._result), so the checks and the runner share this one string.
ERRORED_REASON = "the run ended in an error"


@dataclass(frozen=True)
class RunRecord:
    """Everything one scripted trip produced, as the runner records it (Task 4).

    A check scores what the traveller got, never which route or agent ran, so there is no field
    for either.
    """

    events: Sequence[ChatEvent]  # every turn of the trip, in order
    trip: StoredTrip | None  # as `load_trip` returns it; None when no trip was made
    queries: Sequence[SearchQuery]  # what the web search received, in order
    llm_calls: Sequence[Mapping[str, Any]]  # the run's `llm_call` rows (not read by step 2 checks)
    sent: tuple[str, ...] = ()  # the traveller's messages, in order
    expect: Intent | None = None  # the intent the script expects (INTENT-01), from the script
    expect_place: str | None = None  # the place a search should name, from the script
    expect_quote: str | None = None  # words a quoted passage should hold (GUIDE-01)
    # The kind of error that ended a run, from the run's own log: an agent error's class and its
    # fixed reason ("BaselineError: no brief step"), or any other exception's class name alone.
    # None when no error was logged. Never holds the traveller's words. Step 2 checks don't read it.
    error_kind: str | None = None
    briefs: tuple[BriefSummary | None, ...] = ()  # the trip's brief after each message


@dataclass(frozen=True)
class CheckResult:
    """`reason` is short, names what was missing, and never holds the traveller's words."""

    passed: bool
    reason: str


Check = Callable[[RunRecord], CheckResult]
