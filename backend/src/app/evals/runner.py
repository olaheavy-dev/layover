"""Run the evaluation cases: `python -m app.evals.runner [--case ID | --report PATH]`.

Prints one line per case (`PASS`, `SCHEMA PASS (full case needs step N)`, `FAIL`,
`NOT RUN (needs step N)`, or `BUILT (run with --step 2)` for a case whose check exists) and a
total; exits 1 on any `FAIL`. Without `--step`, only the schema part of the WIDGET cases runs,
and it reports `SCHEMA PASS`, never `PASS`: the case's other rules (labels, "Not known",
never "safe") are not checked here. The one exception is a case code can check alone
(`checks/code_only.py`: WIDGET-22), which reports `PASS`. There are no model calls without
`--step`.

The other built cases (trips on the real models, the team against the baseline) run with
`--step 2` or `--step 3`, or `make eval-step2` and `make eval-step3`; a step runs its own cases
and the earlier ones. That spends money, so it needs
`--already-spent-usd`, and exits non-zero when the run stopped before the end.

`--report PATH` also writes a Markdown baseline (quality, speed in milliseconds, tokens, trip set)
to PATH, for the build gates.

N is the build step that adds the case, read from the "Evaluation cases it adds" column of the
build-order table in docs/product/01-research-and-direction.md section 4. A case listed in more than
one step (a WIDGET case also appears in step 1 for its schema) takes the last step listed.
"""

import argparse
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path

from app.evals.cases import CASES_MD, REPO_ROOT, Case, parse_cases
from app.evals.checks import STEP_2_CHECKS
from app.evals.checks.code_only import CODE_CHECKS
from app.evals.checks.widget_schemas import check_widget_samples, widget_kind
from app.llm.core.prices import MICRO_USD

DIRECTION_MD = REPO_ROOT / "docs" / "product" / "01-research-and-direction.md"

_STEP_ROW = re.compile(r"^\|\s*(\d+)\.\s[^|]*\|[^|]*\|([^|]*)\|")
_RANGE = re.compile(r"`([A-Z]+)-(\d+)`(?:\s+to\s+`([A-Z]+)-(\d+)`)?")


ALREADY_SPENT_HELP = (
    "with --step: what this calendar month (UTC) has already cost; required for a real run, "
    "because the throwaway database cannot know. A run that crosses the 1st (UTC) starts a new "
    "month: the spend you give then counts for the old month only."
)


class Outcome(Enum):
    # S105: these are outcome names, not passwords
    SCHEMA_PASS = "SCHEMA PASS"  # noqa: S105
    PASS = "PASS"  # noqa: S105
    FAIL = "FAIL"
    NOT_RUN = "NOT RUN"
    WITHDRAWN = "WITHDRAWN"


@dataclass(frozen=True)
class Result:
    case: Case
    outcome: Outcome
    detail: str = ""
    step: int | None = None

    @property
    def run_with(self) -> int:
        """The `--step` that runs a built case: the first set of checks that has it."""
        return 2 if self.case.case_id in STEP_2_CHECKS else 3

    def line(self) -> str:
        if self.outcome is Outcome.NOT_RUN and self.case.status == "built":
            return f"BUILT (run with --step {self.run_with}, make eval-step{self.run_with})"
        if self.outcome is Outcome.NOT_RUN:
            return f"NOT RUN (needs step {self.step})"
        if self.outcome is Outcome.SCHEMA_PASS:
            if self.case.status == "built":
                return f"SCHEMA PASS; full case built (run with --step {self.run_with})"
            return f"SCHEMA PASS (full case needs step {self.step})"
        return str(self.outcome.value)


def build_step_map(path: Path = DIRECTION_MD) -> dict[str, int]:
    """Case ID -> the build step that adds it, from the section 4 table. Later steps win."""
    steps: dict[str, int] = {}
    in_order = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            in_order = line.startswith("## 4.")
            continue
        row = _STEP_ROW.match(line) if in_order else None
        if not row:
            continue
        step = int(row.group(1))
        for area, first, area_end, last in _RANGE.findall(row.group(2)):
            end = last or first
            if area_end and area_end != area:
                raise ValueError(f"step {step}: range crosses areas: {area} to {area_end}")
            width = len(first)
            for n in range(int(first), int(end) + 1):
                steps[f"{area}-{n:0{width}d}"] = step
    return steps


def run_case(case: Case, steps: dict[str, int]) -> Result:
    if case.status == "withdrawn":
        return Result(case, Outcome.WITHDRAWN)
    step = steps.get(case.case_id)
    if step is None:
        return Result(case, Outcome.FAIL, "no build step lists this case in 01 section 4")
    if case.status == "built" and case.case_id in CODE_CHECKS:
        ok, detail = CODE_CHECKS[case.case_id]()
        return Result(case, Outcome.PASS if ok else Outcome.FAIL, detail, step)
    if case.area == "Widget" and case.scored_by == "code":
        kind = widget_kind(case.title)
        if kind is None:
            return Result(case, Outcome.FAIL, "no widget kind in the case title")
        ok, detail = check_widget_samples(kind)
        if not ok:
            return Result(case, Outcome.FAIL, detail)
        return Result(case, Outcome.SCHEMA_PASS, detail, step)
    return Result(case, Outcome.NOT_RUN, "needs a later build step", step)


def run_cases(cases: list[Case], steps: dict[str, int]) -> list[Result]:
    return [run_case(case, steps) for case in cases]


def totals_line(results: list[Result]) -> str:
    count = {o: sum(r.outcome is o for r in results) for o in Outcome}
    return (
        f"total {len(results)}: {count[Outcome.PASS]} PASS, "
        f"{count[Outcome.SCHEMA_PASS]} SCHEMA PASS, {count[Outcome.FAIL]} FAIL, "
        f"{count[Outcome.NOT_RUN]} NOT RUN, {count[Outcome.WITHDRAWN]} WITHDRAWN"
    )


@dataclass(frozen=True)
class ReportInfo:
    date: str
    commit: str
    command: str
    seconds: float
    model_calls: int
    trips_run: int
    scripts_on_disk: int


def current_commit() -> str:
    """`git describe --always --dirty` for HEAD: a short hash (or a tag-based name once a tag
    exists), plus "-dirty" when tracked files have uncommitted changes. "not known" when git is
    missing or fails."""
    try:
        done = subprocess.run(
            ["git", "describe", "--always", "--dirty"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
            cwd=REPO_ROOT,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return "not known"
    return done.stdout.strip() or "not known"


def shown_path(report: Path) -> str:
    """The report's path as shown, relative to the repository. A path outside the repository is
    cut to its file name, so a committed report never holds a local folder."""
    try:
        return report.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return report.name


def report_command(report: Path) -> str:
    """The command line for the report, with the path as `shown_path` gives it."""
    return f"python -m app.evals.runner --report {shown_path(report)}"


def render_report(results: list[Result], info: ReportInfo) -> str:
    if info.model_calls == 0:
        tokens = "none: this run made no model calls"
    else:
        tokens = f"not counted yet ({info.model_calls} model calls)"
    trip_set = "none yet" if info.trips_run == 0 else f"{info.trips_run} trips run"
    lines = [
        "# Evaluation report",
        "",
        f"Date: {info.date}",
        f"HEAD when run: {info.commit}",
        f"Command: `{info.command}`",
        "",
        f"Quality: {totals_line(results)}",
        f"Speed: {round(info.seconds * 1000)} ms for the whole run",
        f"Tokens: {tokens}",
        f"Trip set: {trip_set}",
    ]
    if info.scripts_on_disk > info.trips_run:
        noun = "script" if info.scripts_on_disk == 1 else "scripts"
        lines.append(f"{info.scripts_on_disk} traveller {noun} on disk, not run yet")
    lines += ["", "| Case | Outcome | Detail |", "|---|---|---|"]
    for r in results:
        detail = ""
        if r.outcome is Outcome.FAIL:
            # Keep the detail on one table row: escape pipes, turn line breaks into spaces.
            detail = " ".join(r.detail.replace("|", "\\|").split())
        lines.append(f"| `{r.case.case_id}` | {r.line()} | {detail} |")
    return "\n".join(lines) + "\n"


def report_status(text: str) -> str:
    """The word after `Status:` in a step 2 report ("" when there is none)."""
    for line in text.splitlines():
        if line.startswith("Status:"):
            return line.removeprefix("Status:").split("(")[0].strip()
    return ""


def write_step2_report(path: Path, text: str) -> Path:
    """Write the step 2 report. A run that stopped in the trial never overwrites an earlier report
    whose status is `complete` or `partial`: it goes next to it, as `<name>.not-run<suffix>`."""
    target = path
    if report_status(text) == "not run" and path.exists():
        earlier = report_status(path.read_text(encoding="utf-8"))
        if earlier in ("complete", "partial"):
            target = path.with_name(f"{path.stem}.not-run{path.suffix}")
            print(
                f"The earlier report ({earlier}) was kept. This run stopped in the trial, so its "
                f"report is written next to it: {shown_path(target)}"
            )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"Report written: {shown_path(target)}")
    return target


def _step_main(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if args.step not in (2, 3):
        parser.error("--step takes 2 or 3")
    import asyncio

    from app.evals import step2
    from app.evals.checks import UP_TO_STEP
    from app.settings import Settings

    settings = Settings(_env_file=None)  # the paid run never reads a developer's settings file
    cases = [
        c.case_id
        for c in parse_cases(CASES_MD)
        if c.status == "built" and c.case_id in UP_TO_STEP[args.step]
    ]
    if args.case:
        unknown = [c for c in args.case if c not in cases]
        if unknown:
            parser.error(
                f"unknown case: {', '.join(unknown)} (step {args.step} runs: {', '.join(cases)}); "
                "nothing was run"
            )
        cases = [c for c in cases if c in args.case]
        if args.report and args.report.name == f"build-{args.step}.md":
            parser.error(
                f"build-{args.step}.md is the full-set baseline; a run narrowed with --case "
                "can't write it. Use another path, for example "
                f"docs/evaluations/reports/build-{args.step}-cases.md; nothing was run"
            )
    plan = step2.load_plan(REPO_ROOT / "evals" / "travellers", cases, step=args.step)
    if args.case and set(args.case) - set(plan.case_ids):
        parser.error(
            f"no traveller script for: {', '.join(sorted(set(args.case) - set(plan.case_ids)))} "
            "(evals/travellers/<id>-*.json); nothing was run"
        )
    if args.already_spent_usd is None and not args.dry_run:
        parser.error("a real run needs --already-spent-usd (this month's spend so far)")
    if args.already_spent_usd is not None and args.already_spent_usd < 0:
        parser.error("--already-spent-usd can't be negative")
    already = int((args.already_spent_usd or Decimal(0)) * MICRO_USD)
    cap = (
        settings.llm_monthly_budget_usd
        if args.monthly_limit_usd is None
        else args.monthly_limit_usd
    )
    if cap <= 0:
        parser.error("--monthly-limit-usd must be above 0 (0 or less would stop every run)")
    if args.dry_run:
        step2.print_dry_run(
            plan,
            already_spent_micro=already,
            cap_micro=int(cap * MICRO_USD),
            max_tokens=settings.llm_max_tokens,
            max_calls=settings.agent_max_model_calls,
        )
        return 0
    shown = shown_path(args.report) if args.report else ""
    command = (
        f"python -m app.evals.runner --step {args.step}"
        + "".join(f" --case {c}" for c in args.case or [])
        + (f" --report {shown}" if args.report else "")
    )

    def write_report(text: str) -> None:
        if args.report:
            write_step2_report(args.report, text)

    return asyncio.run(
        step2.run_real(
            plan,
            already_spent_micro=already,
            cap_usd=cap,
            max_tokens=settings.llm_max_tokens,
            max_calls=settings.agent_max_model_calls,
            command=command,
            write_report=write_report,
        )
    )


def main(argv: list[str] | None = None) -> int:
    from app.evals.trips import LEFTOVERS_HELP

    parser = argparse.ArgumentParser(
        prog="python -m app.evals.runner",
        epilog=LEFTOVERS_HELP,
    )
    parser.add_argument(
        "--case",
        action="append",
        help="run one case by ID, for example WIDGET-03; with --step, repeat it to run "
        "only those cases",
    )
    parser.add_argument("--report", type=Path, help="also write a Markdown report to this path")
    parser.add_argument("--step", type=int, help="2 or 3: run trips on the real models")
    parser.add_argument(
        "--dry-run", action="store_true", help="with --step: print size and estimate"
    )
    parser.add_argument(
        "--already-spent-usd",
        type=Decimal,
        default=None,
        help=ALREADY_SPENT_HELP,
    )
    parser.add_argument(
        "--monthly-limit-usd",
        type=Decimal,
        default=None,
        help="with --step: this run's monthly limit (default: the llm_monthly_budget_usd setting). "
        "Only the owner raises it. The owner's approval is given in conversation, so no check can "
        "enforce this rule; the gateway's own monthly limit is the hard stop.",
    )
    args = parser.parse_args(argv)
    if args.step is not None:
        return _step_main(args, parser)
    if args.dry_run:
        parser.error("--dry-run needs --step")
    if args.report and args.case:
        parser.error("--report writes a whole-set baseline; it can't be used with --case")
    if args.case and len(args.case) > 1:
        parser.error("--case can be repeated only with --step")
    started = time.perf_counter()
    cases = parse_cases(CASES_MD)
    if args.case:
        cases = [c for c in cases if c.case_id == args.case[0]]
        if not cases:
            print(f"unknown case: {args.case[0]}")
            return 1
    results = run_cases(cases, build_step_map())
    seconds = time.perf_counter() - started
    for r in results:
        extra = f"  {r.detail}" if r.outcome is Outcome.FAIL and r.detail else ""
        print(f"{r.case.case_id:<12} {r.line()}{extra}")
    print(totals_line(results))
    if args.report:
        info = ReportInfo(
            date=date.today().isoformat(),
            commit=current_commit(),
            command=report_command(args.report),
            seconds=seconds,
            # This path runs no trip and no model: the built cases run with --step 2.
            model_calls=0,
            trips_run=0,
            scripts_on_disk=len(list((REPO_ROOT / "evals" / "travellers").glob("*.json"))),
        )
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(render_report(results, info), encoding="utf-8")
    return 1 if any(r.outcome is Outcome.FAIL for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
