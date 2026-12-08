"""The step 2 evaluation run: size, estimate, a measured trial, the full set, and the report.

`python -m app.evals.runner --step 2` calls `main` here. The flow, in order:

1. Build the trip set: every built case's scripts x 3 runs x 2 models x 2 designs.
2. Print its size and an estimate before any call. Before the trial the estimate is an upper bound
   from the gateway's reservation (the most a call can cost, `ceiling`, times a bound on calls).
3. Run the trial: one trip per model and design. It counts toward the month. If even the trial's
   upper bound would pass the month's limit, nothing runs.
4. Estimate the full set from the trial's measured cost per traveller message. If `month_spent`
   plus that estimate passes the limit, nothing more runs.
5. Run the full set. If a call is refused partway (the gateway's monthly check), stop: the report
   says "partial" and names the runs that did not happen.

Every number in the report is computed from the results. The runner exits 0 whatever the scores;
the step 2 gate judges them.
"""

from __future__ import annotations

import statistics
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Literal

from app.contract.chat import RunError
from app.evals.checks import CHECKS, Check, RunRecord
from app.evals.travellers import ScriptedTraveller
from app.llm.core.prices import MICRO_USD, ceiling
from app.llm.prices import PRICES

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
DESIGNS: tuple[str, ...] = ("team", "baseline")
RUNS_PER_CASE = 3  # owner, 7 Dec 2026: "3 runs each (Recommended)"

# Assumptions for the upper bound before the trial, replaced by measured tokens after it: how many
# model calls one traveller message may make (the team's classifier and brief agent, or the
# baseline's agent and its tool rounds), and how many prompt tokens one call may send.
CALLS_PER_MESSAGE_BOUND = 6
PROMPT_TOKENS_BOUND = 8_000

Status = Literal["complete", "partial", "not run"]
Driver = Callable[["Job"], Awaitable["TripRun"]]
MonthSpent = Callable[[], Awaitable[int]]


@dataclass(frozen=True)
class Job:
    case_id: str
    script_name: str
    script: ScriptedTraveller
    design: str
    model: str
    run_index: int  # 0-based

    @property
    def messages(self) -> int:
        """The most messages the script sends."""
        s = self.script
        return len(s.messages) + len(s.answers) + (1 if s.confirm else 0)

    def label(self) -> str:
        return f"`{self.case_id}` {self.design} {self.model} run {self.run_index + 1}"


@dataclass(frozen=True)
class TripRun:
    record: RunRecord
    seconds: float
    refused: bool = False  # the gateway refused a call: the monthly limit


@dataclass(frozen=True)
class JobResult:
    job: Job
    passed: bool
    reason: str
    seconds: float
    input_tokens: int
    output_tokens: int
    cost_micro: int
    calls: int


@dataclass(frozen=True)
class Plan:
    jobs: list[Job]
    cases: int
    scripts: int
    runs: int
    models: tuple[str, ...]
    designs: tuple[str, ...]

    @property
    def trips(self) -> int:
        return len(self.jobs)

    @property
    def messages(self) -> int:
        return sum(j.messages for j in self.jobs)

    def trial_jobs(self) -> list[Job]:
        """The longest script of the set, once per model and design."""
        longest = max(self.jobs, key=lambda j: j.messages)
        return [
            Job(longest.case_id, longest.script_name, longest.script, d, m, 0)
            for m in self.models
            for d in self.designs
        ]

    def size_line(self) -> str:
        return (
            f"Trip set: {self.trips} trips = {self.scripts} scripts x {self.runs} runs x "
            f"{len(self.models)} models x {len(self.designs)} designs "
            f"({self.cases} cases, up to {self.messages} traveller messages)"
        )


@dataclass
class Step2Outcome:
    plan: Plan
    results: list[JobResult]
    trial: list[JobResult]
    missing: list[Job]
    status: Status
    note: str = ""
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def trips_run(self) -> int:
        return len(self.results) + len(self.trial)

    @property
    def model_calls(self) -> int:
        return sum(r.calls for r in (*self.results, *self.trial))

    @property
    def cost_micro(self) -> int:
        return sum(r.cost_micro for r in (*self.results, *self.trial))


def build_plan(
    scripts: Mapping[str, Sequence[tuple[str, ScriptedTraveller]]],
    *,
    models: tuple[str, ...] = (HAIKU, SONNET),
    designs: tuple[str, ...] = DESIGNS,
    runs: int = RUNS_PER_CASE,
) -> Plan:
    """Every trip: per model, per design, per case, per script, per run."""
    jobs = [
        Job(case_id, name, script, design, model, run)
        for model in models
        for design in designs
        for case_id, pairs in scripts.items()
        for name, script in pairs
        for run in range(runs)
    ]
    return Plan(
        jobs=jobs,
        cases=len(scripts),
        scripts=sum(len(p) for p in scripts.values()),
        runs=runs,
        models=models,
        designs=designs,
    )


def usd(micro: int) -> str:
    return f"${Decimal(micro) / MICRO_USD:.4f}"


def upper_bound_micro(jobs: Sequence[Job], max_tokens: int) -> int:
    """Before any measurement: each message makes at most `CALLS_PER_MESSAGE_BOUND` calls, each
    reserving the gateway's ceiling for a prompt of `PROMPT_TOKENS_BOUND` tokens and `max_tokens`
    of output, at the model's price in app/llm/prices.py."""
    return sum(
        j.messages
        * CALLS_PER_MESSAGE_BOUND
        * ceiling(PRICES[f"anthropic:{j.model}"], PROMPT_TOKENS_BOUND, max_tokens)
        for j in jobs
    )


def measured_micro(trial: Sequence[JobResult], jobs: Sequence[Job]) -> int:
    """The full set's cost from the trial: each pass's measured cost per traveller message, times
    the messages that pass will send (rounded up)."""
    total = 0
    for t in trial:
        sent = max(len(t.job.script.messages) + len(t.job.script.answers), 1)
        pass_messages = sum(
            j.messages for j in jobs if (j.model, j.design) == (t.job.model, t.job.design)
        )
        total += -(-t.cost_micro * pass_messages // sent)
    return total


def _errored(run: TripRun) -> bool:
    return any(isinstance(e, RunError) for e in run.record.events)


def _result(job: Job, run: TripRun, check: Check) -> JobResult:
    checked = check(run.record)
    rows = run.record.llm_calls
    return JobResult(
        job=job,
        passed=checked.passed,
        reason=checked.reason,
        seconds=run.seconds,
        input_tokens=sum(int(r.get("input_tokens") or 0) for r in rows),
        output_tokens=sum(int(r.get("output_tokens") or 0) for r in rows),
        cost_micro=sum(int(r.get("cost_micro_usd") or 0) for r in rows),
        calls=len(rows),
    )


async def run_step2(
    plan: Plan,
    driver: Driver,
    *,
    month_spent: MonthSpent,
    cap_micro: int,
    max_tokens: int,
    out: Callable[[str], None] = print,
    checks: Mapping[str, Check] = CHECKS,
) -> Step2Outcome:
    out(plan.size_line())
    trial_jobs = plan.trial_jobs()
    bound = upper_bound_micro(plan.jobs, max_tokens)
    out(f"Estimate before the trial (upper bound, not measured): {usd(bound)}")
    spent = await month_spent()
    out(f"Month so far: {usd(spent)} of {usd(cap_micro)}")
    trial_bound = upper_bound_micro(trial_jobs, max_tokens)
    if spent + trial_bound > cap_micro:
        out(f"The trial's upper bound ({usd(trial_bound)}) passes the month: nothing was run.")
        return Step2Outcome(plan, [], [], list(plan.jobs), "not run", "the trial does not fit")

    trial: list[JobResult] = []
    for job in trial_jobs:
        run = await driver(job)
        trial.append(_result(job, run, checks[job.case_id]))
        if run.refused:
            out("A call was refused during the trial: nothing more was run.")
            return Step2Outcome(plan, [], trial, list(plan.jobs), "not run", "refused in the trial")
    estimate = measured_micro(trial, plan.jobs)
    spent = await month_spent()
    out(f"Trial: {usd(sum(t.cost_micro for t in trial))}. Measured estimate: {usd(estimate)}")
    if spent + estimate > cap_micro:
        out(
            f"The estimate ({usd(estimate)}) plus the month ({usd(spent)}) passes "
            f"{usd(cap_micro)}: nothing more was run."
        )
        return Step2Outcome(
            plan, [], trial, list(plan.jobs), "not run", "the estimate does not fit"
        )

    results: list[JobResult] = []
    for index, job in enumerate(plan.jobs):
        run = await driver(job)
        if not run.refused and _errored(run) and await month_spent() >= cap_micro:
            # The gateway's own reservation refused the call that would cross the line.
            run = TripRun(run.record, run.seconds, refused=True)
        if run.refused:
            out(f"A call was refused: the report is partial ({len(plan.jobs) - index} not run).")
            return Step2Outcome(plan, results, trial, plan.jobs[index:], "partial", "refused")
        results.append(_result(job, run, checks[job.case_id]))
    return Step2Outcome(plan, results, trial, [], "complete")


def _passes(results: Sequence[JobResult], case_id: str, design: str, model: str) -> str:
    """Passes out of the runs completed: a run passes when every script of the case passed."""
    wanted = [
        r for r in results if (r.job.case_id, r.job.design, r.job.model) == (case_id, design, model)
    ]
    by_run: dict[int, list[JobResult]] = {}
    for r in wanted:
        by_run.setdefault(r.job.run_index, []).append(r)
    scripts = {r.job.script_name for r in wanted}
    done = {
        i: rs for i, rs in by_run.items() if len({r.job.script_name for r in rs}) == len(scripts)
    }
    if not done:
        return "not run"
    passed = sum(all(r.passed for r in rs) for rs in done.values())
    return f"{passed}/{len(done)}"


def render_report(outcome: Step2Outcome, *, date: str, commit: str, command: str) -> str:
    plan = outcome.plan
    lines = [
        "# Evaluation report: build step 2",
        "",
        f"Status: {outcome.status}",
        f"Date: {date}",
        f"HEAD when run: {commit}",
        f"Command: `{command}`",
        "",
        plan.size_line(),
        f"Trips run: {outcome.trips_run} (including the trial: {len(outcome.trial)})",
        f"Model calls: {outcome.model_calls}",
        f"Total cost: {usd(outcome.cost_micro)}",
    ]
    if outcome.note:
        lines.append(f"Note: {outcome.note}")
    case_ids = sorted({j.case_id for j in plan.jobs})
    for model in plan.models:
        lines += [
            "",
            f"## {model}",
            "",
            "| Case | Team passes | Baseline passes |",
            "|---|---|---|",
        ]
        for case_id in case_ids:
            team = _passes(outcome.results, case_id, "team", model)
            base = _passes(outcome.results, case_id, "baseline", model)
            lines.append(f"| `{case_id}` | {team} | {base} |")
        lines += [
            "",
            "| Design | Trips | Median time per trip | Tokens in per trip | "
            "Tokens out per trip | Cost |",
            "|---|---|---|---|---|---|",
        ]
        for design in plan.designs:
            rs = [r for r in outcome.results if (r.job.design, r.job.model) == (design, model)]
            if not rs:
                lines.append(f"| {design} | 0 | not run | not run | not run | not run |")
                continue
            lines.append(
                f"| {design} | {len(rs)} | {statistics.median(r.seconds for r in rs):.1f} s | "
                f"{round(sum(r.input_tokens for r in rs) / len(rs))} | "
                f"{round(sum(r.output_tokens for r in rs) / len(rs))} | "
                f"{usd(sum(r.cost_micro for r in rs))} |"
            )
    if outcome.missing:
        lines += ["", "## Not run", ""]
        lines += [f"- {j.label()}" for j in outcome.missing]
    return "\n".join(lines) + "\n"


def load_plan(travellers: Path, case_ids: Sequence[str]) -> Plan:
    """The scripts of each case: every file whose name starts with the case ID in lower case."""
    from app.evals.travellers import load_traveller

    scripts: dict[str, list[tuple[str, ScriptedTraveller]]] = {}
    for case_id in case_ids:
        files = sorted(travellers.glob(f"{case_id.lower()}-*.json"))
        if files:
            scripts[case_id] = [(f.name, load_traveller(f)) for f in files]
    return build_plan(scripts)


def print_dry_run(plan: Plan, *, already_spent_micro: int, cap_micro: int, max_tokens: int) -> None:
    """The size and the estimate, and no call."""
    print(plan.size_line())
    print(
        "Estimate before the trial (upper bound, not measured): "
        f"{usd(upper_bound_micro(plan.jobs, max_tokens))} "
        f"({CALLS_PER_MESSAGE_BOUND} calls per message at most, each reserving the gateway's "
        f"ceiling for {PROMPT_TOKENS_BOUND} prompt tokens and {max_tokens} output tokens, "
        "at the prices in app/llm/prices.py)"
    )
    print(f"Month so far: {usd(already_spent_micro)} of {usd(cap_micro)} (as given, not measured)")
    print("Dry run: no model call was made. The measured estimate comes after the trial.")


async def run_real(
    plan: Plan,
    *,
    already_spent_micro: int,
    cap_usd: Decimal,
    max_tokens: int,
    command: str,
) -> tuple[int, str]:
    import os
    from datetime import date

    from app.evals.runner import current_commit
    from app.evals.trips import RealDriver, throwaway_database
    from app.main import SCRIPTED_SEARCH

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set: put it on the command, not in a file.")
        return 2, ""
    cap_micro = int(cap_usd * MICRO_USD)
    with throwaway_database() as url:
        driver = RealDriver(url, SCRIPTED_SEARCH, cap_usd)
        try:

            async def month_spent() -> int:
                return already_spent_micro + await driver.month_spent()

            outcome = await run_step2(
                plan, driver, month_spent=month_spent, cap_micro=cap_micro, max_tokens=max_tokens
            )
        finally:
            await driver.aclose()
    text = render_report(
        outcome, date=date.today().isoformat(), commit=current_commit(), command=command
    )
    print(
        f"Status: {outcome.status}. Trips run: {outcome.trips_run}. "
        f"Model calls: {outcome.model_calls}. Cost: {usd(outcome.cost_micro)}"
    )
    # Exit 0 whatever the scores: the step 2 gate judges them.
    return 0, text
