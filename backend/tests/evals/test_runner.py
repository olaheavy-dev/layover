"""The step 2 evaluation runner (PR E2, Task 4), with no model, no database and no network.

Expected failure before the code exists: `app.evals.step2` and `app.evals.trips` cannot be
imported. Every test uses a fake driver, a fake `month_spend` or a fake chat, so none spends money.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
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
    Job,
    JobResult,
    Step2Outcome,
    TripRun,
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
    plan: Any, driver: Any, spent: int = 0, cap: int = CAP
) -> tuple[Step2Outcome, list[str]]:
    lines: list[str] = []
    outcome = await run_step2(
        plan,
        driver,
        month_spent=month(spent),
        cap_micro=cap,
        max_tokens=1024,
        max_calls=6,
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


# Working for the gates below: a Haiku call's ceiling is 10560 micro-USD (8000 prompt tokens at
# 1 USD per million, plus 1024 output tokens at 2.50 USD per million: 8000 + 2560).
# The trial is 2 trips x 1 message x 6 calls = 12 calls: 126720 micro-USD.
# Source: app/llm/prices.py (Haiku, long-prompt rates), and ceiling() in app/llm/core/prices.py.
TRIAL_ESTIMATE = 126_720


async def test_the_trial_gate_runs_when_it_fits_exactly_and_not_one_micro_usd_over() -> None:
    fits, _ = await go(two_cases(), FakeDriver(), spent=CAP - TRIAL_ESTIMATE)
    assert len(fits.trial) == 2
    driver = FakeDriver()
    over, _ = await go(two_cases(), driver, spent=CAP - TRIAL_ESTIMATE + 1)
    assert driver.jobs == []
    assert over.status == "not run"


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
    settings = pass_settings("postgresql+psycopg://a:b@h/d", SONNET, "baseline", 20)
    assert {settings.classifier_model, settings.brief_model, settings.comparison_model} == {SONNET}
    assert settings.agent_design == "baseline"
    assert settings.chat_mode == "agents"
    assert settings.llm_monthly_budget_usd == 20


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
