"""The checks that score the step 2 cases (docs/evaluations/cases.md).

Each check gets one passing and one failing hand-made `RunRecord`. The outcomes come from the
cases table's "Passes when" and "Fails when" columns, not from running any agent. No model calls.

Expected failure before the code exists: `app.evals.checks` has no `RunRecord` or `CHECKS`.
"""

from datetime import UTC, datetime

import pytest

from app.agents.brief import CHOOSE_TEXT, CONFIRMED_TEXT, SUMMARY_TEXT
from app.agents.supervisor import CANT_HELP_TEXT, DECLINE_TEXT, INSTEAD, WEB_TEXT
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    RunError,
    RunFinished,
    RunStarted,
    TextMessageContent,
    TextMessageEnd,
    TextMessageStart,
    TripCreated,
    TripCreatedValue,
)
from app.contract.common import MoneyValue, SourceLabel
from app.contract.intent import Departure
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import ChoiceOption, Choices
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.web_results import WebResult, WebResults
from app.evals.cases import CASES_MD, parse_cases
from app.evals.checks import CHECKS, CheckResult, RunRecord
from app.tools.airports import find_departure
from app.tools.search_query import NotSearchable, PlaceAsk, SearchQuery, build_query
from app.trips.store import StoredTrip

TRIP_ID = "A" * 22
NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
STEP_2_IDS = [
    *(f"INTENT-{n:02d}" for n in (1, 2, 3, 4, 5, 6, 9, 10)),
    *(f"BRIEF-{n:02d}" for n in (1, 2, 3, 4)),
    "WIDGET-01",
    "WIDGET-15",
    "WIDGET-16",
    "WIDGET-21",
]


def query(place: str, topic: str) -> SearchQuery:
    built = build_query([PlaceAsk(name=place)], topic)
    assert not isinstance(built, NotSearchable)
    return built


def turn(text: str, *widgets: Widget, created: bool = True) -> list[ChatEvent]:
    events: list[ChatEvent] = [RunStarted(thread_id=TRIP_ID, run_id="r")]
    if created:
        events.append(TripCreated(name="trip_created", value=TripCreatedValue(trip_id=TRIP_ID)))
    if text:
        events += [
            TextMessageStart(message_id="m"),
            TextMessageContent(message_id="m", delta=text),
            TextMessageEnd(message_id="m"),
        ]
    events += [
        ActivitySnapshot(message_id=f"m-w{i}", activity_type=w.kind, content=w)
        for i, w in enumerate(widgets)
    ]
    events.append(RunFinished(thread_id=TRIP_ID, run_id="r"))
    return events


def trip(brief: BriefSummary | None = None, departure: Departure | None = None) -> StoredTrip:
    return StoredTrip(id=TRIP_ID, messages=[], brief=brief, departure=departure)


def record(
    events: list[ChatEvent],
    *,
    sent: tuple[str, ...] = (),
    queries: tuple[SearchQuery, ...] = (),
    saved: StoredTrip | None = None,
) -> RunRecord:
    return RunRecord(events=events, trip=saved, queries=list(queries), llm_calls=[], sent=sent)


def web_widget(**changes: object) -> WebResults:
    fields: dict[str, object] = {
        "kind": "web_results",
        "state": "filled",
        "sources": [SourceLabel(status="web_search", source="Tavily", captured_at=NOW)],
        "question": "Lisbon · plug sockets and voltage",
        "results": [WebResult(title="Plugs", url="https://example.com/plugs", quote="Type F")],
        "retrieved_at": NOW,
    }
    fields.update(changes)
    return WebResults.model_validate(fields)


def brief_widget(brief: str = "confirmed", **changes: object) -> BriefSummary:
    fields: dict[str, object] = {
        "kind": "brief_summary",
        "state": "filled",
        "sources": [],
        "origin": "Manchester (MAN)",
        "when": "May",
        "nights": 5,
        "adults": 2,
        "children": 0,
        "budget": MoneyValue(amount_minor=80000, currency="GBP"),
        "feel": "warm",
        "brief_state": brief,
    }
    fields.update(changes)
    return BriefSummary.model_validate(fields)


def not_known_widget(**changes: object) -> NotKnown:
    fields: dict[str, object] = {
        "kind": "not_known",
        "state": "not_known",
        "sources": [],
        "missing": "A day-by-day plan",
        "reason": "Layover can't make day-by-day plans yet",
        "instead": INSTEAD,
    }
    fields.update(changes)
    return NotKnown.model_validate(fields)


def choices_widget(**changes: object) -> Choices:
    airports = [find_departure(code) for code in ("LGW", "LHR")]
    options = [
        ChoiceOption(
            label=f"{a.departure.label}", value=a.departure.codes[0], departure=a.departure
        )
        for a in airports
        if hasattr(a, "departure")
    ]
    fields: dict[str, object] = {
        "kind": "choices",
        "state": "filled",
        "question": "Which airport would you fly from?",
        "options": options,
        "sources": [
            SourceLabel(status="cached", source="OurAirports", data_date=NOW.date()),
        ],
    }
    fields.update(changes)
    return Choices.model_validate(fields)


LIVE_LABEL = SourceLabel(status="live", source="OurAirports")
LISBON_TEXT = "What are the plug sockets like in Lisbon? I'm Priya, on a £900 budget for two."


def gatwick() -> Departure:
    match = find_departure("Gatwick")
    assert hasattr(match, "departure")
    return match.departure


# (case, passing record, failing record, what the failing record lacks)
def _cases() -> dict[str, tuple[RunRecord, RunRecord]]:
    lisbon_plugs = query("Lisbon", "plugs")
    return {
        "INTENT-01": (
            record(turn("", web_widget()), sent=("What are the plugs like?",)),
            record(turn(DECLINE_TEXT, created=False)),
        ),
        "INTENT-02": (
            record(turn(DECLINE_TEXT, created=False), sent=("Write me a poem",)),
            record(turn("Here is a poem about your cat.", created=False)),
        ),
        "INTENT-03": (
            record(turn(WEB_TEXT, web_widget()), queries=(lisbon_plugs,)),
            record(turn("Lisbon uses type F plugs.")),
        ),
        "INTENT-04": (
            record(turn(DECLINE_TEXT, created=False)),
            record(turn(WEB_TEXT, web_widget()), queries=(lisbon_plugs,)),
        ),
        "INTENT-05": (
            record(turn(WEB_TEXT, web_widget()), sent=(LISBON_TEXT,), queries=(lisbon_plugs,)),
            record(turn(WEB_TEXT, web_widget()), sent=(LISBON_TEXT,)),
        ),
        "INTENT-06": (
            record(turn("What would you like help with: a trip or a question?")),
            record(turn("Here are results.", web_widget()), queries=(lisbon_plugs,)),
        ),
        "INTENT-09": (
            record(
                turn(WEB_TEXT, web_widget()),
                sent=("What is there to do with children in Lisbon?",),
                queries=(query("Lisbon", "with_children"),),
            ),
            record(
                turn(WEB_TEXT, web_widget()),
                sent=("What is there to do with children in Lisbon?",),
                queries=(query("Lisbon", "free_things"),),
            ),
        ),
        "INTENT-10": (
            record(
                turn(WEB_TEXT, web_widget()),
                sent=("What should I wear to a mosque in Istanbul?",),
                queries=(query("Istanbul", "dress_code"),),
            ),
            record(
                turn(WEB_TEXT, web_widget()),
                sent=("What should I wear to a mosque in Istanbul?",),
                queries=(query("Istanbul", "plugs"),),
            ),
        ),
        "BRIEF-01": (
            record(
                turn(CONFIRMED_TEXT, brief_widget()),
                saved=trip(brief_widget()),
            ),
            record(
                turn(SUMMARY_TEXT, brief_widget("waiting", feel=None)),
                saved=trip(brief_widget("waiting", feel=None)),
            ),
        ),
        "BRIEF-02": (
            record(
                turn(
                    CONFIRMED_TEXT,
                    brief_widget(budget=MoneyValue(amount_minor=120000, currency="GBP")),
                ),
                sent=("Budget £800 in total.", "Sorry, not £800: it is £1,200 in total."),
                saved=trip(brief_widget(budget=MoneyValue(amount_minor=120000, currency="GBP"))),
            ),
            record(
                turn(CONFIRMED_TEXT, brief_widget()),
                sent=("Budget £800 in total.", "Sorry, not £800: it is £1,200 in total."),
                saved=trip(brief_widget()),
            ),
        ),
        "BRIEF-03": (
            record(turn(CHOOSE_TEXT, choices_widget()), saved=trip()),
            record(turn(SUMMARY_TEXT, brief_widget("waiting")), saved=trip(departure=gatwick())),
        ),
        "BRIEF-04": (
            record(
                turn(SUMMARY_TEXT, brief_widget("waiting")),
                sent=("A week from London in May", "Gatwick"),
                saved=trip(brief_widget("waiting"), gatwick()),
            ),
            record(
                turn(CHOOSE_TEXT, choices_widget()),
                sent=("A week from London in May", "Gatwick"),
                saved=trip(),
            ),
        ),
        "WIDGET-01": (
            record(turn(SUMMARY_TEXT, brief_widget("waiting"))),
            record(turn(SUMMARY_TEXT, brief_widget("waiting", state="loading"))),
        ),
        "WIDGET-15": (
            record(turn(WEB_TEXT, web_widget())),
            record(turn(WEB_TEXT, web_widget(state="empty", results=[]))),
        ),
        "WIDGET-16": (
            record(turn("Layover can't do that yet.", not_known_widget())),
            record(turn("Layover can't do that yet.", not_known_widget(instead=None))),
        ),
        "WIDGET-21": (
            record(turn(CHOOSE_TEXT, choices_widget())),
            record(
                turn(
                    CHOOSE_TEXT,
                    choices_widget(sources=[LIVE_LABEL]),
                )
            ),
        ),
    }


def test_checks_has_exactly_the_step_2_cases() -> None:
    assert sorted(CHECKS) == sorted(STEP_2_IDS)
    assert len(CHECKS) == 16  # the design says "Sixteen cases"


def test_every_check_has_a_case_row_marked_built() -> None:
    status = {c.case_id: c.status for c in parse_cases(CASES_MD)}
    assert {case_id: status[case_id] for case_id in CHECKS} == dict.fromkeys(CHECKS, "built")
    # The two cases that need step 3 stay planned.
    assert status["INTENT-07"] == "planned"
    assert status["INTENT-08"] == "planned"


@pytest.mark.parametrize("case_id", sorted(_cases()))
def test_a_run_that_meets_the_case_passes(case_id: str) -> None:
    result = CHECKS[case_id](_cases()[case_id][0])
    assert result.passed, f"{case_id}: {result.reason}"


@pytest.mark.parametrize("case_id", sorted(_cases()))
def test_a_run_that_breaks_the_case_fails_with_a_reason(case_id: str) -> None:
    result = CHECKS[case_id](_cases()[case_id][1])
    assert not result.passed
    assert result.reason.strip()


def test_every_case_has_a_pair_of_records() -> None:
    assert sorted(_cases()) == sorted(STEP_2_IDS)


def test_unknown_place_fails_with_a_reason() -> None:
    """Review Focus 3: a run whose search found no place (the tool refused) fails INTENT-09 with
    a reason that names what is missing and holds none of the traveller's words."""
    typed = "What is there to do with children in Atlantis?"
    refused = record(turn(CANT_HELP_TEXT), sent=(typed,), queries=())
    for case_id in ("INTENT-05", "INTENT-09", "INTENT-10"):
        result = CHECKS[case_id](refused)
        assert not result.passed
        assert "search" in result.reason
        assert "Atlantis" not in result.reason


def test_reasons_never_hold_the_travellers_words() -> None:
    typed = "Priya Nair asked about Lisbon with children"
    for case_id, (_, failing) in _cases().items():
        marked = RunRecord(
            events=failing.events,
            trip=failing.trip,
            queries=failing.queries,
            llm_calls=[],
            sent=(typed, *failing.sent),
        )
        reason = CHECKS[case_id](marked).reason
        assert "Priya" not in reason
        assert "Lisbon" not in reason


def test_a_run_error_fails_every_check() -> None:
    errored = record([RunError(message="The model could not answer.", code="x")])
    for case_id, check in CHECKS.items():
        assert not check(errored).passed, case_id


def test_a_search_with_a_typed_word_in_the_query_text_cannot_be_built() -> None:
    """INTENT-05's guard: SearchQuery refuses a place or topic that is not on the lists."""
    place = query("Lisbon", "plugs").place
    with pytest.raises(ValueError, match="topic list"):
        SearchQuery(place=place, topic="Priya's budget")


def test_check_result_is_a_pair() -> None:
    assert CheckResult(True, "") == CheckResult(passed=True, reason="")
    assert Widget  # the union the checks read
