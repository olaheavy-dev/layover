"""`make record-llm` records only the template's cassettes; the agents' cassettes are recorded by
`make record-agents` (issue #179).

Each test runs pytest in a subprocess with `--collect-only`, so no test body runs, no database or
network is touched and nothing calls a model. The hook under test is in tests/agents/conftest.py.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def collect(*args: str, record_agents: bool = False, exit_code: int = 0) -> tuple[list[str], str]:
    """The test ids pytest collects for these arguments, and its whole output. Pytest must end
    with `exit_code` (5 when every test is deselected), so a collection error never passes."""
    env = {k: v for k, v in os.environ.items() if k != "RECORD_AGENTS"}
    if record_agents:
        env["RECORD_AGENTS"] = "1"
    run = subprocess.run(  # noqa: S603 - this interpreter, collecting this project's tests
        [sys.executable, "-m", "pytest", "--collect-only", "-p", "no:randomly", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    output = run.stdout + run.stderr
    assert run.returncode == exit_code, output
    ids = [line for line in run.stdout.splitlines() if "::" in line]
    return ids, output


def test_record_llm_deselects_the_agents_tests() -> None:
    ids, output = collect("tests/agents", "--record-mode=rewrite", exit_code=5)
    # Deselected, not skipped: pytest's summary names them, and no test is left to run.
    assert "deselected" in output
    assert ids == []
    # It says how to record them instead.
    assert "make record-agents" in output


def test_record_agents_still_collects_them() -> None:
    ids, _ = collect("tests/agents", "--record-mode=rewrite", record_agents=True)
    assert any(i.startswith("tests/agents/test_brief.py") for i in ids)


def test_replay_collects_the_agents_tests() -> None:
    ids, _ = collect("tests/agents")
    assert any(i.startswith("tests/agents/test_brief.py") for i in ids)


def test_only_the_agents_folder_is_deselected() -> None:
    both, _ = collect("tests/agents", "tests/test_layover_settings.py", "--record-mode=rewrite")
    assert both, "the template's own tests are still collected"
    assert all(not i.startswith("tests/agents/") for i in both)
    assert any(i.startswith("tests/test_layover_settings.py") for i in both)
