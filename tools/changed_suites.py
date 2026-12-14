#!/usr/bin/env python3
"""Can this branch affect a test suite? Used by `make check-fast` (#251, #334).

Usage: changed_suites.py SUITE, where SUITE is `backend`, `website` (the website's unit tests) or
`browser` (the build and browser tests). Exit code 0 means "run the suite". SKIP (10) means "no
change can affect it". Any other code, such as 1 from a crash or 2 for a wrong argument, also runs
the suite: running the tests is the safe side. One line says why, for the make output.

It compares with the merge base with origin/main, and also counts uncommitted and untracked files,
with renames counted at both their old and new paths. When origin/main is missing or git fails, it
says "run". A path no rule names runs the backend and website unit tests. For a run by hand,
FAST_ALL=1 runs every suite; FAST_E2E=1 or 0 forces the browser tests on or off (FAST_ALL wins).
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

SKIP = 10
SUITES = ("backend", "website", "browser")
ALL = frozenset(SUITES)
UNIT = frozenset({"backend", "website"})
NONE: frozenset[str] = frozenset()

# Checked in this order; the first match decides for a path. A prefix ending in "/" matches a folder.
# Which suite reads what was checked on 14 Dec 2026 (docs/superpowers/plans/2026-12-14-check-fast-skips.md).
RULES: tuple[tuple[tuple[str, ...], frozenset[str]], ...] = (
    (("Makefile", "mk/", ".python-version", ".node-version", "compose.yaml", "backend/pyproject.toml",
      "backend/uv.lock", "frontend/package.json", "frontend/pnpm-lock.yaml",
      "frontend/pnpm-workspace.yaml"), ALL),
    (("schemas/",), ALL),
    (("tools/",), UNIT),
    (("docs/evaluations/", "docs/product/"), frozenset({"backend"})),
    (("backend/src/app/data/",), UNIT),
    (("backend/", "evals/"), frozenset({"backend"})),
    (("frontend/",), frozenset({"website", "browser"})),
    (("docs/", "floorplan/", "apphost/", ".claude/", ".github/", "LICENSE"), NONE),
)


def suites_for(path: str) -> frozenset[str]:
    """The suites a change to this path can affect."""
    for prefixes, suites in RULES:
        if any(path == p or (p.endswith("/") and path.startswith(p)) for p in prefixes):
            return suites
    if "/" not in path and path.endswith(".md"):
        return NONE
    return UNIT


def git(root: Path, *args: str) -> str | None:
    """The output of a git command, or None when it fails, times out or git is missing."""
    try:
        run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                             timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return run.stdout if run.returncode == 0 else None


def changed_paths(root: Path) -> list[str] | None:
    """Every path changed against the merge base, or None when that can't be worked out."""
    base = git(root, "merge-base", "HEAD", "origin/main")
    if base is None:
        return None
    # -z gives raw paths (no quoting of unusual names); --no-renames lists a rename as a delete
    # and an add, so both its old and new paths are seen.
    committed = git(root, "diff", "--name-only", "--no-renames", "-z", base.strip(), "HEAD")
    # --porcelain=v1 -z entries are "XY path", NUL-separated; --untracked-files=all lists each
    # file in a new folder.
    status = git(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    if committed is None or status is None:
        return None
    return [n for n in committed.split("\0") if n] + [e[3:] for e in status.split("\0") if e]


def decide(root: Path, env: Mapping[str, str], suite: str) -> tuple[bool, str]:
    """Whether to run the suite, and the line to print."""
    def running(why: str) -> tuple[bool, str]:
        return True, f"{suite} tests: running ({why})"

    if env.get("FAST_ALL") == "1":
        return running("FAST_ALL=1")
    forced = env.get("FAST_E2E")
    if suite == "browser" and forced in ("0", "1"):
        if forced == "1":
            return running("FAST_E2E=1")
        return False, f"{suite} tests skipped: FAST_E2E=0"
    paths = changed_paths(root)
    if paths is None:
        return running("could not compare with origin/main")
    for path in paths:
        if suite in suites_for(path):
            return running(f"{path} changed")
    return False, (f"{suite} tests skipped: no change they can be affected by, compared with "
                   "origin/main (FAST_ALL=1 runs them; CI runs them)")


def main(argv: Sequence[str]) -> int:
    if len(argv) != 1 or argv[0] not in SUITES:
        print(f"usage: changed_suites.py {'|'.join(SUITES)}", file=sys.stderr)
        return 2
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    root = Path(top.strip() if top else ".").resolve()
    run, line = decide(root, os.environ, argv[0])
    print(line)
    return 0 if run else SKIP


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
