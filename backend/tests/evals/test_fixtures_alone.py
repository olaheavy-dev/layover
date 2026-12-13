"""#284: an eval test must pass when it runs alone, not only inside the whole `tests/evals` run.

Expected failure before the fix: the subprocess run exits 1 with "requested an async fixture
'one_event_loop' ... with no plugin or hook that handled it" (a sync test does not ask for
`anyio_backend`, so anyio's plugin skips the session-wide async autouse fixture). No model, no
database and no network: the test it runs is a sync test that only writes a file.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
SYNC_TEST = "test_a_report_is_written_in_place_when_nothing_is_there_to_keep"
RUNNER = "tests/evals/test_runner.py"
# Exactly one test passed: "11 passed" must not count.
ONE_PASSED = re.compile(r"(?<!\d)1 passed")


def run_pytest(*args: str) -> subprocess.CompletedProcess[str]:
    """A fresh pytest process in `backend/`, with this process's environment."""
    return subprocess.run(  # noqa: S603 - this interpreter, running a test of this repository
        [sys.executable, "-m", "pytest", *args, "-p", "no:cacheprovider"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def test_a_sync_eval_test_passes_when_run_alone() -> None:
    done = run_pytest(f"{RUNNER}::{SYNC_TEST}")
    assert done.returncode == 0, done.stdout + done.stderr
    assert ONE_PASSED.search(done.stdout), done.stdout


def test_a_sync_eval_test_passes_when_picked_with_k() -> None:
    done = run_pytest(RUNNER, "-k", "in_place")
    assert done.returncode == 0, done.stdout + done.stderr
    assert ONE_PASSED.search(done.stdout), done.stdout
