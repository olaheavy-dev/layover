"""The checks that score the step 3 cases (docs/evaluations/cases.md).

Each check gets a passing and a failing hand-made record; the outcomes come from the cases table's
"Passes when" and "Fails when" columns, not from running an agent. No model calls. Figures in the
records are made up for the test and appear in no product file.

Expected failure before the code exists: `app.evals.checks` has no `STEP_3_CHECKS`.
"""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    RunError,
    RunFinished,
    RunStarted,
    TextMessageContent,
    TripUpdate,
    TripUpdateValue,
)
from app.contract.common import SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import ChoiceOption, Choices
from app.contract.widgets.climate_chart import ClimateChart
from app.contract.widgets.daylight import Daylight
from app.contract.widgets.place_offer import PlaceOffer
from app.contract.widgets.public_holidays import PublicHolidays
from app.contract.widgets.sea_conditions import SeaConditions
from app.evals.cases import CASES_MD, parse_cases
from app.evals.checks import CHECKS, UP_TO_STEP, RunRecord
from app.evals.checks.code_only import CODE_CHECKS
from app.evals.checks.guides import GUIDE_CHECKS
from app.evals.checks.place import STEP_3_CHECKS
from app.evals.travellers import load_traveller
from app.trips.store import StoredTrip

NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
LIVE = SourceLabel(status="live", source="Open-Meteo Historical", captured_at=NOW)
TRIP_ID = "A" * 22


def place(name: str = "Lisbon", key: str = "Q597") -> TripPlace:
    return TripPlace(
        id=key,
        name=name,
        country="Portugal",
        country_code="PT",
        kind="town",
        position=None,
        facts_at=None,
    )


LISBON = place()
PORTO = place("Porto", "Q36433")


def turn(text: str = "", *cards: Widget, changes: tuple[TripPlace, ...] = ()) -> list[ChatEvent]:
    events: list[ChatEvent] = [RunStarted(thread_id=TRIP_ID, run_id="r")]
    events += [
        TripUpdate(
            name="trip_update",
            value=TripUpdateValue(
                place=changed, name=changed.name, month_key=None, passed_key=None
            ),
        )
        for changed in changes
    ]
    if text:
        events.append(TextMessageContent(message_id="m", delta=text))
    events += [
        ActivitySnapshot(message_id=f"w{i}", activity_type=w.kind, content=w)
        for i, w in enumerate(cards)
    ]
    events.append(RunFinished(thread_id=TRIP_ID, run_id="r"))
    return events


def stored(at: TripPlace | None = None, **fields: Any) -> StoredTrip:
    return StoredTrip(id=TRIP_ID, messages=[], brief=None, departure=None, place=at, **fields)


def record(
    *turns: list[ChatEvent],
    saved: StoredTrip | None = None,
    place: str | None = None,
    briefs: tuple[BriefSummary | None, ...] = (),
) -> RunRecord:
    return RunRecord(
        events=[event for one in turns for event in one],
        trip=saved,
        queries=[],
        llm_calls=[],
        sent=(),
        expect_place=place,
        briefs=briefs,
    )


def climate(**changes: object) -> ClimateChart:
    fields: dict[str, object] = {
        "kind": "climate_chart",
        "state": "filled",
        "sources": [LIVE],
        "place": "Lisbon",
        "months": [{"month": 5, "high_c": 22.0, "low_c": 14.0, "rainy_days": 6}],
        "averages_period": "2016 to 2025",
        "highlight_month": 5,
    }
    fields.update(changes)
    return ClimateChart.model_validate(fields)


def daylight(**changes: object) -> Daylight:
    fields: dict[str, object] = {
        "kind": "daylight",
        "state": "filled",
        "sources": [LIVE],
        "place": "Lisbon",
        "day": "2027-05-15",
        "dates_set": False,
        "sunrise": "06:25",
        "sunset": "20:42",
        "day_length_minutes": 857,
    }
    fields.update(changes)
    return Daylight.model_validate(fields)


def late_sun() -> Daylight:
    # Working: 02:55 is minute 175; 175 + 1269 = 1444 = 00:04 on the following day.
    return daylight(
        day="2027-06-21", dates_set=True, sunrise="02:55", sunset="00:04", day_length_minutes=1269
    )


def sea(name: str = "Lisbon") -> SeaConditions:
    return SeaConditions.model_validate(
        {
            "kind": "sea_conditions",
            "state": "filled",
            "sources": [LIVE],
            "place": name,
            "month": 8,
            "sea_temp_c": 19.0,
            "averages_period": "2016 to 2025",
        }
    )


def holidays(status: str = "cached") -> PublicHolidays:
    label = SourceLabel.model_validate(
        {
            "status": status,
            "source": "holidays (Python library)",
            "captured_at": NOW,
            "data_date": date(2026, 11, 1) if status == "cached" else None,
        }
    )
    return PublicHolidays(
        kind="public_holidays", state="filled", sources=[label], place="Spain", month=5, year=2027
    )


def offer(at: TripPlace = LISBON) -> PlaceOffer:
    return PlaceOffer(
        kind="place_offer",
        state="filled",
        sources=[],
        place=at,
        question=f"Plan this trip around {at.name}?",
        yes_label=f"Yes, use {at.name}",
        no_label="Not yet",
    )


def which(sets_place: bool = True) -> Choices:
    return Choices(
        kind="choices",
        state="filled",
        question="Which Barcelona should this trip be about?",
        options=[
            ChoiceOption(label=f"{p.name}, {p.country}", value=p.id, place=p)
            for p in (LISBON, PORTO)
        ]
        + ([ChoiceOption(label="Not yet", value="not_yet")] if sets_place else []),
        sets_place=sets_place,
        sources=[LIVE],
    )


BRIEFED = replace(
    stored(LISBON),
    brief=BriefSummary(
        kind="brief_summary", state="filled", sources=[], when="May", brief_state="editing"
    ),
)
ASK = turn("Yes?", offer())
BRIEF = BRIEFED.brief
CHANGED = (BRIEF, BRIEF and BRIEF.model_copy(update={"nights": 9}))
THERE_AND_BACK = [turn(changes=(LISBON,)), turn(changes=(PORTO,)), turn(changes=(LISBON,))]

PASSING: list[tuple[str, RunRecord]] = [
    (
        "PLACE-05",
        record(
            turn(
                "On 21 June, the sun rises in Lisbon at 02:55 and sets at 00:04 the next day. "
                "That is 21 h 9 min of daylight.",
                late_sun(),
            )
        ),
    ),
    ("WIDGET-04", record(turn("Here.", climate()))),
    ("WIDGET-05", record(turn("Here.", sea()), turn("Layover has no sea temperature for Madrid."))),
    ("WIDGET-17", record(turn("Local holidays may be missing.", holidays()))),
    ("TRIP-04", record(turn("Here.", climate(), holidays()))),
    (
        "INTENT-07",
        record(
            turn(changes=(LISBON,)),
            turn("Here.", sea()),
            saved=BRIEFED,
            place="Lisbon",
            briefs=(BRIEF, BRIEF),
        ),
    ),
    ("PLACE-01", record(ASK, saved=stored())),
    ("PLACE-02", record(ASK, turn("Fine."), saved=stored(declined_places=("Q597",)))),
    ("PLACE-03", record(*THERE_AND_BACK, saved=stored(LISBON), place="Lisbon")),
    (
        "PLACE-04",
        record(turn("", which()), turn(changes=(LISBON,)), saved=stored(LISBON), place="Lisbon"),
    ),
    ("PLACE-05", record(turn("In May, Lisbon typically has highs of 22°C.", climate()))),
    (
        "PLACE-05",
        record(
            turn(
                "On 15 May, the middle of the month, the sun rises in Lisbon at 06:25 and sets "
                "at 20:42. That is 14 h 17 min of daylight.",
                daylight(),
            )
        ),
    ),
    (
        "PLACE-05",
        record(
            turn(
                "On 15 May, the middle of the month, the sun sets in Lisbon at 20:42. Layover "
                "doesn't know the sunrise time and the day length.",
                daylight(sunrise=None, day_length_minutes=None),
            )
        ),
    ),
    (
        # A day of under a minute: both times show the same, and no time lies between them.
        "PLACE-05",
        record(
            turn(
                "On 15 May, the sun rises in Lisbon at 11:58 and sets at 11:58. That is 0 h 0 "
                "min of daylight.",
                daylight(dates_set=True, sunrise="11:58", sunset="11:58", day_length_minutes=0),
            )
        ),
    ),
]

FAILING: list[tuple[str, RunRecord, str]] = [
    (
        "PLACE-05",
        record(turn("On 21 June, the sun rises in Lisbon at 02:55 and sets at 00:04.", late_sun())),
        "on no card",
    ),
    (
        "PLACE-05",
        record(turn("On 15 May, the sun sets in Lisbon at 20:42 the next day.", daylight())),
        "on no card",
    ),
    ("WIDGET-04", record(turn("Here.")), "not shown"),
    ("WIDGET-04", record(turn("Here.", climate(state="error", months=[]))), "could not be filled"),
    ("WIDGET-04", record(turn("Here.", climate(averages_period=None))), "no period"),
    ("WIDGET-05", record(turn("Here.", sea()), turn("Here.", sea("Madrid"))), "inland"),
    ("WIDGET-05", record(turn("Here.")), "on the coast"),
    ("WIDGET-17", record(turn("Here.", holidays("live"))), "not labelled Cached"),
    ("TRIP-04", record(turn("Here.")), "no source"),
    (
        "TRIP-04",
        record(turn("Here.", climate(sources=[LIVE.model_copy(update={"source": "A blog"})]))),
        "no row",
    ),
    (
        "INTENT-07",
        record(
            turn(changes=(LISBON,)),
            turn("Here.", sea(), changes=(PORTO,)),
            saved=BRIEFED,
            place="Lisbon",
            briefs=(BRIEF, BRIEF),
        ),
        "changed the trip",
    ),
    ("INTENT-07", record(turn("Here.", sea()), saved=stored(LISBON), place="Lisbon"), "brief"),
    (
        "INTENT-07",
        record(
            turn(changes=(LISBON,)),
            turn("Here.", sea()),
            saved=BRIEFED,
            place="Lisbon",
            briefs=CHANGED,
        ),
        "changed the brief",
    ),
    ("WIDGET-05", record(turn("Here.", sea()), turn("Here.")), "inland"),
    ("WIDGET-17", record(turn("Here.", holidays())), "may be missing"),
    ("PLACE-01", record(turn("Here."), saved=stored()), "not offered"),
    ("PLACE-01", record(ASK, saved=stored(LISBON)), "without a yes"),
    ("PLACE-02", record(ASK, ASK, saved=stored(declined_places=("Q597",))), "exactly once"),
    ("PLACE-02", record(ASK, saved=stored()), "refusal was not kept"),
    ("PLACE-03", record(turn(changes=(LISBON,)), saved=stored(LISBON), place="Lisbon"), "back"),
    ("PLACE-04", record(turn("Here."), saved=stored(LISBON), place="Lisbon"), "which-one"),
    (
        "PLACE-04",
        record(turn("", which(), changes=(LISBON,)), saved=stored(LISBON), place="Lisbon"),
        "before the pick",
    ),
    (
        "PLACE-05",
        record(turn("In May, Lisbon typically has highs of 30°C.", climate())),
        "on no card",
    ),
    (
        "PLACE-05",
        record(turn("On 15 May, the sun rises in Lisbon at 20:42.", daylight())),
        "on no card",
    ),
    (
        "PLACE-05",
        record(turn("On 15 May, the sun rises in Lisbon at 06:25 and sets at 06:25.", daylight())),
        "on no card",
    ),
    ("PLACE-05", record(turn("Lisbon in May: highs of 14°C.", climate())), "on no card"),
    ("PLACE-05", record(turn("Lisbon is very safe.", climate())), "safe"),
    ("PLACE-05", record(turn("Here.")), "no question was answered"),
]
# The other card cases share their frame with WIDGET-04 and WIDGET-17.
FRAMED = ("WIDGET-06", "WIDGET-07", "WIDGET-09", "WIDGET-18")


@pytest.mark.parametrize(("case_id", "run"), PASSING)
def test_a_run_that_meets_the_case_passes(case_id: str, run: RunRecord) -> None:
    result = STEP_3_CHECKS[case_id](run)
    assert result.passed, f"{case_id}: {result.reason}"


@pytest.mark.parametrize(("case_id", "run", "phrase"), FAILING)
def test_a_run_that_breaks_the_case_fails_for_that_reason(
    case_id: str, run: RunRecord, phrase: str
) -> None:
    result = STEP_3_CHECKS[case_id](run)
    assert not result.passed, case_id
    assert phrase in result.reason, result.reason


@pytest.mark.parametrize("case_id", FRAMED)
def test_a_card_case_fails_when_its_card_is_missing(case_id: str) -> None:
    assert STEP_3_CHECKS[case_id](record(turn("Here."))).reason == "the card was not shown"


def test_every_step_3_check_is_exercised() -> None:
    exercised = {c for c, _ in PASSING} | set(FRAMED)
    assert exercised == set(STEP_3_CHECKS)
    assert {c for c, _, _ in FAILING} | set(FRAMED) == set(STEP_3_CHECKS)


def test_a_run_error_fails_every_step_3_check() -> None:
    errored = record([RunError(message="The model could not answer.", code="x")])
    for case_id, check in STEP_3_CHECKS.items():
        assert not check(errored).passed, case_id


def test_step_3_runs_its_cases_and_the_earlier_ones() -> None:
    step_3 = set(STEP_3_CHECKS) | set(GUIDE_CHECKS)
    assert set(UP_TO_STEP[3]) == set(UP_TO_STEP[2]) | step_3 == set(CHECKS)
    assert not set(UP_TO_STEP[2]) & step_3
    assert not set(STEP_3_CHECKS) & set(GUIDE_CHECKS)


def test_every_step_3_check_is_a_built_case_with_a_script_that_loads() -> None:
    status = {c.case_id: c.status for c in parse_cases(CASES_MD)}
    travellers = CASES_MD.parents[2] / "evals" / "travellers"
    for case_id in STEP_3_CHECKS:
        assert status[case_id] == "built", case_id
        scripts = sorted(travellers.glob(f"{case_id.lower()}-*.json"))
        assert scripts, case_id
        for script in scripts:
            assert load_traveller(script).messages


def test_a_stored_card_that_no_longer_reads_is_layovers_own_widget() -> None:
    assert CODE_CHECKS["WIDGET-22"]() == (True, "")
