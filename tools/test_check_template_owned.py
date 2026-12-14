"""Tests for tools/check_template_owned.py and the FastAPI template-owned list.

The list of files the template ships is recorded in tools/data/template-fastapi-files.json, because
CI cannot reach the template repository. Issue #329.
"""

from __future__ import annotations

import fnmatch
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import check_template_owned as cto  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "tools" / "data" / "template-fastapi-files.json"


def _owners() -> dict[str, list[str]]:
    return cto.owned_patterns(ROOT)


def test_the_record_names_the_template_commit_in_use():
    record = json.loads(RECORD.read_text())
    answers = (ROOT / ".copier-answers.fastapi.yml").read_text()
    commit = re.search(r"^_commit: (\S+)$", answers, re.MULTILINE)
    assert commit and record["tag"] == commit.group(1)
    assert record["captured"] and record["source"].startswith("https://github.com/")


def test_every_template_test_file_is_listed():
    record = json.loads(RECORD.read_text())
    owners = _owners()["fastapi"]
    shipped_here = [f for f in record["files"] if (ROOT / f).is_file()]
    assert shipped_here, "no template test file found in the repository"
    missing = [f for f in shipped_here if not any(fnmatch.fnmatch(f, p) for p in owners)]
    assert missing == []


def test_a_template_test_file_gets_the_warning():
    assert cto.owner_of("backend/tests/test_db.py", _owners()) == "fastapi"


def test_a_project_test_file_gets_no_warning():
    assert cto.owner_of("backend/tests/test_recorded.py", _owners()) is None
