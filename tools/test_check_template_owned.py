"""Tests for tools/check_template_owned.py and the FastAPI template-owned list.

The list of files the template ships is recorded in tools/data/template-fastapi-files.json, because
CI cannot reach the template repository. Issue #329. Run with: make check-design.
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import check_template_owned as cto  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "tools" / "data" / "template-fastapi-files.json"


class TemplateOwnedFastapi(unittest.TestCase):
    def setUp(self) -> None:
        self.owners = cto.owned_patterns(ROOT)

    def test_the_record_names_the_template_commit_in_use(self) -> None:
        record = json.loads(RECORD.read_text())
        answers = (ROOT / ".copier-answers.fastapi.yml").read_text()
        commit = re.search(r"^_commit: (\S+)$", answers, re.MULTILINE)
        self.assertIsNotNone(commit)
        self.assertEqual(record["tag"], commit.group(1))
        self.assertTrue(record["captured"])
        self.assertTrue(record["source"].startswith("https://github.com/"))

    def test_every_template_test_file_is_listed(self) -> None:
        record = json.loads(RECORD.read_text())
        shipped_here = [f for f in record["files"] if (ROOT / f).is_file()]
        self.assertTrue(shipped_here, "no template test file found in the repository")
        missing = [f for f in shipped_here if cto.owner_of(f, self.owners) != "fastapi"]
        self.assertEqual(missing, [])

    def test_a_template_test_file_gets_the_warning(self) -> None:
        self.assertEqual(cto.owner_of("backend/tests/test_db.py", self.owners), "fastapi")

    def test_a_project_test_file_gets_no_warning(self) -> None:
        self.assertIsNone(cto.owner_of("backend/tests/test_recorded.py", self.owners))


if __name__ == "__main__":
    unittest.main()
