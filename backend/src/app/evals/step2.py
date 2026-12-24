"""The step 2 and 3 runs on the real models: size, estimate, a trial, the full set, the report.

`python -m app.evals.runner --step N` calls `main` here. The flow, in order:

1. Build the trip set: every built case's scripts x 3 runs x 2 models x 2 designs.
2. Print its size and an estimate before any call. Before the trial the estimate uses the gateway's
   reservation (the most a call can cost, `ceiling`, for an assumed prompt size) times the gateway's
   own call limit. It is an estimate, not a bound: the gateway's monthly check is the hard stop.
3. Run the trial: one trip per model and design. It counts toward the month. Each trial trip is
   checked alone, just before it runs: the month read fresh from the ledger plus that trip's own
   worst case must fit the limit, or it and everything after it is not run (owner, 9 Dec 2026).
   The whole trial's worst case is printed for information only.
4. Estimate the full set from the trial's measured cost per traveller message. If `month_spent`
   plus that estimate passes the limit, nothing more runs.
5. Run the full set. If a call is refused partway (the gateway's monthly check), stop: the report
   says "partial" and names the runs that did not happen.

Every number in the report is computed from the results. The runner exits 0 whatever the scores
(the step 2 gate judges them), and non-zero when the run stopped before the end.
"""

from __future__ import annotations

import signal
import statistics
import threading
from collections import Counter
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from app.contract.chat import RunError
from app.evals.checks import CHECKS, STEP_2_CHECKS, Check, CheckResult, RunRecord
from app.evals.checks._types import ERRORED_REASON
from app.evals.travellers import ScriptedTraveller
from app.llm.core.prices import MICRO_USD, ceiling
from app.llm.prices import PRICES

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
DESIGNS: tuple[str, ...] = ("team", "baseline")
RUNS_PER_CASE = 3  # owner, 7 Dec 2026: "3 runs each (Recommended)"

# An assumption, not a measurement: how many prompt tokens one call sends. It is used only for the
# estimate printed before the trial and for the trial's own gate; after the trial the measured
# cost per message decides. The measured trial replaced the design's first idea of an estimate
# from the cassettes (register, 8 Dec 2026, "Agent's calls in PR E2"). The calls per message are the
# gateway's own limit, `Settings.agent_max_model_calls`. The gateway's monthly check is the hard
# stop.
PROMPT_TOKENS_ESTIMATE = 8_000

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
    sent: int = 0  # the traveller messages actually sent
    errored: bool = False  # the run ended in an error event


@dataclass(frozen=True)
class Plan:
    jobs: list[Job]
    cases: int
    scripts: int
    runs: int
    models: tuple[str, ...]
    designs: tuple[str, ...]
    step: int = 2

    @property
    def trips(self) -> int:
        return len(self.jobs)

    @property
    def messages(self) -> int:
        return sum(j.messages for j in self.jobs)

    def trial_jobs(self) -> list[Job]:
        """The longest script of the set, once per model and design; with step 3 cases, the
        longest of theirs too, so a question about a place is measured (its calls differ)."""
        longest = [max(self.jobs, key=lambda j: j.messages)]
        asking = [j for j in self.jobs if j.case_id not in STEP_2_CHECKS]
        if asking and longest[0].case_id in STEP_2_CHECKS:
            longest.append(max(asking, key=lambda j: j.messages))
        return [
            Job(job.case_id, job.script_name, job.script, d, m, 0)
            for job in longest
            for m in self.models
            for d in self.designs
        ]

    @property
    def case_ids(self) -> list[str]:
        return sorted({j.case_id for j in self.jobs})

    def cases_line(self) -> str:
        return f"Cases run: {', '.join(self.case_ids)}"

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
    refused: list[JobResult] = field(default_factory=list)  # the refused trip: counted, not scored
    failed: list[JobResult] = field(default_factory=list)  # a trip that raised: counted, not scored
    spent_before_micro: int = 0  # the month's spend when the run started (the `spent=` given)
    limit_micro: int = 0
    needed_limit_micro: int | None = None  # the limit at which the full set would fit
    # The month's spend from the gateway's own ledger when the run ended. It includes a trip cut
    # off by an interrupt, which leaves no result and so is missing from `cost_micro`.
    spent_after_micro: int | None = None

    @property
    def trips_run(self) -> int:
        return len(self.results) + len(self.trial) + len(self.refused) + len(self.failed)

    @property
    def model_calls(self) -> int:
        return sum(r.calls for r in (*self.results, *self.trial, *self.refused, *self.failed))

    @property
    def cost_micro(self) -> int:
        return sum(r.cost_micro for r in (*self.results, *self.trial, *self.refused, *self.failed))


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


def usd_up(micro: int) -> str:
    """Dollars rounded UP to the next 0.0001, so a limit printed with it always fits the figure."""
    ten_thousandths = -(-micro // 100)
    return f"${Decimal(ten_thousandths) / 10_000:.4f}"


def estimate_before_trial_micro(jobs: Sequence[Job], max_tokens: int, max_calls: int) -> int:
    """Before any measurement: each message makes up to `max_calls` calls (the gateway's own
    limit, `agent_max_model_calls`), each reserving the gateway's ceiling for a prompt of
    `PROMPT_TOKENS_ESTIMATE` tokens and `max_tokens` of output, at the price in app/llm/prices.py.
    An estimate, not a bound: the prompt size is assumed."""
    return sum(
        j.messages
        * max_calls
        * ceiling(PRICES[f"anthropic:{j.model}"], PROMPT_TOKENS_ESTIMATE, max_tokens)
        for j in jobs
    )


def measured_micro(trial: Sequence[JobResult], jobs: Sequence[Job]) -> int:
    """The full set's cost from the trial: each pass's measured cost per traveller message actually
    sent, times the most messages that pass can send (rounded up)."""
    total = 0
    for t in trial:
        sent = max(t.sent, 1)
        pass_messages = sum(
            j.messages for j in jobs if (j.model, j.design) == (t.job.model, t.job.design)
        )
        total += -(-t.cost_micro * pass_messages // sent)
    return total


class TripFailed(Exception):
    """A driver raised after a trip may have made model calls. `rows` are the `llm_call` rows the
    trip wrote (as `_new_calls` reads them), so their cost still counts in the report."""

    def __init__(self, job: Job, rows: Sequence[Mapping[str, Any]], original: Exception) -> None:
        super().__init__(f"{type(original).__name__} in {job.label()}")
        self.job = job
        self.rows = list(rows)
        self.original = original


def _failed_result(error: TripFailed) -> JobResult:
    rows = error.rows
    return JobResult(
        job=error.job,
        passed=False,
        reason=f"the trip stopped: {type(error.original).__name__}",
        seconds=0.0,
        input_tokens=sum(int(r.get("input_tokens") or 0) for r in rows),
        output_tokens=sum(int(r.get("output_tokens") or 0) for r in rows),
        cost_micro=sum(int(r.get("cost_micro_usd") or 0) for r in rows),
        calls=len(rows),
    )


def _errored(run: TripRun) -> bool:
    return any(isinstance(e, RunError) for e in run.record.events)


def _result(job: Job, run: TripRun, check: Check) -> JobResult:
    try:
        checked = check(run.record)
    except Exception as error:  # a broken check fails its run: it never stops a paid run
        checked = CheckResult(False, f"the check raised {type(error).__name__}")
    if checked.reason == ERRORED_REASON and run.record.error_kind:
        # A model mistake reads differently from an outage in the "Why runs failed" table.
        checked = CheckResult(checked.passed, f"{ERRORED_REASON} ({run.record.error_kind})")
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
        sent=len(run.record.sent),
        errored=_errored(run),
    )


async def run_step2(
    plan: Plan,
    driver: Driver,
    *,
    month_spent: MonthSpent,
    cap_micro: int,
    max_tokens: int,
    max_calls: int = 13,
    out: Callable[[str], None] = print,
    checks: Mapping[str, Check] = CHECKS,
    holder: list[Step2Outcome] | None = None,
) -> Step2Outcome:
    """`holder` receives the outcome as soon as it exists, so a caller can still write the report
    when the run is interrupted (the interrupt is re-raised after the outcome is marked)."""
    out(plan.size_line())
    out(plan.cases_line())
    trial_jobs = plan.trial_jobs()
    bound = estimate_before_trial_micro(plan.jobs, max_tokens, max_calls)
    out(f"Estimate before the trial (assumed prompt size, not measured): {usd(bound)}")
    spent = await month_spent()
    out(f"Month so far: {usd(spent)} of {usd(cap_micro)}")
    outcome = Step2Outcome(
        plan, [], [], list(plan.jobs), "not run", spent_before_micro=spent, limit_micro=cap_micro
    )
    if holder is not None:
        holder.append(outcome)
    trial_bound = estimate_before_trial_micro(trial_jobs, max_tokens, max_calls)
    out(
        f"The trial's worst case, all {len(trial_jobs)} trips together: {usd(trial_bound)} "
        "(information only: each trip is checked alone, with the month read fresh before it)"
    )
    index = 0
    in_full_set = False
    try:
        for job in trial_jobs:
            # Each trial trip alone (owner, 9 Dec 2026): the month as the ledger holds it now, plus
            # this trip's own worst case, must fit. The gateway's checks stay the hard stop.
            trip_bound = estimate_before_trial_micro([job], max_tokens, max_calls)
            trip_spent = await month_spent()
            if trip_spent + trip_bound > cap_micro:
                more = " more" if outcome.trial else ""
                out(
                    f"The trial trip's estimate ({usd(trip_bound)}) plus the month "
                    f"({usd(trip_spent)}) passes {usd(cap_micro)}: nothing{more} was run."
                )
                outcome.note = f"a trial trip does not fit the month ({job.label()})"
                return outcome
            run = await driver(job)
            result = _result(job, run, checks[job.case_id])
            if run.refused:
                outcome.refused.append(result)
                out("A call was refused during the trial: nothing more was run.")
                outcome.note = "refused in the trial"
                return outcome
            outcome.trial.append(result)
            # An error is a result to score (the baseline can end a trip in one), and the
            # estimate is per message actually sent, so an errored trip still measures its cost.
            # It can't when no call was made, or when the opening messages weren't all sent.
            stop = None
            if result.calls == 0:
                stop = "made no model call"
            elif result.sent < len(job.script.messages):
                stop = "sent too few messages"
            if stop is not None:
                outcome.note = (
                    f"a trial trip {stop} ({job.label()}): its cost can't give an estimate"
                )
                out(f"{outcome.note}: nothing more was run.")
                return outcome
            if result.errored:
                out(f"A trial trip ended in an error ({job.label()}): its cost still counts.")
        estimate = measured_micro(outcome.trial, plan.jobs)
        spent = await month_spent()
        out(
            f"Trial: {usd(sum(t.cost_micro for t in outcome.trial))}. "
            f"Measured estimate: {usd(estimate)}"
        )
        if spent + estimate > cap_micro:
            outcome.needed_limit_micro = spent + estimate
            outcome.note = "the estimate does not fit"
            out(
                f"The estimate ({usd(estimate)}) plus the month ({usd(spent)}) passes "
                f"{usd(cap_micro)}: nothing more was run. A monthly limit of "
                f"{usd_up(spent + estimate)} would fit; the owner decides whether to raise it "
                "(--monthly-limit-usd)."
            )
            return outcome

        in_full_set = True
        for index, job in enumerate(plan.jobs):
            run = await driver(job)
            result = _result(job, run, checks[job.case_id])
            if run.refused:
                never = len(plan.jobs) - index - 1  # the refused trip is reported on its own
                out(f"A call was refused: the report is partial ({never} not run).")
                outcome.refused.append(result)
                outcome.missing = plan.jobs[index + 1 :]  # the refused trip has its own heading
                outcome.status = "partial"
                outcome.note = "refused"
                return outcome
            outcome.results.append(result)
        outcome.missing = []
        outcome.status = "complete"
        return outcome
    except BaseException as error:
        # Any failure, Ctrl+C included (under asyncio.run it can arrive as CancelledError), ends as
        # a partial report with what was done: never lose the record. An interrupt is re-raised.
        name = type(error.original if isinstance(error, TripFailed) else error).__name__
        outcome.note = f"stopped by {name}"
        outcome.status = "partial" if outcome.results else "not run"
        outcome.missing = plan.jobs[len(outcome.results) :]
        if isinstance(error, TripFailed):
            # The trip made calls before it failed: they cost money, so they still count.
            outcome.failed.append(_failed_result(error))
            if in_full_set:
                outcome.missing = plan.jobs[len(outcome.results) + 1 :]
        out(f"The run stopped ({name}): the report holds what was done.")
        if not isinstance(error, Exception):
            raise
        return outcome
    finally:
        try:
            outcome.spent_after_micro = await month_spent()
            out(f"Month so far, as the gateway sees it: {usd(outcome.spent_after_micro)}")
        except Exception:
            out("Month so far: not read")
        out(
            f"Cost of this run so far: {usd(outcome.cost_micro)} "
            f"({outcome.trips_run} trips, {outcome.model_calls} model calls)"
        )


def _passes(results: Sequence[JobResult], plan: Plan, case_id: str, design: str, model: str) -> str:
    """Passes out of the runs completed: a run passes when every script of the case passed. The
    case's scripts come from the plan, never from the results, so a run stopped partway through
    a case is not scored on the scripts that did run."""
    wanted = [
        r for r in results if (r.job.case_id, r.job.design, r.job.model) == (case_id, design, model)
    ]
    by_run: dict[int, list[JobResult]] = {}
    for r in wanted:
        by_run.setdefault(r.job.run_index, []).append(r)
    scripts = {j.script_name for j in plan.jobs if j.case_id == case_id}
    done = {i: rs for i, rs in by_run.items() if {r.job.script_name for r in rs} == scripts}
    if not done:
        return "not run"
    passed = sum(all(r.passed for r in rs) for rs in done.values())
    return f"{passed}/{len(done)}"


# One fixed line under the cost tables: the two designs do not read the same text.
TOKENS_NOTE = (
    "Note: the baseline's web search results go back into its model's context (through the MCP "
    "tool result), so its input tokens on web cases include them. The team's search step shows "
    "no result text to a model."
)


def render_report(outcome: Step2Outcome, *, date: str, commit: str, command: str) -> str:
    plan = outcome.plan
    status: str = outcome.status
    if status == "not run" and not outcome.results and outcome.trips_run > 0:
        status = "not run (only the trial ran: the cost shown is the trial's)"
    lines = [
        f"# Evaluation report: build step {outcome.plan.step}",
        "",
        f"Status: {status}",
        f"Date: {date}",
        f"HEAD when run: {commit}",
        f"Command: `{command}`",
        f"Monthly limit used: {usd(outcome.limit_micro)}",
        f"Month's spend before this run (as given): {usd(outcome.spent_before_micro)}",
        "",
        plan.size_line(),
        plan.cases_line(),
        f"Trips run: {outcome.trips_run}",
        f"The trial's {len(outcome.trial)} trips and "
        f"{len(outcome.refused) + len(outcome.failed)} stopped or refused trips count "
        "toward the trips, calls and cost but are not scored.",
        f"Model calls: {outcome.model_calls}",
        f"Total cost: {usd(outcome.cost_micro)}",
        "Month's spend after this run, from the gateway's ledger: "
        + ("not read" if outcome.spent_after_micro is None else usd(outcome.spent_after_micro)),
    ]
    if outcome.note:
        lines.append(f"Note: {outcome.note}")
    if outcome.needed_limit_micro is not None:
        lines.append(
            f"A monthly limit of {usd_up(outcome.needed_limit_micro)} would fit the full set."
        )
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
            team = _passes(outcome.results, plan, case_id, "team", model)
            base = _passes(outcome.results, plan, case_id, "baseline", model)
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
    lines += ["", TOKENS_NOTE, "", "## Why runs failed", ""]
    failures: Counter[tuple[str, str, str, str, str]] = Counter(
        (r.job.model, r.job.design, r.job.case_id, r.job.script_name, r.reason)
        for r in outcome.results
        if not r.passed
    )
    if not failures:
        lines.append("No scored run failed.")
    else:
        lines += [
            "| Model | Design | Case | Script | Reason | Runs |",
            "|---|---|---|---|---|---|",
        ]
        # Model and design in the plan's order, then case, script, and the commonest reason first.
        order = {m: i for i, m in enumerate(plan.models)}
        designs = {d: i for i, d in enumerate(plan.designs)}
        for (model, design, case_id, script, reason), runs in sorted(
            failures.items(),
            key=lambda item: (
                order[item[0][0]],
                designs[item[0][1]],
                item[0][2],
                item[0][3],
                -item[1],
            ),
        ):
            lines.append(f"| {model} | {design} | `{case_id}` | {script} | {reason} | {runs} |")
    stopped = [*outcome.refused, *outcome.failed]
    if stopped:
        lines += [
            "",
            "## Stopped or refused (partly ran)",
            "",
            "These trips made model calls before the gateway refused one or an error stopped "
            "them. Their calls and cost are counted above; they are not scored.",
            "",
        ]
        lines += [
            f"- {r.job.label()}" + (f": {r.reason}" if r in outcome.failed else "") for r in stopped
        ]
    if outcome.missing:
        lines += ["", "## Not run", ""]
        lines += [f"- {j.label()}" for j in outcome.missing]
    return "\n".join(lines) + "\n"


def load_plan(travellers: Path, case_ids: Sequence[str], *, step: int = 2) -> Plan:
    """The scripts of each case: every file whose name starts with the case ID in lower case."""
    from app.evals.travellers import load_traveller

    scripts: dict[str, list[tuple[str, ScriptedTraveller]]] = {}
    for case_id in case_ids:
        files = sorted(travellers.glob(f"{case_id.lower()}-*.json"))
        if files:
            scripts[case_id] = [(f.name, load_traveller(f)) for f in files]
    return replace(build_plan(scripts), step=step)


def print_dry_run(
    plan: Plan, *, already_spent_micro: int, cap_micro: int, max_tokens: int, max_calls: int
) -> None:
    """The size and the estimate, and no call."""
    print(plan.size_line())
    print(plan.cases_line())
    print(
        "Estimate before the trial (assumed prompt size, not measured): "
        f"{usd(estimate_before_trial_micro(plan.jobs, max_tokens, max_calls))} "
        f"(up to {max_calls} calls per message, the gateway's own limit, each reserving the "
        f"ceiling for {PROMPT_TOKENS_ESTIMATE} prompt tokens and {max_tokens} output tokens, "
        "at the prices in app/llm/prices.py)"
    )
    print(f"Month so far: {usd(already_spent_micro)} of {usd(cap_micro)} (as given, not measured)")
    print("Dry run: no model call was made. The measured estimate comes after the trial.")


@contextmanager
def sigterm_exits() -> Iterator[None]:
    """While the block runs, SIGTERM (`docker stop`, a CI cancel) raises `SystemExit`, so the
    `finally` blocks stop the database container and the partial report is written. The old
    handler comes back after. Only the main thread can set a handler; elsewhere this does
    nothing."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(signum: int, frame: Any) -> None:
        raise SystemExit(128 + signum)

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


async def run_real(
    plan: Plan,
    *,
    already_spent_micro: int,
    cap_usd: Decimal,
    max_tokens: int,
    max_calls: int,
    command: str,
    write_report: Callable[[str], None],
    database: Callable[[], AbstractContextManager[str]] | None = None,
    make_driver: Callable[[str, Path, Decimal], Any] | None = None,
) -> int:
    """Run for real: a throwaway database seeded with the month's spend, the trial, the full set.
    `write_report` gets the report text, also when the run is interrupted (then the interrupt is
    re-raised). `database` and `make_driver` are for tests."""
    import os
    from datetime import date

    from app.evals.runner import current_commit
    from app.evals.trips import RealDriver, throwaway_database
    from app.main import SCRIPTED_SEARCH

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set: put it on the command, not in a file.")
        return 2
    cap_micro = int(cap_usd * MICRO_USD)
    held: list[Step2Outcome] = []

    def finish(outcome: Step2Outcome) -> None:
        if outcome.trips_run == 0:
            return  # nothing ran: leave an earlier report alone
        write_report(
            render_report(
                outcome, date=date.today().isoformat(), commit=current_commit(), command=command
            )
        )

    with sigterm_exits(), (database or throwaway_database)() as url:
        driver = (make_driver or RealDriver)(url, SCRIPTED_SEARCH, cap_usd)
        try:
            # The database starts empty: one row for the month so far, so the gateway's monthly
            # check, the runner's gates and the report all see the same total.
            await driver.seed(already_spent_micro)
            outcome = await run_step2(
                plan,
                driver,
                month_spent=driver.month_spent,
                cap_micro=cap_micro,
                max_tokens=max_tokens,
                max_calls=max_calls,
                holder=held,
            )
        except BaseException:
            if held:
                finish(held[0])
            raise
        finally:
            await driver.aclose()
    finish(outcome)
    print(
        f"Status: {outcome.status}. Trips run: {outcome.trips_run}. "
        f"Model calls: {outcome.model_calls}. Cost: {usd(outcome.cost_micro)}"
    )
    # Exit 0 whatever the scores (the step 2 gate judges them), but not when the run stopped
    # before the end: a green make target would hide a partial report.
    return 0 if outcome.status == "complete" and not outcome.note.startswith("stopped by") else 1
