"""The step 2 evaluation runner (PR E2, Task 4), with no model, no database and no network.

Expected failure before the code exists: `app.evals.step2` and `app.evals.trips` cannot be
imported. Every test uses a fake driver, a fake `month_spend` or a fake chat, so none spends money.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.contract.chat import (
    ChatEvent,
    RunFinished,
    RunStarted,
    TripCreated,
    TripCreatedValue,
    UserMessage,
)
from app.evals.checks import CheckResult, RunRecord
from app.evals.step2 import (
    HAIKU,
    SONNET,
    Job,
    JobResult,
    Step2Outcome,
    TripRun,
    build_plan,
    render_report,
    run_step2,
)
from app.evals.travellers import ScriptedTraveller
from app.evals.trips import drive_script
from app.trips.store import StoredTrip, new_trip_id

pytestmark = pytest.mark.anyio

OK = ScriptedTraveller(messages=["ok"])
BAD = ScriptedTraveller(messages=["bad"])
CAP = 20_000_000  # micro-USD: $20, the limit the settings default to


def checks(record: RunRecord) -> CheckResult:
    return CheckResult(record.sent != ("bad",), "")


def run_of(job: Job, calls: int = 2, cost: int = 1000) -> TripRun:
    row = {
        "model": f"anthropic:{job.model}",
        "status": "settled",
        "input_tokens": 100,
        "output_tokens": 50,
        "cost_micro_usd": cost,
    }
    record = RunRecord(
        events=[], trip=None, queries=[], llm_calls=[row] * calls, sent=tuple(job.script.messages)
    )
    return TripRun(record=record, seconds=1.0)


class FakeDriver:
    def __init__(
        self, refuse_from: int | None = None, on_call: Any = None, cost: int = 1000
    ) -> None:
        self.cost = cost
        self.jobs: list[Job] = []
        self.refuse_from = refuse_from
        self.on_call = on_call

    async def __call__(self, job: Job) -> TripRun:
        if self.on_call:
            self.on_call()
        self.jobs.append(job)
        done = run_of(job, cost=self.cost)
        if self.refuse_from is not None and len(self.jobs) > self.refuse_from:
            return TripRun(record=done.record, seconds=0.0, refused=True)
        return done


def two_cases(models: tuple[str, ...] = (HAIKU,)) -> Any:
    return build_plan(
        {"INTENT-02": [("intent-02-a.json", OK)], "INTENT-03": [("intent-03-a.json", OK)]},
        models=models,
        runs=3,
    )


def month(spent: int) -> Any:
    async def month_spent() -> int:
        return spent

    return month_spent


async def go(plan: Any, driver: Any, spent: int = 0) -> tuple[Step2Outcome, list[str]]:
    lines: list[str] = []
    outcome = await run_step2(
        plan,
        driver,
        month_spent=month(spent),
        cap_micro=CAP,
        max_tokens=1024,
        out=lines.append,
        checks={"INTENT-02": checks, "INTENT-03": checks},
    )
    return outcome, lines


async def test_size_and_estimate_are_printed_before_any_call() -> None:
    lines: list[str] = []
    seen: list[str] = []

    def on_call() -> None:
        seen.extend(lines)

    driver = FakeDriver(on_call=on_call)
    plan = two_cases()
    await run_step2(
        plan,
        driver,
        month_spent=month(0),
        cap_micro=CAP,
        max_tokens=1024,
        out=lines.append,
        checks={"INTENT-02": checks, "INTENT-03": checks},
    )
    # 2 cases x 1 script x 3 runs x 1 model x 2 designs
    assert any(line.startswith("Trip set: 12 trips") for line in seen)
    assert any(line.startswith("Estimate before the trial (upper bound") for line in seen)


async def test_no_call_when_the_estimate_passes_the_month() -> None:
    driver = FakeDriver()
    outcome, lines = await go(two_cases(), driver, spent=CAP - 1)
    assert driver.jobs == []
    assert outcome.status == "not run"
    assert any("nothing was run" in line for line in lines)


async def test_stops_after_the_trial_when_the_measured_estimate_does_not_fit() -> None:
    """The trial runs (one trip per model and design), then the measured estimate says no."""
    driver = FakeDriver(cost=8000)
    plan = two_cases()
    # Working: the trial's upper bound is 2 trips x 1 message x 6 calls x 10560 micro-USD = 126720.
    # A call reserves 8000 prompt tokens at 1 USD per million (the long-prompt long-lifetime
    # cache-write rate, the highest Haiku rate) = 8000, plus 1024 output tokens at 2.50 USD per
    # million = 2560. The measured full set is 12 trips x 1 message x 2 calls x 8000 = 192000.
    # Room of 150000 fits the first only. Source: app/llm/prices.py (Haiku), the fake driver's rows.
    outcome, lines = await go(plan, driver, spent=CAP - 150_000)
    assert len(driver.jobs) == 2
    assert outcome.results == []
    assert outcome.status == "not run"
    assert len(outcome.trial) == 2
    assert any("nothing more was run" in line for line in lines)


async def test_partial_report_names_the_missing_runs() -> None:
    plan = two_cases()
    # 2 trial trips pass, then 3 full jobs, then the next is refused.
    driver = FakeDriver(refuse_from=5)
    outcome, _ = await go(plan, driver)
    assert outcome.status == "partial"
    assert len(outcome.results) == 3
    assert len(outcome.missing) == 12 - 3
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Status: partial" in text
    first = outcome.missing[0]
    assert f"`{first.case_id}` {first.design} {first.model} run {first.run_index + 1}" in text


async def test_model_calls_and_trips_run_are_counted() -> None:
    outcome, _ = await go(two_cases(), FakeDriver())
    # 12 full trips + 2 trial trips (one per design), 2 model calls each
    assert outcome.trips_run == 14
    assert outcome.model_calls == 28
    assert outcome.status == "complete"


def result(job: Job, passed: bool, seconds: float, tin: int, tout: int, cost: int) -> JobResult:
    return JobResult(job, passed, "", seconds, tin, tout, cost, 2)


def test_report_numbers_come_from_results() -> None:
    plan = two_cases()
    results: list[JobResult] = []
    for job in plan.jobs:
        team = job.design == "team"
        # team: 1, 2, 3 s per run; baseline: 4, 5, 6 s per run
        seconds = float(job.run_index + (1 if team else 4))
        # baseline INTENT-02 fails its first run
        passed = not (
            job.design == "baseline" and job.case_id == "INTENT-02" and job.run_index == 0
        )
        results.append(
            result(
                job,
                passed,
                seconds,
                1000 if team else 2000,
                200 if team else 400,
                3000 if team else 5000,
            )
        )
    outcome = Step2Outcome(plan=plan, results=results, trial=[], missing=[], status="complete")
    text = render_report(outcome, date="D", commit="C", command="X")
    # Working: team 6 trips x 3000 = 18000 micro-USD = $0.0180; baseline 6 x 5000 = 30000 =
    # $0.0300; total $0.0480. Median seconds: team 1,1,2,2,3,3 -> 2.0; baseline 4,4,5,5,6,6 -> 5.0.
    # Calls: 12 trips x 2 = 24. Source: the numbers above, written by hand.
    expected = """## claude-haiku-5-5

| Case | Team passes | Baseline passes |
|---|---|---|
| `INTENT-02` | 3/3 | 2/3 |
| `INTENT-03` | 3/3 | 3/3 |

| Design | Trips | Median time per trip | Tokens in per trip | Tokens out per trip | Cost |
|---|---|---|---|---|---|
| team | 6 | 2.0 s | 1000 | 200 | $0.0180 |
| baseline | 6 | 5.0 s | 2000 | 400 | $0.0300 |
"""
    assert expected in text
    assert "Model calls: 24" in text
    assert "Total cost: $0.0480" in text
    assert "Status: complete" in text


async def fake_chat_factory(log: list[UserMessage], trips: list[str]) -> Any:
    def chat(trip_id: str | None, message: UserMessage, run_id: str) -> AsyncIterator[ChatEvent]:
        async def events() -> AsyncIterator[ChatEvent]:
            log.append(message)
            thread = trip_id or new_trip_id()
            yield RunStarted(thread_id=thread, run_id=run_id)
            if trip_id is None:
                trips.append(thread)
                yield TripCreated(name="trip_created", value=TripCreatedValue(trip_id=thread))
            yield RunFinished(thread_id=thread, run_id=run_id)

        return events()

    return chat


async def test_each_run_uses_fresh_message_ids() -> None:
    log: list[UserMessage] = []
    trips: list[str] = []
    chat = await fake_chat_factory(log, trips)

    async def load(trip_id: str) -> StoredTrip | None:
        return StoredTrip(id=trip_id, messages=[], brief=None, departure=None)

    script = ScriptedTraveller(messages=["first", "second"])
    one = await drive_script(chat, load, script)
    two = await drive_script(chat, load, script)
    ids = [m.id for m in log]
    assert len(ids) == 4
    assert len(set(ids)) == 4
    assert all(uuid.UUID(i).version == 4 for i in ids)
    assert len(trips) == 2  # two runs of one case make two trips
    assert one.trip_id != two.trip_id
    assert one.sent == ("first", "second")


def test_models_are_haiku_then_sonnet() -> None:
    plan = two_cases((HAIKU, SONNET))
    assert [j.model for j in plan.jobs[:1]] == [HAIKU]
    assert plan.jobs[-1].model == SONNET
