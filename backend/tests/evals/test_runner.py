"""The step 2 evaluation runner (PR E2, Task 4), with no model, no database and no network.

Expected failure before the code exists: `app.evals.step2` and `app.evals.trips` cannot be
imported. Every test uses a fake driver, a fake `month_spend` or a fake chat, so none spends money.
"""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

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
    TOKENS_NOTE,
    Job,
    JobResult,
    Step2Outcome,
    TripRun,
    _result,
    build_plan,
    estimate_before_trial_micro,
    measured_micro,
    render_report,
    run_step2,
)
from app.evals.travellers import ScriptedTraveller
from app.evals.trips import RealDriver, drive_script, pass_settings, seed_month_spend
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


async def go(
    plan: Any, driver: Any, spent: int = 0, cap: int = CAP, max_calls: int = 6
) -> tuple[Step2Outcome, list[str]]:
    lines: list[str] = []
    outcome = await run_step2(
        plan,
        driver,
        month_spent=month(spent),
        cap_micro=cap,
        max_tokens=1024,
        max_calls=max_calls,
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
        max_calls=6,
        out=lines.append,
        checks={"INTENT-02": checks, "INTENT-03": checks},
    )
    # 2 cases x 1 script x 3 runs x 1 model x 2 designs
    assert any(line.startswith("Trip set: 12 trips") for line in seen)
    assert any(line.startswith("Estimate before the trial (assumed prompt size") for line in seen)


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
    outcome, lines = await go(plan, driver)
    assert outcome.status == "partial"
    assert len(outcome.results) == 3
    # The console and the report agree: 8 never ran (the refused one is counted on its own).
    assert any("(8 not run)" in line for line in lines)
    # 12 jobs: 3 scored, the 4th was refused (it has its own heading), 8 never ran.
    assert len(outcome.missing) == 12 - 3 - 1
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Status: partial" in text
    refused_part, not_run_part = text.split("## Not run")
    assert "## Stopped or refused (partly ran)" in refused_part
    # Working: 2 trial + 3 scored + 1 refused = 6 trips run. Source: the driver above.
    assert "Trips run: 6" in text
    assert "The trial's 2 trips and 1 stopped or refused trips count" in text
    refused_job = outcome.refused[0].job
    assert refused_job.label() in refused_part
    assert refused_job.label() not in not_run_part
    first = outcome.missing[0]
    assert first.label() in not_run_part


async def test_the_report_carries_the_gateways_month_after_the_run() -> None:
    """A trip cut off by Ctrl+C or SIGTERM leaves no result, so its cost is missing from "Total
    cost". The gateway's own ledger still has it: the report gives that figure too.
    Working: the fake month reads 1,234,000 micro-USD = $1.2340. Source: month() below."""
    outcome, _ = await go(two_cases(), FakeDriver(), spent=1_234_000)
    assert outcome.spent_after_micro == 1_234_000
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Month's spend after this run, from the gateway's ledger: $1.2340" in text


def test_the_report_says_when_the_gateways_month_was_not_read() -> None:
    plan = two_cases()
    outcome = Step2Outcome(plan=plan, results=[], trial=[], missing=[], status="not run")
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Month's spend after this run, from the gateway's ledger: not read" in text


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


def test_the_report_says_baseline_input_tokens_include_web_search_results() -> None:
    """One fixed line under the cost tables (task 1 review, M3): the baseline reads its search
    results through the MCP tool result, the team's search step shows none to a model."""
    plan = two_cases()
    results = [JobResult(j, True, "", 1.0, 100, 10, 0, 2) for j in plan.jobs]
    outcome = Step2Outcome(plan=plan, results=results, trial=[], missing=[], status="complete")
    text = render_report(outcome, date="D", commit="C", command="X")
    assert text.count(TOKENS_NOTE) == 1
    assert (
        text.index("| baseline | 6 |") < text.index(TOKENS_NOTE) < text.index("## Why runs failed")
    )


def test_the_report_says_why_runs_failed() -> None:
    """Each failure's reason, from its check, counted per model, design, case and script, so a
    0/3 row can be read without running anything again."""
    plan = two_cases()
    results = []
    for job in plan.jobs:
        reason = ""
        if job.design == "baseline" and job.case_id == "INTENT-02":
            reason = "no answer" if job.run_index < 2 else "the run ended in an error"
        results.append(JobResult(job, not reason, reason, 1.0, 0, 0, 0, 2))
    outcome = Step2Outcome(plan=plan, results=results, trial=[], missing=[], status="complete")
    text = render_report(outcome, date="D", commit="C", command="X")
    # Working: baseline INTENT-02 runs 1 and 2 fail with "no answer", run 3 with "the run ended
    # in an error"; every other run passes and is not listed. Source: the results above.
    expected = """## Why runs failed

| Model | Design | Case | Script | Reason | Runs |
|---|---|---|---|---|---|
| claude-haiku-5-5 | baseline | `INTENT-02` | intent-02-a.json | no answer | 2 |
| claude-haiku-5-5 | baseline | `INTENT-02` | intent-02-a.json | the run ended in an error | 1 |
"""
    assert expected in text


def test_a_report_with_no_failure_says_so() -> None:
    plan = two_cases()
    results = [JobResult(j, True, "", 1.0, 0, 0, 0, 2) for j in plan.jobs]
    outcome = Step2Outcome(plan=plan, results=results, trial=[], missing=[], status="complete")
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "## Why runs failed\n\nNo scored run failed." in text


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


# Working for the gates below: a Haiku call's ceiling is 10560 micro-USD (8000 prompt tokens at
# 1 USD per million, plus 1024 output tokens at 2.50 USD per million: 8000 + 2560).
# Each trial trip is 1 message x 6 calls = 6 calls: 63360 micro-USD. Each trip is checked alone
# (owner, 9 Dec 2026: "Each trial trip alone (Recommended)"), and the two trips make 126720.
# Source: app/llm/prices.py (Haiku, long-prompt rates), and ceiling() in app/llm/core/prices.py.
TRIAL_TRIP_ESTIMATE = 63_360


async def test_the_trial_gate_runs_a_trip_when_it_fits_exactly_and_not_one_micro_usd_over() -> None:
    fits, _ = await go(two_cases(), FakeDriver(), spent=CAP - TRIAL_TRIP_ESTIMATE)
    assert len(fits.trial) == 2
    driver = FakeDriver()
    over, _ = await go(two_cases(), driver, spent=CAP - TRIAL_TRIP_ESTIMATE + 1)
    assert driver.jobs == []
    assert over.status == "not run"


def longest_plan() -> Any:
    """One script of 8 messages, on both models and both designs: the trial is 4 trips of 8."""
    eight = ScriptedTraveller(messages=[f"m{i}" for i in range(8)])
    return build_plan({"INTENT-02": [("intent-02-a.json", eight)]}, models=(HAIKU, SONNET), runs=3)


# Working for the two tests below (13 calls per message, 1024 output tokens, 8000 prompt tokens):
# a Haiku call reserves 10560 micro-USD (8000 x 1 + 1024 x 2.50), so a Haiku message is
# 13 x 10560 = 137,280 and an 8-message Haiku trip is 1,098,240 ($1.0982).
# A Sonnet call reserves 42240 micro-USD (8000 x 4, the 1-hour cache-write rate, the highest, plus
# 1024 x 10), so a message is 13 x 42240 = 549,120 and an 8-message trip is 4,392,960 ($4.3930).
# The four trial trips together: 2 x 1,098,240 + 2 x 4,392,960 = 10,982,400 ($10.98).
# Source: app/llm/prices.py (Haiku, Sonnet), and ceiling() in app/llm/core/prices.py.
async def test_the_trial_runs_when_each_trip_fits_though_the_four_together_do_not() -> None:
    """With $9.80 spent and a $20 limit: the four together are 9,800,000 + 10,982,400 = 20,782,400,
    over the limit (the old check refused), but the largest single trip is 9,800,000 + 4,392,960 =
    14,192,960, under it. So all 4 trial trips run."""
    driver = FakeDriver()
    outcome, _ = await go(longest_plan(), driver, spent=9_800_000, max_calls=13)
    assert len(outcome.trial) == 4
    # Working: 4 trial trips + 3 runs x 4 passes (2 models x 2 designs) x 1 script = 12 = 16 trips.
    # Source: longest_plan() above.
    assert len(driver.jobs) == 16
    assert outcome.note == ""


async def test_a_trial_trip_that_does_not_fit_stops_the_run() -> None:
    """With $16.00 spent: a Haiku trip is 16,000,000 + 1,098,240 = 17,098,240, which fits, so both
    Haiku trips run. The first Sonnet trip is 16,000,000 + 4,392,960 = 20,392,960, over the
    $20 limit: it is not run, nothing more runs, and the note names that trip."""
    driver = FakeDriver()
    outcome, lines = await go(longest_plan(), driver, spent=16_000_000, max_calls=13)
    assert [(j.model, j.design) for j in driver.jobs] == [(HAIKU, "team"), (HAIKU, "baseline")]
    assert len(outcome.trial) == 2
    assert outcome.results == []
    assert outcome.status == "not run"
    assert outcome.note == (
        "a trial trip does not fit the month (`INTENT-02` team claude-sonnet-5-5 run 1)"
    )
    assert any("nothing more was run" in line for line in lines)


async def test_a_full_month_runs_no_trial() -> None:
    """The month is at the limit: the first trip's own estimate (63,360) passes it. Nothing runs
    and nothing is spent."""
    driver = FakeDriver()
    outcome, _ = await go(two_cases(), driver, spent=CAP)
    assert driver.jobs == []
    assert outcome.trial == []
    assert outcome.cost_micro == 0
    assert outcome.status == "not run"


async def test_the_whole_sets_worst_case_is_still_printed_as_information() -> None:
    """The line before the trial keeps its label, and the trial's own worst case is printed beside
    it as information only. Working: 4 trips = 10,982,400 micro-USD = $10.9824 (see above).
    Source: longest_plan() and the prices in app/llm/prices.py."""
    _, lines = await go(longest_plan(), FakeDriver(), spent=9_800_000, max_calls=13)
    assert any(line.startswith("Estimate before the trial (assumed prompt size") for line in lines)
    assert (
        "The trial's worst case, all 4 trips together: $10.9824 "
        "(information only: each trip is checked alone, with the month read fresh before it)"
    ) in lines


async def test_a_trial_trip_is_refused_when_the_trips_before_it_used_the_room() -> None:
    """The month rises between trial trips: the first trip's own spend counts in the second's check.
    Working: a Haiku trip (1 message, 6 calls) is 63,360. Readings: the start 0, before trip 1: 0
    (0 + 63,360 fits), before trip 2: CAP - 63,360 + 1 (that + 63,360 = CAP + 1, over). Trip 2 is
    not run. Source: the Haiku ceiling in app/llm/prices.py, 6 x 10,560."""
    readings = iter([0, 0, CAP - TRIAL_TRIP_ESTIMATE + 1])

    async def month_spent() -> int:
        return next(readings, CAP)

    driver = FakeDriver()
    outcome = await run_step2(
        two_cases(),
        driver,
        month_spent=month_spent,
        cap_micro=CAP,
        max_tokens=1024,
        max_calls=6,
        out=lambda _line: None,
        checks={"INTENT-02": checks, "INTENT-03": checks},
    )
    assert len(driver.jobs) == 1
    assert len(outcome.trial) == 1
    assert outcome.note.startswith("a trial trip does not fit the month (")
    assert outcome.status == "not run"


async def test_the_measured_gate_runs_when_it_fits_exactly_and_not_one_micro_usd_over() -> None:
    # Measured: 12 trips x 1 message x 2 calls x 8000 micro-USD = 192000 (the trial bound, 126720,
    # fits under it). The fake month is fixed, so spend + estimate = CAP exactly, or CAP + 1.
    fits, _ = await go(two_cases(), FakeDriver(cost=8000), spent=CAP - 192_000)
    assert fits.status == "complete"
    over, lines = await go(two_cases(), FakeDriver(cost=8000), spent=CAP - 191_999)
    assert over.status == "not run"
    assert len(over.trial) == 2
    assert over.results == []
    # The limit that would fit is spent + estimate = CAP + 1, to be taken to the owner.
    assert over.needed_limit_micro == CAP + 1
    assert any("$20.0001 would fit" in line for line in lines)


async def test_a_refusal_in_the_trial_stops_everything() -> None:
    driver = FakeDriver(refuse_from=0)
    outcome, _ = await go(two_cases(), driver)
    assert len(driver.jobs) == 1
    assert outcome.status == "not run"
    assert outcome.note == "refused in the trial"
    assert len(outcome.refused) == 1  # counted, not scored


async def test_a_trial_that_sent_too_few_messages_stops_with_the_reason() -> None:
    class Short(FakeDriver):
        async def __call__(self, job: Job) -> TripRun:
            self.jobs.append(job)
            done = run_of(job)
            record = RunRecord(
                events=[], trip=None, queries=[], llm_calls=done.record.llm_calls, sent=()
            )
            return TripRun(record, 1.0)

    driver = Short()
    outcome, lines = await go(two_cases(), driver)
    assert len(driver.jobs) == 1
    assert "sent too few messages" in outcome.note
    assert any("nothing more was run" in line for line in lines)


def test_the_estimate_divides_by_the_messages_actually_sent() -> None:
    # A script of 1 message and 1 answer (2 at most). The trial sent 1 (Layover had the answer
    # already) and cost 2000. Per message sent: 2000. A pass sends up to 2 x 6 jobs = 12 messages:
    # 24000 per pass, 2 passes (team, baseline) = 48000. Dividing by the script's 2 gives 24000.
    script = ScriptedTraveller(messages=["ok"], answers={"origin": "x"})
    plan = build_plan({"INTENT-02": [("a.json", script)]}, models=(HAIKU,), runs=6)
    trial = [JobResult(j, True, "", 1.0, 0, 0, 2000, 2, sent=1) for j in plan.trial_jobs()]
    assert measured_micro(trial, plan.jobs) == 48_000


async def test_any_exception_ends_as_partial_with_the_results_so_far() -> None:
    class Crash(FakeDriver):
        async def __call__(self, job: Job) -> TripRun:
            if len(self.jobs) == 5:
                raise RuntimeError("boom")
            return await super().__call__(job)

    outcome, lines = await go(two_cases(), Crash())
    assert outcome.status == "partial"
    assert len(outcome.results) == 3
    assert len(outcome.missing) == 9
    assert outcome.note == "stopped by RuntimeError"
    assert any(line.startswith("Cost of this run so far") for line in lines)


def test_the_report_shows_the_limit_and_the_given_spend_and_the_unscored_trips() -> None:
    plan = two_cases()
    outcome = Step2Outcome(
        plan=plan, results=[], trial=[], missing=[], status="not run",
        spent_before_micro=12_500_000, limit_micro=25_000_000,
    )  # fmt: skip
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Monthly limit used: $25.0000" in text
    assert "Month's spend before this run (as given): $12.5000" in text
    assert "not scored" in text


def test_the_estimate_before_the_trial_uses_the_gateways_call_limit() -> None:
    plan = two_cases()
    one = estimate_before_trial_micro(plan.trial_jobs(), 1024, 1)
    assert estimate_before_trial_micro(plan.trial_jobs(), 1024, 13) == 13 * one


def test_each_pass_sets_every_role_to_one_model() -> None:
    settings = pass_settings("postgresql+psycopg://a:b@h/d", SONNET, "baseline", 7)
    assert {settings.classifier_model, settings.brief_model, settings.comparison_model} == {SONNET}
    assert settings.agent_design == "baseline"
    assert settings.chat_mode == "agents"
    # 7 is not the default ($20), so a dropped limit can't hide behind the default.
    assert settings.llm_monthly_budget_usd == 7
    assert settings.llm_daily_budget_usd == 7


async def test_the_driver_counts_a_reservation_refusal() -> None:
    from types import SimpleNamespace

    from app.llm.core.budget import BudgetExhausted

    async def refuse(*args: Any, **kwargs: Any) -> int:
        raise BudgetExhausted

    meter = SimpleNamespace(reserve=refuse)

    async def gateway(role: str) -> Any:
        return SimpleNamespace(meter=meter)

    models = SimpleNamespace(gateway=gateway)
    driver = RealDriver("postgresql+psycopg://a:b@h/d", Path("x.json"), 20)
    driver._watch_refusals(models)
    gw = await models.gateway("brief")
    with pytest.raises(BudgetExhausted):
        await gw.meter.reserve()
    assert driver.refusals == 1


@pytest.mark.parametrize("left", [1000, 0])
async def test_the_gateway_itself_refuses_past_the_seeded_limit(
    db_session: AsyncSession, left: int
) -> None:
    """Seeding the given spend means the gateway's monthly check sees it (C1): with 1000 micro-USD
    left its cap for the day is 1000, and with none left it refuses before sending anything."""
    from datetime import date

    from app.agents.models import AgentModels, MonthlyBudgetExhausted

    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    today = date(2026, 12, 15)
    settings = pass_settings("postgresql+psycopg://a:b@h/d", HAIKU, "team", 20)
    models = AgentModels(settings, lambda: sessions, today=lambda: today)
    async with sessions() as session:
        await seed_month_spend(session, today, CAP - left)
    if left == 0:
        with pytest.raises(MonthlyBudgetExhausted):
            await models.gateway("brief")
    else:
        assert (await models.gateway("brief")).meter.cap == left


def test_a_real_run_needs_the_given_spend_and_refuses_a_negative_one() -> None:
    from app.evals.runner import main

    with pytest.raises(SystemExit):
        main(["--step", "2"])
    with pytest.raises(SystemExit):
        main(["--step", "2", "--already-spent-usd", "-1", "--dry-run"])


# ---- Fix round 2: a test for each money gate that a mutation had broken without notice ----


class FakeRealDriver:
    """What `run_real` builds in place of `RealDriver`: records the order of its calls."""

    log: list[str] = []  # noqa: RUF012

    def __init__(self, url: str, recording: Path, cap: Any) -> None:
        self.cap = cap

    async def seed(self, micro: int) -> None:
        FakeRealDriver.log.append(f"seed {micro}")

    async def month_spent(self) -> int:
        return 0

    async def __call__(self, job: Job) -> TripRun:
        FakeRealDriver.log.append("trip")
        return run_of(job)

    async def aclose(self) -> None:
        FakeRealDriver.log.append("close")


@contextmanager
def fake_database() -> Iterator[str]:
    yield "postgresql+psycopg://a:b@h/d"


async def test_run_real_seeds_the_given_spend_before_the_first_trip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.evals.step2 import run_real

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    FakeRealDriver.log = []
    reports: list[str] = []
    code = await run_real(
        two_cases(),
        already_spent_micro=12_345_678,
        cap_usd=Decimal(20),
        max_tokens=1024,
        max_calls=6,
        command="X",
        write_report=reports.append,
        database=fake_database,
        make_driver=FakeRealDriver,
    )
    assert code == 0
    assert FakeRealDriver.log[0] == "seed 12345678"
    assert "trip" in FakeRealDriver.log
    assert FakeRealDriver.log[-1] == "close"
    assert len(reports) == 1


async def test_an_interrupt_still_writes_the_partial_report_and_is_raised_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.evals.step2 import run_real

    class Interrupted(FakeRealDriver):
        async def __call__(self, job: Job) -> TripRun:
            if FakeRealDriver.log.count("trip") == 5:
                raise asyncio.CancelledError  # what Ctrl+C is under asyncio.run
            return await super().__call__(job)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    FakeRealDriver.log = []
    reports: list[str] = []
    with pytest.raises(asyncio.CancelledError):
        await run_real(
            two_cases(),
            already_spent_micro=0,
            cap_usd=Decimal(20),
            max_tokens=1024,
            max_calls=6,
            command="X",
            write_report=reports.append,
            database=fake_database,
            make_driver=Interrupted,
        )
    assert len(reports) == 1
    assert "Status: partial" in reports[0]
    assert FakeRealDriver.log[-1] == "close"


def test_sigterm_becomes_a_system_exit_and_the_old_handler_comes_back() -> None:
    """`docker stop` or a CI cancel sends SIGTERM: the default would end the process with no
    cleanup, leaving the database container running. As a `SystemExit` it runs the `finally`."""
    from app.evals.step2 import sigterm_exits

    before = signal.getsignal(signal.SIGTERM)

    def terminated() -> None:
        with sigterm_exits():
            assert signal.getsignal(signal.SIGTERM) is not before
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(1)  # the handler runs at the next line of Python: this ends early

    with pytest.raises(SystemExit):
        terminated()
    assert signal.getsignal(signal.SIGTERM) is before


async def test_a_terminate_signal_still_stops_the_database_and_writes_the_partial_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.evals.step2 import run_real

    class Terminated(FakeRealDriver):
        async def __call__(self, job: Job) -> TripRun:
            if FakeRealDriver.log.count("trip") == 5:
                os.kill(os.getpid(), signal.SIGTERM)
            return await super().__call__(job)

    stopped: list[str] = []

    @contextmanager
    def database() -> Iterator[str]:
        try:
            yield "postgresql+psycopg://a:b@h/d"
        finally:
            stopped.append("container stopped")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    FakeRealDriver.log = []
    reports: list[str] = []
    before = signal.getsignal(signal.SIGTERM)
    with pytest.raises(SystemExit):
        await run_real(
            two_cases(),
            already_spent_micro=0,
            cap_usd=Decimal(20),
            max_tokens=1024,
            max_calls=6,
            command="X",
            write_report=reports.append,
            database=database,
            make_driver=Terminated,
        )
    assert stopped == ["container stopped"]
    assert len(reports) == 1
    assert "Status: partial" in reports[0]
    assert signal.getsignal(signal.SIGTERM) is before


@pytest.mark.parametrize("error", [asyncio.CancelledError, KeyboardInterrupt])
async def test_run_step2_marks_an_interrupt_partial_and_raises_it_again(error: Any) -> None:
    class Stops(FakeDriver):
        async def __call__(self, job: Job) -> TripRun:
            if len(self.jobs) == 4:
                raise error
            return await super().__call__(job)

    held: list[Step2Outcome] = []
    with pytest.raises(error):
        await run_step2(
            two_cases(),
            Stops(),
            month_spent=month(0),
            cap_micro=CAP,
            max_tokens=1024,
            max_calls=6,
            out=lambda _line: None,
            checks={"INTENT-02": checks, "INTENT-03": checks},
            holder=held,
        )
    assert held[0].status == "partial"
    assert len(held[0].results) == 2


def make_driver_with_a_fake_trip(
    monkeypatch: pytest.MonkeyPatch, sessions: Any, refuse: bool
) -> Any:
    from app.evals import trips

    driver = RealDriver("postgresql+psycopg://a:b@h/d", Path("x.json"), 20)
    driver._passes[(HAIKU, "team")] = (sessions, object(), [], object())

    async def fake_drive(chat: Any, load: Any, script: Any) -> Any:
        if refuse:
            driver.refusals += 1
        return trips.Driven(events=[], sent=("x",), trip_id=None, trip=None)

    monkeypatch.setattr(trips, "drive_script", fake_drive)
    return driver


@pytest.mark.parametrize("refused", [True, False])
async def test_the_driver_reports_a_trip_as_refused_when_the_gateway_refused(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, refused: bool
) -> None:
    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    driver = make_driver_with_a_fake_trip(monkeypatch, sessions, refused)
    job = Job("INTENT-02", "a.json", OK, "team", HAIKU, 0)
    assert (await driver(job)).refused is refused


async def test_a_monthly_refusal_is_counted_too() -> None:
    from datetime import date
    from types import SimpleNamespace

    from app.agents.models import MonthlyBudgetExhausted

    async def refuse(role: str) -> Any:
        raise MonthlyBudgetExhausted(date(2026, 12, 15))

    models = SimpleNamespace(gateway=refuse)
    driver = RealDriver("postgresql+psycopg://a:b@h/d", Path("x.json"), 20)
    driver._watch_refusals(models)
    with pytest.raises(MonthlyBudgetExhausted):
        await models.gateway("brief")
    assert driver.refusals == 1


def errored_run(job: Job, calls: int = 2) -> TripRun:
    """A trip that sent every opening message of its script, then ended in RUN_ERROR."""
    from app.contract.chat import RunError

    done = run_of(job, calls=calls)
    record = RunRecord(
        events=[RunError(message="x", code="run_failed")],
        trip=None,
        queries=[],
        llm_calls=done.record.llm_calls,
        sent=done.record.sent,
    )
    return TripRun(record, 1.0)


async def test_an_errored_trial_trip_still_gives_the_estimate() -> None:
    """The baseline can end a trip in an error (for example, the model gives the `brief` outcome
    without calling `update_brief`). That is a result to score, and its calls were measured, so the
    trial goes on.
    Working: two_cases() is 2 cases x 3 runs x 1 model x 2 designs = 12 jobs of 1 message each.
    Each trial trip makes 2 calls at 1000 micro-USD = 2000 for 1 message sent. Per pass: 6 messages
    x 2000 = 12000; 2 passes (team, baseline) = 24000 micro-USD, which prints as $0.0240.
    Source: run_of() and FakeDriver's cost (1000) above; measured_micro()'s rule, per message sent.
    """

    class Errors(FakeDriver):
        async def __call__(self, job: Job) -> TripRun:
            self.jobs.append(job)
            return errored_run(job)

    driver = Errors()
    outcome, lines = await go(two_cases(), driver)
    assert outcome.status == "complete"
    assert len(outcome.results) == 12
    assert all(r.errored for r in outcome.results)
    assert any("Measured estimate: $0.0240" in line for line in lines)
    assert any("ended in an error" in line and "still counts" in line for line in lines)


async def test_a_trial_trip_with_no_model_call_stops_with_the_reason() -> None:
    """No call was measured, so there is no cost to estimate from: nothing more runs."""

    class NoCalls(FakeDriver):
        async def __call__(self, job: Job) -> TripRun:
            self.jobs.append(job)
            return errored_run(job, calls=0)

    driver = NoCalls()
    outcome, lines = await go(two_cases(), driver)
    assert len(driver.jobs) == 1
    assert outcome.status == "not run"
    assert "made no model call" in outcome.note
    assert any("nothing more was run" in line for line in lines)


async def test_the_month_is_read_again_after_the_trial() -> None:
    """The trial's own spend (the gateway's rows) is only seen by reading the month again."""
    # Reads: the start, then one before each of the 2 trial trips (each trip is checked alone),
    # then after the trial: 0, 0, 0, and then the month is full.
    readings = iter([0, 0, 0])

    async def month_spent() -> int:
        return next(readings, CAP)

    driver = FakeDriver()
    outcome = await run_step2(
        two_cases(),
        driver,
        month_spent=month_spent,
        cap_micro=CAP,
        max_tokens=1024,
        max_calls=6,
        out=lambda _line: None,
        checks={"INTENT-02": checks, "INTENT-03": checks},
    )
    assert len(driver.jobs) == 2  # only the trial
    assert outcome.status == "not run"
    assert outcome.note == "the estimate does not fit"


def test_refused_trips_count_in_trips_run() -> None:
    plan = two_cases()
    one = result(plan.jobs[0], True, 1.0, 1, 1, 1)
    outcome = Step2Outcome(
        plan=plan, results=[one], trial=[one, one], refused=[one], missing=[], status="partial"
    )
    assert outcome.trips_run == 4
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Trips run: 4" in text
    assert "Model calls: 8" in text


def test_the_monthly_limit_on_the_command_line_reaches_the_gates(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from app.evals.runner import main

    assert main(["--step", "2", "--dry-run", "--monthly-limit-usd", "30"]) == 0
    assert "of $30.0000" in capsys.readouterr().out


@pytest.mark.parametrize("value", ["0", "-5"])
def test_a_monthly_limit_of_zero_or_less_is_refused(value: str) -> None:
    from app.evals.runner import main

    with pytest.raises(SystemExit):
        main(["--step", "2", "--dry-run", "--monthly-limit-usd", value])


def test_the_limit_given_on_a_real_run_is_the_one_run_real_gets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.evals import step2
    from app.evals.runner import main

    got: dict[str, Any] = {}

    async def fake_run_real(plan: Any, **kwargs: Any) -> int:
        got.update(kwargs)
        return 0

    monkeypatch.setattr(step2, "run_real", fake_run_real)
    assert main(["--step", "2", "--already-spent-usd", "3", "--monthly-limit-usd", "30"]) == 0
    assert got["cap_usd"] == Decimal(30)
    assert got["already_spent_micro"] == 3_000_000


def test_a_missing_docker_is_said_plainly(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.evals import trips

    def no_docker(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError(2, "No such file or directory", "docker")

    monkeypatch.setattr("app.evals.trips.subprocess.run", no_docker)
    with pytest.raises(trips.ThrowawayDatabaseError, match="Docker is not installed"):
        trips.throwaway_database().__enter__()


def test_a_failed_docker_command_gives_its_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.evals import trips

    def fails(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.CalledProcessError(
            125, ["docker", "run"], stderr="Cannot connect to the Docker daemon"
        )

    monkeypatch.setattr("app.evals.trips.subprocess.run", fails)
    with pytest.raises(trips.ThrowawayDatabaseError) as raised:
        trips.throwaway_database().__enter__()
    assert "Cannot connect to the Docker daemon" in str(raised.value)


def test_the_help_says_the_spend_is_this_utc_months_and_a_new_month_starts_on_the_1st() -> None:
    from app.evals.runner import ALREADY_SPENT_HELP

    for words in ("this calendar month", "UTC", "1st", "new month"):
        assert words in ALREADY_SPENT_HELP
    makefile = (Path(__file__).parents[3] / "mk" / "agents.mk").read_text(encoding="utf-8")
    line = next(ln for ln in makefile.splitlines() if ln.startswith("eval-step2:"))
    for words in ("this calendar month", "UTC", "1st"):
        assert words in line


# ---- Fix wave: the whole-branch review ----


def three_scripts_plan() -> Any:
    """BRIEF-04 has two scripts (a, b); INTENT-02 has one. One model, one design, 3 runs."""
    return build_plan(
        {
            "BRIEF-04": [("brief-04-a.json", OK), ("brief-04-b.json", OK)],
            "INTENT-02": [("intent-02-a.json", OK)],
        },
        models=(HAIKU,),
        designs=("team",),
        runs=3,
    )


def test_a_case_stopped_after_its_first_script_is_not_reported_as_passing() -> None:
    """Review P1: scripts come from the plan. BRIEF-04's job order is script a (runs 1 to 3), then
    script b (runs 1 to 3). Stopped after a's three runs, script b never ran, so the case has no
    completed run: it reads "not run", never "3/3".
    Working: 2 scripts x 3 runs = 6 BRIEF-04 jobs; 3 ran (all script a); a run is complete only
    when both scripts ran; 0 runs are complete.
    Source: the plan built above."""
    plan = three_scripts_plan()
    ran = [j for j in plan.jobs if j.case_id == "BRIEF-04" and j.script_name == "brief-04-a.json"]
    assert len(ran) == 3
    results = [JobResult(j, True, "", 1.0, 0, 0, 0, 1) for j in ran]
    from app.evals.step2 import _passes

    assert _passes(results, plan, "BRIEF-04", "team", HAIKU) == "not run"
    # Control: with both scripts run for two of the runs, two runs are complete.
    both = [
        JobResult(j, True, "", 1.0, 0, 0, 0, 1)
        for j in plan.jobs
        if j.case_id == "BRIEF-04" and j.run_index < 2
    ]
    assert _passes(both, plan, "BRIEF-04", "team", HAIKU) == "2/2"


async def test_a_check_that_raises_is_a_failed_check_and_the_run_goes_on() -> None:
    def broken(record: RunRecord) -> CheckResult:
        raise IndexError("boom")

    lines: list[str] = []
    outcome = await run_step2(
        two_cases(),
        FakeDriver(),
        month_spent=month(0),
        cap_micro=CAP,
        max_tokens=1024,
        max_calls=6,
        out=lines.append,
        checks={"INTENT-02": broken, "INTENT-03": checks},
    )
    assert outcome.status == "complete"
    assert outcome.note == ""
    failed = [r for r in outcome.results if r.job.case_id == "INTENT-02"]
    assert len(failed) == 6  # 1 script x 3 runs x 2 designs
    assert all(not r.passed and r.reason == "the check raised IndexError" for r in failed)
    assert "boom" not in "".join(r.reason for r in outcome.results)


async def test_a_driver_that_fails_after_making_calls_still_counts_their_cost() -> None:
    """The 6th trip makes 2 calls at 1500 micro-USD each, then the driver raises. Those calls
    count in the report's model calls and total cost.
    Working: the 2 trial trips and 3 scored trips are 5 trips x 2 calls x 1000 = 10000 micro-USD
    and 10 calls; the failed trip adds 2 x 1500 = 3000 and 2 calls: 13000 micro-USD, 12 calls.
    Source: FakeDriver's rows (2 calls at 1000 each) and the rows given below."""
    from app.evals.step2 import TripFailed

    class FailsAfterCalls(FakeDriver):
        async def __call__(self, job: Job) -> TripRun:
            if len(self.jobs) == 5:
                self.jobs.append(job)
                rows = [{"input_tokens": 10, "output_tokens": 5, "cost_micro_usd": 1500}] * 2
                raise TripFailed(job, rows, RuntimeError("boom"))
            return await super().__call__(job)

    outcome, _ = await go(two_cases(), FailsAfterCalls())
    assert outcome.status == "partial"
    assert outcome.note == "stopped by RuntimeError"
    assert outcome.cost_micro == 13_000
    assert outcome.model_calls == 12
    assert outcome.trips_run == 6
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Model calls: 12" in text
    assert "Total cost: $0.0130" in text
    failed_job = outcome.failed[0].job
    assert failed_job.label() in text.split("## Not run")[0]
    assert failed_job.label() not in text.split("## Not run")[1]


async def test_the_real_driver_reads_the_calls_of_a_trip_that_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.evals import trips
    from app.evals.step2 import TripFailed

    async def explode(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("lost the database")

    async def fake_new_calls(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return [{"input_tokens": 3, "output_tokens": 1, "cost_micro_usd": 700}]

    monkeypatch.setattr(trips, "drive_script", explode)
    monkeypatch.setattr(trips, "_new_calls", fake_new_calls)

    class FakeSession:
        async def __aenter__(self) -> object:
            return object()

        async def __aexit__(self, *exc: object) -> None:
            return None

    driver = RealDriver("postgresql+psycopg://a:b@h/d", Path("x.json"), 20)
    driver._passes[(HAIKU, "team")] = (lambda: FakeSession(), object(), [], object())
    job = build_plan({"INTENT-02": [("intent-02-a.json", OK)]}, models=(HAIKU,), runs=1).jobs[0]
    with pytest.raises(TripFailed) as raised:
        await driver(job)
    assert raised.value.rows[0]["cost_micro_usd"] == 700
    assert isinstance(raised.value.original, RuntimeError)


def test_a_run_that_only_ran_the_trial_says_the_cost_is_the_trials() -> None:
    plan = two_cases()
    trial = [JobResult(j, True, "", 1.0, 0, 0, 2000, 2, sent=1) for j in plan.trial_jobs()]
    outcome = Step2Outcome(plan, [], trial, list(plan.jobs), "not run", note="the estimate")
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Status: not run (only the trial ran: the cost shown is the trial's)" in text


# Exit code: non-zero when the run stopped, zero when it finished (whatever the scores).
async def _exit_code(monkeypatch: pytest.MonkeyPatch, driver: Any, spent: int = 0) -> int:
    from app.evals.step2 import run_real

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    FakeRealDriver.log = []
    driver.spent = spent
    return await run_real(
        two_cases(),
        already_spent_micro=0,
        cap_usd=Decimal(20),
        max_tokens=1024,
        max_calls=6,
        command="X",
        write_report=lambda text: None,
        database=fake_database,
        make_driver=driver,
    )


async def test_a_complete_run_with_low_scores_exits_0(monkeypatch: pytest.MonkeyPatch) -> None:
    # Every real check fails on these fake records, so the scores are all 0; the run is complete.
    assert await _exit_code(monkeypatch, FakeRealDriver) == 0


async def test_a_run_that_crashed_exits_non_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    class Crashes(FakeRealDriver):
        async def __call__(self, job: Job) -> TripRun:
            if FakeRealDriver.log.count("trip") == 5:
                raise RuntimeError("boom")
            return await super().__call__(job)

    assert await _exit_code(monkeypatch, Crashes) == 1


async def test_a_refused_run_exits_non_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    class Refuses(FakeRealDriver):
        async def __call__(self, job: Job) -> TripRun:
            done = await super().__call__(job)
            if FakeRealDriver.log.count("trip") > 5:
                return TripRun(record=done.record, seconds=0.0, refused=True)
            return done

    assert await _exit_code(monkeypatch, Refuses) == 1


async def test_a_run_that_stopped_before_the_trial_exits_non_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FullMonth(FakeRealDriver):
        async def month_spent(self) -> int:
            return CAP  # nothing fits

    assert await _exit_code(monkeypatch, FullMonth) == 1


def test_a_terminate_signal_while_the_loop_waits_still_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`docker stop` usually lands while the event loop sits idle, not inside a task. The
    SystemExit then comes out of the loop itself, and `asyncio.run` cancels the main task: the
    report is still written and the container still stopped."""
    import threading

    from app.evals.step2 import run_real

    class Waits(FakeRealDriver):
        async def __call__(self, job: Job) -> TripRun:
            if FakeRealDriver.log.count("trip") == 3:
                threading.Timer(0.05, os.kill, (os.getpid(), signal.SIGTERM)).start()
                await asyncio.sleep(5)  # the loop is idle here when the signal arrives
            return await super().__call__(job)

    stopped: list[str] = []

    @contextmanager
    def database() -> Iterator[str]:
        try:
            yield "postgresql+psycopg://a:b@h/d"
        finally:
            stopped.append("container stopped")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    FakeRealDriver.log = []
    reports: list[str] = []
    before = signal.getsignal(signal.SIGTERM)
    started = time.monotonic()
    with pytest.raises(SystemExit):
        asyncio.run(
            run_real(
                two_cases(),
                already_spent_micro=0,
                cap_usd=Decimal(20),
                max_tokens=1024,
                max_calls=6,
                command="X",
                write_report=reports.append,
                database=database,
                make_driver=Waits,
            )
        )
    # Wall clock is right: the test checks how long a wait lasts. Limit kept at 2 s. Measured
    # 18-core Mac, 36 busy loops, 14 Dec 2026 (not measured on the 2-vCPU sandbox; macOS has no
    # `nr_throttled`), 3 runs: 0.08 s each time, against the 5 s asyncio.sleep it must cut short.
    assert time.monotonic() - started < 2
    assert stopped == ["container stopped"]
    assert len(reports) == 1
    assert "Status: not run" in reports[0] or "Status: partial" in reports[0]
    assert "stopped by" in reports[0]
    assert signal.getsignal(signal.SIGTERM) is before


# ---- Settings, the database, the report file ----


def test_the_pass_settings_ignore_a_developers_settings_file_and_pin_redaction(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.settings import Settings

    env_file = tmp_path / "dev.env"
    env_file.write_text(
        "LLM_REDACTION=off\nENABLE_SENSITIVE_DATA=true\nLLM_USER_DAILY_BUDGET_USD=0.01\n"
        "AGENT_MAX_MODEL_CALLS=3\n",
        encoding="utf-8",
    )
    monkeypatch.setitem(Settings.model_config, "env_file", str(env_file))
    # Control: the file is read by a plain `Settings()`, so the test would see it.
    assert Settings().agent_max_model_calls == 3
    settings = pass_settings("postgresql+psycopg://a:b@h/d", HAIKU, "team", 7)
    assert settings.agent_max_model_calls == 13  # the default: the file was not read
    assert settings.llm_redaction == "on"
    assert settings.enable_sensitive_data is False
    assert settings.llm_user_daily_budget_usd is None


def test_the_pass_settings_keep_redaction_on_whatever_the_environment_says(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_REDACTION", "off")
    monkeypatch.setenv("LLM_USER_DAILY_BUDGET_USD", "0.01")
    settings = pass_settings("postgresql+psycopg://a:b@h/d", HAIKU, "team", 7)
    assert settings.llm_redaction == "on"
    assert settings.enable_sensitive_data is False
    assert settings.llm_user_daily_budget_usd is None


def test_the_alembic_process_gets_no_api_key_and_no_settings_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.evals.trips import alembic_env

    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-value")
    monkeypatch.setenv("OPENAI_API_KEY", "other-secret")
    env = alembic_env("postgresql+psycopg://a:b@h/d")
    assert "ANTHROPIC_API_KEY" not in env
    assert "OPENAI_API_KEY" not in env
    assert "secret-value" not in "".join(env.values())
    assert env["DATABASE_URL"] == "postgresql+psycopg://a:b@h/d"
    assert env["PATH"] == os.environ["PATH"]
    assert env["ENV_FILE"] == ""


def test_the_database_container_is_labelled_and_a_failed_stop_names_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from app.evals import trips

    commands: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> Any:
        commands.append(command)
        done = subprocess.CompletedProcess(command, 0, stdout="abc123\n", stderr="")
        if command[:2] == ["docker", "port"]:
            done.stdout = "127.0.0.1:5555\n"
        if command[:2] == ["docker", "stop"]:
            done.returncode = 1
        return done

    monkeypatch.setattr("app.evals.trips.subprocess.run", fake_run)
    monkeypatch.setattr("app.evals.trips.time.sleep", lambda s: None)
    with trips.throwaway_database():
        pass
    start = next(c for c in commands if c[:2] == ["docker", "run"])
    assert "--label" in start
    assert start[start.index("--label") + 1] == "layover-eval=1"
    out = capsys.readouterr().out
    assert "Could not stop the throwaway database container abc123" in out
    assert "docker rm -f abc123" in out


def test_the_help_says_how_to_find_leftover_containers_and_why_the_limit_is_not_enforced(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from app.evals.runner import main

    with pytest.raises(SystemExit):
        main(["--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "docker ps --filter label=layover-eval=1" in text
    assert "no check can enforce" in text
    assert "hard stop" in text
    makefile = (Path(__file__).parents[3] / "mk" / "agents.mk").read_text(encoding="utf-8")
    line = next(ln for ln in makefile.splitlines() if ln.startswith("eval-step2:"))
    for words in ("label=layover-eval=1", "no check can enforce", "hard stop"):
        assert words in line


def test_a_run_stopped_in_the_trial_never_overwrites_an_earlier_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from app.evals.runner import write_step2_report

    path = tmp_path / "build-2.md"
    for earlier in ("complete", "partial"):
        path.write_text(f"# R\n\nStatus: {earlier}\n", encoding="utf-8")
        write_step2_report(path, "# R\n\nStatus: not run (only the trial ran)\n")
        assert path.read_text(encoding="utf-8") == f"# R\n\nStatus: {earlier}\n"
        side = tmp_path / "build-2.not-run.md"
        assert "Status: not run" in side.read_text(encoding="utf-8")
        assert "earlier report" in capsys.readouterr().out
        side.unlink()


def test_a_report_is_written_in_place_when_nothing_is_there_to_keep(tmp_path: Path) -> None:
    from app.evals.runner import write_step2_report

    path = tmp_path / "build-2.md"
    write_step2_report(path, "Status: not run\n")  # no earlier report
    assert path.read_text(encoding="utf-8") == "Status: not run\n"
    write_step2_report(path, "Status: partial\n")  # a partial one replaces a not-run one
    assert path.read_text(encoding="utf-8") == "Status: partial\n"
    write_step2_report(path, "Status: complete\n")
    assert path.read_text(encoding="utf-8") == "Status: complete\n"
    assert not (tmp_path / "build-2.not-run.md").exists()


def test_the_step_2_run_ignores_a_developers_settings_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from app.evals.runner import main
    from app.settings import Settings

    env_file = tmp_path / "dev.env"
    env_file.write_text("AGENT_MAX_MODEL_CALLS=3\n", encoding="utf-8")
    monkeypatch.setitem(Settings.model_config, "env_file", str(env_file))
    assert main(["--step", "2", "--dry-run"]) == 0
    assert "up to 13 calls per message" in capsys.readouterr().out


# ---- #229: `--case` narrows the step 2 plan ----


def test_case_narrows_the_step2_plan(capsys: pytest.CaptureFixture[str]) -> None:
    """Expected failure before the change: `--step 2 --case` is refused ("--step takes 2, and not
    --case"), so `main` raises SystemExit.

    Working: BRIEF-02 has one script (evals/travellers/brief-02-budget-corrected.json), so the
    plan is 1 script x 3 runs x 2 models x 2 designs = 12 trips, from 1 case.
    Source: RUNS_PER_CASE = 3 (owner, 7 Dec 2026), two models and two designs in step2.py, and the
    one brief-02 file on disk.
    """
    from app.evals.runner import main

    assert main(["--step", "2", "--dry-run", "--case", "BRIEF-02"]) == 0
    out = capsys.readouterr().out
    assert "Trip set: 12 trips = 1 scripts x 3 runs x 2 models x 2 designs (1 cases" in out
    assert "Cases run: BRIEF-02" in out


def test_unknown_case_is_refused_before_any_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Expected failure before the change: the same SystemExit, for the wrong reason, so this test
    also checks the message names the unknown ID and that `run_real` is never reached.

    Working: NOPE-99 is not a built case with a check, so the plan would be empty: refuse.
    Source: the built cases in docs/evaluations/cases.md that have a check in CHECKS.
    """
    from app.evals import step2
    from app.evals.runner import main

    calls: list[str] = []

    async def fake_run_real(plan: Any, **kwargs: Any) -> int:
        calls.append("run_real")
        return 0

    monkeypatch.setattr(step2, "run_real", fake_run_real)
    with pytest.raises(SystemExit) as stopped:
        main(["--step", "2", "--already-spent-usd", "0", "--case", "BRIEF-02", "--case", "NOPE-99"])
    assert stopped.value.code == 2
    assert "unknown case: NOPE-99" in capsys.readouterr().err
    assert calls == []


def test_the_estimate_covers_only_the_chosen_cases(capsys: pytest.CaptureFixture[str]) -> None:
    """Expected failure before the change: SystemExit, as above.

    Working: BRIEF-02 sends 2 messages + 1 answer + 1 confirmation = 4 messages per trip. The
    ceiling for one call (8000 prompt tokens, 1024 output tokens) is
    Haiku: 8000 x $1/M (cache-write-long, the highest input rate) + 1024 x $2.50/M = 10,560
    micro-USD; Sonnet: 8000 x $4/M + 1024 x $10/M = 42,240 micro-USD. Each pass has 2 designs x
    3 runs = 6 trips, each 4 messages x 13 calls:
    6 x 4 x 13 x (10,560 + 42,240) = 312 x 52,800 = 16,473,600 micro-USD = $16.4736.
    Source: app/llm/prices.py (Claude pricing, checked 2026-11-29), agent_max_model_calls = 13 and
    llm_max_tokens = 1024 in app/settings.py. The full set's estimate is $160.6176.
    """
    from app.evals.runner import main

    assert main(["--step", "2", "--dry-run", "--case", "BRIEF-02"]) == 0
    out = capsys.readouterr().out
    assert "$16.4736" in out
    assert "$160.6176" not in out


def test_the_report_names_the_cases_that_ran() -> None:
    """Expected failure before the change: the report has no "Cases run:" line.

    Working: the plan holds two cases, so the line lists both, sorted: `INTENT-02, INTENT-03`.
    Source: the case IDs of the plan's jobs (`two_cases()`).
    """
    plan = two_cases()
    outcome = Step2Outcome(
        plan=plan, results=[], trial=[], missing=[], status="complete", limit_micro=CAP
    )
    text = render_report(outcome, date="D", commit="C", command="X")
    assert "Cases run: INTENT-02, INTENT-03" in text


def test_a_narrowed_run_cannot_write_the_full_set_report(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Expected failure before the change: the run starts and would overwrite build-2.md.

    Working: --case narrows the run, and build-2.md is the full-set baseline, so refuse (exit 2)
    before any call. Source: the make target writes a narrowed run to build-2-cases.md.
    """
    from app.evals import step2
    from app.evals.runner import main

    calls: list[str] = []

    async def fake_run_real(plan: Any, **kwargs: Any) -> int:
        calls.append("run_real")
        return 0

    monkeypatch.setattr(step2, "run_real", fake_run_real)
    with pytest.raises(SystemExit) as stopped:
        main(
            [
                "--step",
                "2",
                "--already-spent-usd",
                "0",
                "--case",
                "BRIEF-02",
                "--report",
                "docs/evaluations/reports/build-2.md",
            ]
        )
    assert stopped.value.code == 2
    assert "build-2.md" in capsys.readouterr().err
    assert calls == []


def test_a_case_with_no_traveller_script_is_refused_before_any_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Expected failure before the change: a ValueError from max() on an empty plan.

    Working: with no script file for the chosen case the plan has no jobs, so refuse (exit 2)
    and name the case. Source: `load_plan` skips a case with no `<id>-*.json` file.
    """
    from app.evals import runner, step2

    calls: list[str] = []

    async def fake_run_real(plan: Any, **kwargs: Any) -> int:
        calls.append("run_real")
        return 0

    monkeypatch.setattr(step2, "run_real", fake_run_real)
    monkeypatch.setattr(runner, "REPO_ROOT", tmp_path)
    with pytest.raises(SystemExit) as stopped:
        runner.main(["--step", "2", "--already-spent-usd", "0", "--case", "BRIEF-02"])
    assert stopped.value.code == 2
    assert "BRIEF-02" in capsys.readouterr().err
    assert calls == []


# Errors named by kind (#235, P3-5).


async def test_an_errored_run_names_its_error_kind() -> None:
    job = Job("INTENT-02", "a.json", OK, "baseline", HAIKU, 0)
    errored = errored_run(job)
    record = RunRecord(
        events=errored.record.events,
        trip=None,
        queries=[],
        llm_calls=errored.record.llm_calls,
        sent=errored.record.sent,
        error_kind="BaselineError: no brief step",
    )

    def ended_in_error(_record: RunRecord) -> CheckResult:
        return CheckResult(False, "the run ended in an error")

    result = _result(job, TripRun(record, 1.0), ended_in_error)
    assert result.reason == "the run ended in an error (BaselineError: no brief step)"
    assert result.errored


async def test_an_error_without_a_kind_keeps_the_plain_reason() -> None:
    job = Job("INTENT-02", "a.json", OK, "baseline", HAIKU, 0)

    def ended_in_error(_record: RunRecord) -> CheckResult:
        return CheckResult(False, "the run ended in an error")

    result = _result(job, errored_run(job), ended_in_error)
    assert result.reason == "the run ended in an error"


async def test_another_reason_is_never_given_a_kind() -> None:
    """Only the plain "ended in an error" reason is extended: a check's other reasons stay."""
    job = Job("INTENT-02", "a.json", OK, "baseline", HAIKU, 0)
    errored = errored_run(job)
    record = RunRecord(
        events=errored.record.events, trip=None, queries=[], llm_calls=[],
        error_kind="BaselineError: no search",
    )  # fmt: skip

    def other(_record: RunRecord) -> CheckResult:
        return CheckResult(False, "no search was made")

    assert _result(job, TripRun(record, 1.0), other).reason == "no search was made"


@pytest.mark.parametrize(
    ("logged", "kind"),
    [
        ({"error": "BaselineError", "reason": "no brief step"}, "BaselineError: no brief step"),
        ({"error": "APIConnectionError"}, "APIConnectionError"),
        (None, None),
    ],
)
async def test_the_driver_records_the_error_kind(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, logged: Any, kind: Any
) -> None:
    """The driver keeps what `run_chat` logs as `chat_run_failed` in the record. Working: a log of
    error="BaselineError" with reason="no brief step" gives "BaselineError: no brief step"; an
    error with no reason gives its class name; no such log gives None. Source: the log event in
    app/chat/run.py."""
    import structlog

    from app.evals import trips

    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    driver = RealDriver("postgresql+psycopg://a:b@h/d", Path("x.json"), 20)
    driver._passes[(HAIKU, "team")] = (sessions, object(), [], object())

    async def fake_drive(chat: Any, load: Any, script: Any) -> Any:
        if logged is not None:
            structlog.get_logger().warning("chat_run_failed", **logged)
        structlog.get_logger().warning("something_else", error="Other")
        return trips.Driven(events=[], sent=("x",), trip_id=None, trip=None)

    monkeypatch.setattr(trips, "drive_script", fake_drive)
    job = Job("INTENT-02", "a.json", OK, "team", HAIKU, 0)
    assert (await driver(job)).record.error_kind == kind


async def test_a_log_line_still_reaches_the_console_while_a_trip_is_driven(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Capturing the error kind adds one processor and removes the others from nothing: an
    ordinary log line (a gateway warning) is still printed, and the chain is put back after.
    Source: structlog processors, https://www.structlog.org/en/stable/processors.html."""
    import structlog

    from app.evals import trips

    sessions = async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    driver = RealDriver("postgresql+psycopg://a:b@h/d", Path("x.json"), 20)
    driver._passes[(HAIKU, "team")] = (sessions, object(), [], object())
    before = list(structlog.get_config()["processors"])

    async def fake_drive(chat: Any, load: Any, script: Any) -> Any:
        structlog.get_logger().warning("gateway_warning_for_the_console")
        structlog.get_logger().warning(
            "chat_run_failed", error="BaselineError", reason="no brief step"
        )
        return trips.Driven(events=[], sent=("x",), trip_id=None, trip=None)

    monkeypatch.setattr(trips, "drive_script", fake_drive)
    job = Job("INTENT-02", "a.json", OK, "team", HAIKU, 0)
    run = await driver(job)
    out = capsys.readouterr().out
    assert "gateway_warning_for_the_console" in out
    assert "chat_run_failed" in out
    assert run.record.error_kind == "BaselineError: no brief step"
    assert structlog.get_config()["processors"] == before
