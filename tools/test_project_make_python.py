"""The project's make files run Python tools with the pinned Python, never the machine's own
python3 (#173). Run with: make check-design."""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The project's own make files (each says "not a template layer"); template layers own the rest.
PROJECT_MAKE_FILES = sorted(
    path for path in (ROOT / "mk").glob("*.mk") if "not a template layer" in path.read_text("utf-8")
)
BARE_PYTHON = re.compile(r"(^|\s)python3?(\s|$)")
COMMANDS = re.compile(r"&&|\|\||[;|]")
SETTINGS = re.compile(r"^[\s@+-]*(?:\w+=\S*\s+)*")  # make's @+- prefixes and NAME=value settings


def calls_system_python(command: str) -> bool:
    """True for a command that runs python3 directly. One run through uv (for example the
    backend's `uv --directory backend run ... python`) already gets the pinned Python."""
    return bool(BARE_PYTHON.search(command)) and not SETTINGS.sub("", command).startswith("uv ")


class ProjectMakePython(unittest.TestCase):
    def test_project_make_files_are_found(self) -> None:
        names = {path.name for path in PROJECT_MAKE_FILES}
        self.assertTrue({"design.mk", "numeric.mk", "aspire.mk"} <= names, names)

    def test_recipes_never_call_the_system_python(self) -> None:
        # A machine whose python3 is older than the pinned one (3.11 on the agent sandbox, 3.12
        # in CI) fails on newer syntax, as tools/test_check_boards.py did on 30 Nov 2026.
        found = [
            f"{path.name}:{number}: {line.strip()}"
            for path in PROJECT_MAKE_FILES
            for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1)
            if line.startswith("\t") and any(map(calls_system_python, COMMANDS.split(line)))
        ]
        self.assertEqual(found, [], "use $(TOOLS_PYTHON) instead of python3")

    def test_each_command_on_a_line_is_checked(self) -> None:
        self.assertTrue(calls_system_python("\tPYTHONDONTWRITEBYTECODE=1 python3 tools/x.py"))
        self.assertTrue(any(map(calls_system_python, COMMANDS.split("\tuv sync && python3 x.py"))))
        self.assertFalse(calls_system_python("\tuv --directory backend run python -m app"))
        self.assertFalse(calls_system_python("\t@A=1 $(TOOLS_PYTHON) tools/x.py"))

    def test_make_files_avoid_functions_macos_make_lacks(self) -> None:
        # macOS ships GNU Make 3.81; $(file ...) needs Make 4 and returns nothing on 3.81, so
        # every target stopped on the owner's Mac (#338). CI runs Make 4 and can't catch it.
        found = [
            f"{path.name}:{number}: {line.strip()}"
            for path in PROJECT_MAKE_FILES
            for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1)
            if "$(file " in line and not line.lstrip().startswith("#")
        ]
        self.assertEqual(found, [], "use $(shell cat ...) instead of $(file <...)")

    def test_this_suite_runs_on_the_pinned_python(self) -> None:
        # make check-design runs this file with $(TOOLS_PYTHON), so this proves the pinned
        # interpreter ran, not the machine's own python3.
        pinned = (ROOT / ".python-version").read_text("utf-8").strip()
        running = f"{sys.version_info.major}.{sys.version_info.minor}"
        self.assertEqual(running, pinned, "run with make check-design")

    def test_record_overpass_exists_and_holds_no_key(self) -> None:
        # The owner runs `make record-overpass` (#304); the recipe reads one line of the git-ignored
        # settings file at run time, so a dry run prints the command and never a key.
        self.assertIn("recordings.mk", {path.name for path in PROJECT_MAKE_FILES})
        dry = subprocess.run(
            ["make", "-n", "record-overpass"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
        self.assertIn("OVERPASS_CH_KEY", dry)
        self.assertIn("-k overpass", dry)
        self.assertNotIn("ovp_", dry)


if __name__ == "__main__":
    unittest.main()
