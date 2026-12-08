"""The checks that score the step 2 evaluation cases by what the traveller got.

`CHECKS` maps a case ID (docs/evaluations/cases.md) to its check. A case is `built` once it has an
entry here. Checks never read which route or agent ran: the single-agent baseline has no
classifier, so they score outcomes only.
"""

from app.evals.checks._types import Check, CheckResult, RunRecord
from app.evals.checks.brief import BRIEF_CHECKS
from app.evals.checks.intent import INTENT_CHECKS
from app.evals.checks.widgets import WIDGET_CHECKS

CHECKS: dict[str, Check] = {**INTENT_CHECKS, **BRIEF_CHECKS, **WIDGET_CHECKS}

__all__ = ["CHECKS", "Check", "CheckResult", "RunRecord"]
