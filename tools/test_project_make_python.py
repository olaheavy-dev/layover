"""The project's make files run Python tools with the pinned Python, never the machine's own
python3 (#173). Run with: python3 -m unittest discover -s tools -p 'test_*.py'."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The project's own make files (each says "not a template layer"); template layers own the rest.
PROJECT_MAKE_FILES = sorted(
    path for path in (ROOT / "mk").glob("*.mk") if "not a template layer" in path.read_text("utf-8")
)
BARE_PYTHON = re.compile(r"(^|[\s;&|(])python3?(\s|$)")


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
            # A command run through uv (for example the backend's `uv --directory backend run ...
            # python`) already gets the pinned Python.
            if line.startswith("\t") and BARE_PYTHON.search(line) and "uv " not in line
        ]
        self.assertEqual(found, [], "use $(TOOLS_PYTHON) instead of python3")

    def test_tools_python_is_the_pinned_version(self) -> None:
        pinned = (ROOT / ".python-version").read_text("utf-8").strip()
        setting = (ROOT / "mk" / "tools-python.mk").read_text("utf-8")
        self.assertIn("--python $(shell cat .python-version)", setting)
        self.assertTrue(pinned, ".python-version is empty")


if __name__ == "__main__":
    unittest.main()
