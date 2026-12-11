#!/usr/bin/env python3
"""Does this branch change the website or the contract? Used by `make check-fast` (#251).

Exit code 0 means "changed" (run the browser tests); 1 means "not changed" (skip them).
It compares with the merge base with origin/main, and also counts uncommitted and untracked
files. When origin/main is missing or git fails, it says "changed": running the tests is the
safe side. FAST_E2E=1 forces "changed" and FAST_E2E=0 forces "not changed", for a run by hand.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

PATHS = ("frontend/", "schemas/")


def git(root: Path, *args: str) -> str | None:
    """The output of a git command, or None when it fails."""
    run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=30,
                         check=False)
    return run.stdout if run.returncode == 0 else None


def touches(names: str) -> bool:
    return any(line.startswith(PATHS) for line in names.splitlines())


def website_changed(root: Path, env: Mapping[str, str]) -> bool:
    forced = env.get("FAST_E2E")
    if forced in ("0", "1"):
        return forced == "1"
    base = git(root, "merge-base", "HEAD", "origin/main")
    if base is None:
        return True
    committed = git(root, "diff", "--name-only", base.strip(), "HEAD")
    # --porcelain lines look like "XY path"; --untracked-files=all lists each file in a new folder.
    status = git(root, "status", "--porcelain", "--untracked-files=all")
    if committed is None or status is None:
        return True
    return touches(committed) or touches("\n".join(line[3:] for line in status.splitlines()))


def main() -> int:
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    root = Path(top.strip() if top else ".").resolve()
    return 0 if website_changed(root, os.environ) else 1


if __name__ == "__main__":
    sys.exit(main())
