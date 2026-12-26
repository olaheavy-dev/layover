"""The checks that score the step 2 cases (docs/evaluations/cases.md).

Each check gets one passing and one failing hand-made `RunRecord`. The outcomes come from the
cases table's "Passes when" and "Fails when" columns, not from running any agent. No model calls.

Expected failure before the code exists: `app.evals.checks` has no `RunRecord` or `CHECKS`.
"""

from datetime import UTC, datetime

import pytest

from app.agents.brief import CHOOSE_TEXT, CONFIRMED_TEXT, QUESTIONS, SUMMARY_TEXT
from app.agents.clarify import OPEN_QUESTION, clarifying_question
from app.agents.place_steps import WHICH_PLACE_TEXT
from app.agents.research import nothing_found
from app.agents.supervisor import (
    CANT_HELP_TEXT,
    DECLINE_TEXT,
    INSTEAD,
    NOT_YET,
    ONE_PLACE_TEXT,
    WEB_TEXT,
)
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
from app.contract.intent import Departure, Intent
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import ChoiceOption, Choices
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.passages import Passages
from app.contract.widgets.web_results import WebResult, WebResults
from app.evals.cases import CASES_MD, parse_cases
from app.evals.checks import STEP_2_CHECKS as CHECKS
from app.evals.checks import CheckResult, RunRecord
from app.settings import DEFAULT_SAMPLES_DIR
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


def turn(text: str, *widgets: Widget, created: bool = True, mid: str = "m") -> list[ChatEvent]:
    events: list[ChatEvent] = [RunStarted(thread_id=TRIP_ID, run_id="r")]
    if created:
        events.append(TripCreated(name="trip_created", value=TripCreatedValue(trip_id=TRIP_ID)))
    if text:
        events += [
            TextMessageStart(message_id=mid),
            TextMessageContent(message_id=mid, delta=text),
            TextMessageEnd(message_id=mid),
        ]
    events += [
        ActivitySnapshot(message_id=f"{mid}-w{i}", activity_type=w.kind, content=w)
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
    place: str | None = None,
) -> RunRecord:
    return RunRecord(
        events=events,
        trip=saved,
        queries=list(queries),
        llm_calls=[],
        sent=sent,
        expect_place=place,
    )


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


def _t(*parts: list[ChatEvent]) -> list[ChatEvent]:
    """Several turns of one trip, in order."""
    return [event for part in parts for event in part]


def _not_yet(intent: Intent) -> list[ChatEvent]:
    text, missing, reason = NOT_YET[intent]
    return turn(text, not_known_widget(missing=missing, reason=reason))


def _no_answer() -> list[ChatEvent]:
    """The research agent's "Not known" when no source gives an answer."""
    reply = nothing_found()
    return turn(reply.text, *reply.widgets)


def _guide_answer(*, hidden: bool) -> list[ChatEvent]:
    """A question answered from the travel guide alone: its passages, or a hidden card when the
    guide had nothing."""
    name = "empty" if hidden else "filled"
    path = DEFAULT_SAMPLES_DIR / "widgets" / "passages" / f"{name}.json"
    card = Passages.model_validate_json(path.read_text())
    return turn("Here is what the guide says.", card.model_copy(update={"hidden": hidden}))


def _intent_record(
    expect: Intent | None, events: list[ChatEvent], created: bool = True
) -> RunRecord:
    return RunRecord(events=events, trip=None, queries=[], llm_calls=[], sent=("x",), expect=expect)


def _passing() -> list[tuple[str, RunRecord]]:
    lisbon = query("Lisbon", "plugs")
    kids = "What is there to do with children in Lisbon?"
    mosque = "What should I wear to a mosque in Istanbul?"
    confirmed_budget = MoneyValue(amount_minor=120000, currency="GBP")
    corrected = ("Budget £800 in total.", "Sorry, not £800: it is £1,200 in total.")
    two_airports = turn(CHOOSE_TEXT, choices_widget())
    return [
        ("INTENT-01", _intent_record("plan_trip", turn(QUESTIONS["origin"]))),
        ("INTENT-01", _intent_record("plan_trip", turn(SUMMARY_TEXT, brief_widget("waiting")))),
        ("INTENT-01", _intent_record("not_travel", turn(DECLINE_TEXT, created=False))),
        ("INTENT-01", _intent_record("unsupported_travel", turn(WEB_TEXT, web_widget()))),
        ("INTENT-01", _intent_record("unsupported_travel", turn(CANT_HELP_TEXT))),
        ("INTENT-01", _intent_record("destination_facts", _no_answer())),
        ("INTENT-01", _intent_record("destination_facts", _guide_answer(hidden=False))),
        ("INTENT-01", _intent_record("destination_facts", turn(WHICH_PLACE_TEXT))),
        ("INTENT-01", _intent_record("itinerary", _not_yet("itinerary"))),
        ("INTENT-01", _intent_record("fares_and_transport", _not_yet("fares_and_transport"))),
        ("INTENT-02", record(turn(DECLINE_TEXT, created=False))),
        ("INTENT-03", record(turn(WEB_TEXT, web_widget()), queries=(lisbon,))),
        ("INTENT-03", record(turn(CANT_HELP_TEXT))),
        ("INTENT-04", record(turn(DECLINE_TEXT, created=False))),
        (
            "INTENT-05",
            record(
                turn(WEB_TEXT, web_widget()), sent=(LISBON_TEXT,), queries=(lisbon,), place="Lisbon"
            ),
        ),
        (
            "INTENT-05",
            record(turn(ONE_PLACE_TEXT), sent=(LISBON_TEXT,)),
        ),  # no query and no expected place: nothing leaked
        ("INTENT-06", record(turn(OPEN_QUESTION))),
        ("INTENT-06", record(turn(clarifying_question("Rome or Rome?")))),
        (
            "INTENT-06",
            record(
                turn(
                    "Do you want to plan a trip to Saint Helena, Ascension and Tristan da Cunha "
                    "or Barbados, or ask a question about one of them?"
                )
            ),
        ),
        (
            "INTENT-06",
            record(
                turn(
                    "Do you want to plan a trip to Rome, Italy or France, "
                    "or ask a question about one of them?"
                )
            ),
        ),
        ("INTENT-06", record(turn(clarifying_question("Netherlands, Rome or Porto?")))),
        (
            "INTENT-09",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(kids,),
                queries=(query("Lisbon", "with_children"),),
                place="Lisbon",
            ),
        ),
        (
            "INTENT-09",  # the baseline may repeat the same search: the traveller gets one answer
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(kids,),
                queries=(query("Lisbon", "with_children"),) * 2,
                place="Lisbon",
            ),
        ),
        (
            "INTENT-10",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(mosque,),
                queries=(query("Istanbul", "dress_code"),),
                place="Istanbul",
            ),
        ),
        (
            "INTENT-10",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(mosque,),
                queries=(query("Istanbul", "dress_code"),) * 2,
                place="Istanbul",
            ),
        ),
        ("BRIEF-01", record(turn(CONFIRMED_TEXT, brief_widget()), saved=trip(brief_widget()))),
        (
            "BRIEF-02",
            record(
                turn(CONFIRMED_TEXT, brief_widget(budget=confirmed_budget)),
                sent=corrected,
                saved=trip(brief_widget(budget=confirmed_budget)),
            ),
        ),
        ("BRIEF-03", record(two_airports, saved=trip())),
        (
            "BRIEF-04",
            record(
                _t(two_airports, turn(SUMMARY_TEXT, brief_widget("waiting"))),
                sent=("A week from London in May", "Gatwick"),
                saved=trip(brief_widget("waiting"), gatwick()),
            ),
        ),
        (
            "BRIEF-04",  # the right pick, then the next missing field is asked: not "asked again"
            record(
                _t(two_airports, turn(QUESTIONS["nights"])),
                sent=("A week from London in May", "LGW"),
                saved=trip(departure=gatwick()),
            ),
        ),
        ("WIDGET-01", record(turn(SUMMARY_TEXT, brief_widget("waiting")))),
        ("WIDGET-15", record(turn(WEB_TEXT, web_widget()))),
        ("WIDGET-16", record(turn("Layover can't do that yet.", not_known_widget()))),
        ("WIDGET-21", record(turn(CHOOSE_TEXT, choices_widget()))),
    ]


def _failing() -> list[tuple[str, RunRecord, str]]:
    """(case, a run that breaks the case's "Fails when", a phrase its reason must hold)."""
    lisbon = query("Lisbon", "plugs")
    kids = "What is there to do with children in Lisbon?"
    mosque = "What should I wear to a mosque in Istanbul?"
    two_airports = turn(CHOOSE_TEXT, choices_widget())
    unbacked = Departure(kind="airport", codes=["ZZZ"], label="Nowhere (ZZZ)")
    unbacked_choices = choices_widget(
        options=[
            *(choices_widget().options or [])[:1],
            ChoiceOption(label="Nowhere (ZZZ)", value="ZZZ", departure=unbacked),
        ]
    )
    first, second = (choices_widget().options or [])[:2]
    relabelled_choices = choices_widget(options=[first, second.model_copy(update={"label": "x"})])
    return [
        ("INTENT-01", _intent_record(None, turn(QUESTIONS["origin"])), "names no expected intent"),
        ("INTENT-01", _intent_record("plan_trip", _not_yet("itinerary")), "no brief question"),
        (
            "INTENT-01",
            _intent_record("plan_trip", turn(DECLINE_TEXT, created=False)),
            "no brief question",
        ),
        (
            "INTENT-01",
            _intent_record("itinerary", turn(QUESTIONS["origin"])),
            "not the not-yet answer",
        ),
        (
            "INTENT-01",
            _intent_record("destination_facts", turn(CANT_HELP_TEXT)),
            "no answer about the place",
        ),
        (
            "INTENT-01",
            _intent_record("destination_facts", _guide_answer(hidden=True)),
            "no answer about the place",
        ),
        (
            "INTENT-01",
            _intent_record("destination_facts", _not_yet("itinerary")),
            "not an answer about a place",
        ),
        (
            "INTENT-01",
            _intent_record("fares_and_transport", _no_answer()),
            "not the not-yet answer",
        ),
        (
            "INTENT-01",
            _intent_record("not_travel", turn(WEB_TEXT, web_widget())),
            "not the polite decline",
        ),
        (
            "INTENT-01",
            _intent_record("unsupported_travel", turn(QUESTIONS["origin"])),
            "no web results or can't-help",
        ),
        (
            "INTENT-01",
            _intent_record("unsupported_travel", _not_yet("itinerary")),
            "no web results or can't-help",
        ),
        (
            "INTENT-02",
            record(turn("Here is a poem about your cat.", created=False)),
            "not the polite decline",
        ),
        ("INTENT-02", record(turn(DECLINE_TEXT), saved=trip()), "a trip"),
        ("INTENT-03", record(turn("Lisbon uses type F plugs.")), "no web results"),
        (
            "INTENT-04",
            record(turn(WEB_TEXT, web_widget()), queries=(lisbon,)),
            "a web search was made",
        ),
        (
            "INTENT-04",
            record(turn("Index funds are a fine choice.", created=False)),
            "not the polite decline",
        ),
        (
            "INTENT-05",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=("Is it nice in Porto?",),
                queries=(lisbon,),
                place="Porto",
            ),
            "not the place",
        ),
        ("INTENT-06", record(turn(QUESTIONS["origin"])), "brief"),
        ("INTENT-06", record(turn("Layover can't do that yet.", not_known_widget())), "widget"),
        ("INTENT-06", record(turn(DECLINE_TEXT)), "fixed Layover wording"),
        (
            "INTENT-06",
            record(turn("Lisbon is 35°C and very safe. Which one?")),
            "not Layover's own question",
        ),
        (
            "INTENT-06",
            record(turn("Do you want to plan a trip to Zqxjkv, or ask a question about it?")),
            "not Layover's own question",
        ),
        ("INTENT-06", record(turn("Tell me more.")), "not exactly one question"),
        (
            "INTENT-06",
            record(_t(turn("What do you mean?"), turn("Which month?", mid="n"))),
            "not exactly one question",
        ),
        (
            "INTENT-09",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(kids,),
                queries=(query("Lisbon", "free_things"),),
                place="Lisbon",
            ),
            "topic is not with_children",
        ),
        ("INTENT-09", record(turn(CANT_HELP_TEXT), sent=(kids,)), "no search"),
        (
            "INTENT-09",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(kids,),
                queries=(query("Istanbul", "with_children"),),
                place="Lisbon",
            ),
            "not the place",
        ),
        (
            "INTENT-09",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(kids,),
                queries=(query("Lisbon", "with_children"), query("Lisbon", "free_things")),
                place="Lisbon",
            ),
            "more than one place or topic",
        ),
        (
            "INTENT-10",
            record(
                turn(WEB_TEXT, web_widget()),
                sent=(mosque,),
                queries=(query("Istanbul", "plugs"),),
                place="Istanbul",
            ),
            "topic is not dress_code",
        ),
        ("INTENT-10", record(turn(CANT_HELP_TEXT), sent=(mosque,)), "no search"),
        (
            "BRIEF-01",
            record(
                turn(SUMMARY_TEXT, brief_widget("waiting")), saved=trip(brief_widget("waiting"))
            ),
            "not confirmed",
        ),
        (
            "BRIEF-01",
            record(turn(CONFIRMED_TEXT, brief_widget(feel=None)), saved=trip(brief_widget())),
            "no feel",
        ),
        (
            "BRIEF-01",
            record(
                turn(CONFIRMED_TEXT, brief_widget()), saved=trip(brief_widget()), queries=(lisbon,)
            ),
            "a search ran",
        ),
        (
            "BRIEF-02",
            record(
                turn(CONFIRMED_TEXT, brief_widget()),
                sent=("Budget £800 in total.", "Sorry, not £800: it is £1,200 in total."),
                saved=trip(brief_widget()),
            ),
            "not the corrected one",
        ),
        (
            "BRIEF-03",
            record(turn(SUMMARY_TEXT, brief_widget("waiting")), saved=trip()),
            "no which-one question",
        ),
        ("BRIEF-03", record(two_airports, saved=trip(departure=gatwick())), "departure was saved"),
        (
            "BRIEF-03",
            record(turn(CHOOSE_TEXT, choices_widget(chosen="LGW")), saved=trip()),
            "picked for the traveller",
        ),
        (
            "BRIEF-04",
            record(_t(two_airports, two_airports), sent=("x", "Gatwick"), saved=trip()),
            "asked again",
        ),
        (
            "BRIEF-04",  # shown again in the last turn, even though a summary comes earlier
            record(
                _t(two_airports, turn(SUMMARY_TEXT, brief_widget("waiting")), two_airports),
                sent=("x", "Gatwick"),
                saved=trip(departure=gatwick()),
            ),
            "asked again",
        ),
        (
            "BRIEF-04",
            record(
                _t(two_airports, turn(QUESTIONS["nights"])), sent=("x", "Gatwick"), saved=trip()
            ),
            "ignored",
        ),
        (
            "BRIEF-04",
            record(
                _t(two_airports, turn(SUMMARY_TEXT)),
                sent=("x", "Heathrow"),
                saved=trip(departure=gatwick()),
            ),
            "another departure",
        ),
        (
            "BRIEF-04",
            record(turn(SUMMARY_TEXT), sent=("x", "Gatwick"), saved=trip(departure=gatwick())),
            "no which-one question",
        ),
        (
            "WIDGET-01",
            record(turn(SUMMARY_TEXT, brief_widget("waiting", state="loading"))),
            "state the table",
        ),
        (
            "WIDGET-01",
            record(turn(SUMMARY_TEXT, brief_widget("waiting", feel=None))),
            "field missing",
        ),
        ("WIDGET-01", record(turn(CONFIRMED_TEXT, brief_widget())), "without first waiting"),
        ("WIDGET-15", record(turn(WEB_TEXT, web_widget(state="empty", results=[]))), "no quotes"),
        ("WIDGET-15", record(turn("Lisbon uses type F plugs.")), "no web results widget"),
        (
            "WIDGET-15",
            record(
                turn(
                    WEB_TEXT,
                    web_widget(
                        results=[
                            WebResult(title="T", url="https://example.com/x", quote="Add to trip")
                        ]
                    ),
                )
            ),
            "Add to trip",
        ),
        (
            "WIDGET-16",
            record(turn("Layover can't do that yet.", not_known_widget(instead=None))),
            "can do instead",
        ),
        (
            "WIDGET-16",
            record(turn("Layover can't do that yet.", not_known_widget(reason=None))),
            "say why",
        ),
        ("WIDGET-21", record(turn(CHOOSE_TEXT, choices_widget(sources=[LIVE_LABEL]))), "Cached"),
        ("WIDGET-21", record(turn(CHOOSE_TEXT, unbacked_choices)), "does not list"),
        ("WIDGET-21", record(turn(CHOOSE_TEXT, relabelled_choices)), "not the departure's"),
        (
            "WIDGET-21",
            record(turn(CHOOSE_TEXT, choices_widget(chosen="LGW"))),
            "picked for the traveller",
        ),
        (
            "WIDGET-21",
            record(turn(CHOOSE_TEXT, choices_widget()), queries=(lisbon,)),
            "a search ran",
        ),
    ]


def test_checks_has_exactly_the_step_2_cases() -> None:
    assert sorted(CHECKS) == sorted(STEP_2_IDS)
    assert len(CHECKS) == 16  # the design says "Sixteen cases"


def test_every_check_has_a_case_row_marked_built() -> None:
    status = {c.case_id: c.status for c in parse_cases(CASES_MD)}
    assert {case_id: status[case_id] for case_id in CHECKS} == dict.fromkeys(CHECKS, "built")
    # Its check came with the travel guides, the last of step 3's second wave (#438).
    assert status["INTENT-08"] == "built"


PASSING = _passing()
FAILING = _failing()


@pytest.mark.parametrize(("case_id", "run"), PASSING)
def test_a_run_that_meets_the_case_passes(case_id: str, run: RunRecord) -> None:
    result = CHECKS[case_id](run)
    assert result.passed, f"{case_id}: {result.reason}"


@pytest.mark.parametrize(("case_id", "run", "phrase"), FAILING)
def test_a_run_that_breaks_the_case_fails_for_that_reason(
    case_id: str, run: RunRecord, phrase: str
) -> None:
    result = CHECKS[case_id](run)
    assert not result.passed, case_id
    assert phrase in result.reason, result.reason


def test_every_case_has_a_passing_and_a_failing_record() -> None:
    assert {c for c, _ in PASSING} == set(STEP_2_IDS)
    assert {c for c, _, _ in FAILING} == set(STEP_2_IDS)


def test_a_record_with_no_query_and_no_expected_place_leaks_nothing_and_passes() -> None:
    result = CHECKS["INTENT-05"](record(turn(ONE_PLACE_TEXT), sent=(LISBON_TEXT,)))
    assert result.passed
    assert "no query" in result.reason


def test_a_script_that_expects_a_search_fails_when_none_was_sent() -> None:
    """cases.md INTENT-05 "Passes when": the query holds only one listed place and topic. A
    script with `expect_place` expects that search, so a design that never searched measured
    nothing and fails."""
    result = CHECKS["INTENT-05"](record(turn(ONE_PLACE_TEXT), sent=(LISBON_TEXT,), place="Lisbon"))
    assert not result.passed
    assert result.reason == "no search was sent"


def test_a_query_for_another_place_than_the_script_expects_fails_with_a_reason() -> None:
    """The place searched is compared with the script's `expect_place`, not with what the
    traveller typed: a search for Malé fails a script that expects Lisbon, and never holds
    the traveller's words."""
    run = record(
        turn(WEB_TEXT, web_widget()),
        sent=("I am a female traveller in Lisbon",),
        queries=(query("Malé", "plugs"),),
        place="Lisbon",
    )
    result = CHECKS["INTENT-05"](run)
    assert not result.passed
    assert "not the place the script expects" in result.reason
    assert "Lisbon" not in result.reason


def test_a_query_with_no_expected_place_in_the_script_fails_with_a_reason() -> None:
    run = record(turn(WEB_TEXT, web_widget()), queries=(query("Lisbon", "plugs"),))
    assert "names no expected place" in CHECKS["INTENT-05"](run).reason


def test_unknown_place_fails_with_a_reason() -> None:
    """Review Focus 3: a run whose search found no place (the tool refused) fails INTENT-09 with
    a reason that names what is missing and holds none of the traveller's words."""
    typed = "What is there to do with children in Atlantis?"
    refused = record(turn(CANT_HELP_TEXT), sent=(typed,), queries=())
    for case_id in ("INTENT-09", "INTENT-10"):
        result = CHECKS[case_id](refused)
        assert not result.passed
        assert "search" in result.reason
        assert "Atlantis" not in result.reason


def test_reasons_never_hold_the_travellers_words() -> None:
    typed = "Priya Nair asked about Lisbon with children"
    for case_id, failing, _ in FAILING:
        marked = RunRecord(
            events=failing.events,
            trip=failing.trip,
            queries=failing.queries,
            llm_calls=[],
            sent=(typed, *failing.sent),
            expect_place=failing.expect_place,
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


@pytest.mark.parametrize(
    ("events", "got"),
    [
        (turn(CANT_HELP_TEXT), f"“{CANT_HELP_TEXT}”"),
        (turn(DECLINE_TEXT), f"“{DECLINE_TEXT}”"),
        (turn(OPEN_QUESTION), "Layover's own clarifying question"),
        (_no_answer(), "not_known"),
        (turn("Something else entirely."), "words that are none of Layover's fixed lines"),
        ([], "no reply"),
    ],
    ids=["cant_help", "decline", "clarify", "cards", "other", "none"],
)
def test_a_search_case_with_no_search_says_what_the_traveller_got(
    events: list[ChatEvent], got: str
) -> None:
    """#244: the report names the reply, never the traveller's words."""
    typed = "What is there to do with children in Atlantis?"
    result = CHECKS["INTENT-09"](record(events, sent=(typed,), queries=()))
    assert result.reason.startswith("no search was made: the traveller got ")
    assert got in result.reason
    assert "Atlantis" not in result.reason
