"""The checks that score the evaluation cases by what the traveller got.

`CHECKS` maps a case ID (docs/evaluations/cases.md) to its check. A case is `built` once it has an
entry here. Checks never read which route or agent ran: the single-agent baseline has no
classifier, so they score outcomes only.
"""

from app.evals.checks._types import Check, CheckResult, RunRecord
from app.evals.checks.brief import BRIEF_CHECKS
from app.evals.checks.guides import GUIDE_CHECKS
from app.evals.checks.intent import INTENT_CHECKS
from app.evals.checks.place import STEP_3_CHECKS
from app.evals.checks.widgets import WIDGET_CHECKS

STEP_2_CHECKS: dict[str, Check] = {**INTENT_CHECKS, **BRIEF_CHECKS, **WIDGET_CHECKS}
CHECKS: dict[str, Check] = {**STEP_2_CHECKS, **STEP_3_CHECKS, **GUIDE_CHECKS}
# What `--step N` runs: the cases built by that step and the ones before it.
UP_TO_STEP: dict[int, dict[str, Check]] = {2: STEP_2_CHECKS, 3: CHECKS}

__all__ = ["CHECKS", "STEP_2_CHECKS", "UP_TO_STEP", "Check", "CheckResult", "RunRecord"]
