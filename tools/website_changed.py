#!/usr/bin/env python3
"""Does this branch change the website or the contract? Used by `make check-fast` (#251).

Exit code 0 means "changed" (run the browser tests). SKIP (10) means "not changed" (skip them).
Any other code, such as 1 from a crash, also runs them: running the tests is the safe side.
It compares with the merge base with origin/main, and also counts uncommitted and untracked
files, with renames counted at both their old and new paths. When origin/main is missing or git
fails, it says "changed". FAST_E2E=1 forces "changed" and FAST_E2E=0 forces "not changed", for a
run by hand.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

PATHS = ("frontend/", "schemas/")
SKIP = 10


def git(root: Path, *args: str) -> str | None:
    """The output of a git command, or None when it fails, times out or git is missing."""
    try:
        run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                             timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return run.stdout if run.returncode == 0 else None


def touches(names: list[str]) -> bool:
    return any(name.startswith(PATHS) for name in names)


def website_changed(root: Path, env: Mapping[str, str]) -> bool:
    forced = env.get("FAST_E2E")
    if forced in ("0", "1"):
        return forced == "1"
    base = git(root, "merge-base", "HEAD", "origin/main")
    if base is None:
        return True
    # -z gives raw paths (no quoting of unusual names); --no-renames lists a rename as a delete
    # and an add, so both its old and new paths are seen.
    committed = git(root, "diff", "--name-only", "--no-renames", "-z", base.strip(), "HEAD")
    # --porcelain=v1 -z entries are "XY path", NUL-separated; --untracked-files=all lists each
    # file in a new folder.
    status = git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    if committed is None or status is None:
        return True
    return touches(committed.split("\0")) or touches([e[3:] for e in status.split("\0") if e])


def main() -> int:
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    root = Path(top.strip() if top else ".").resolve()
    return 0 if website_changed(root, os.environ) else SKIP


if __name__ == "__main__":
    sys.exit(main())
