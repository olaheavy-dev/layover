"""Tests for tools/website_changed.py (#251). Run with: make check-design."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import website_changed as wc  # noqa: E402

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
}


class WebsiteChanged(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.write("backend/app.py", "one\n")
        self.write("frontend/page.tsx", "one\n")
        self.write("schemas/a.json", "{}\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        # A stand-in for origin/main at the base commit, and a feature branch.
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", "-c", "feature")

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True,
                       env={**os.environ, **GIT_ENV})

    def write(self, name: str, text: str) -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")

    def commit(self, name: str) -> None:
        self.write(name, "changed\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def changed(self) -> bool:
        return wc.website_changed(self.repo, {})

    def test_committed_frontend_is_changed(self) -> None:
        self.commit("frontend/page.tsx")
        self.assertTrue(self.changed())

    def test_committed_schemas_is_changed(self) -> None:
        self.commit("schemas/a.json")
        self.assertTrue(self.changed())

    def test_backend_only_is_not_changed(self) -> None:
        self.commit("backend/app.py")
        self.assertFalse(self.changed())

    def test_uncommitted_frontend_is_changed(self) -> None:
        self.write("frontend/page.tsx", "edited\n")
        self.assertTrue(self.changed())

    def test_untracked_frontend_is_changed(self) -> None:
        self.write("frontend/new.tsx", "new\n")
        self.assertTrue(self.changed())

    def test_no_origin_main_is_changed(self) -> None:
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.assertTrue(self.changed())

    def test_fast_e2e_forces(self) -> None:
        self.commit("backend/app.py")
        self.assertTrue(wc.website_changed(self.repo, {"FAST_E2E": "1"}))
        self.commit("frontend/page.tsx")
        self.assertFalse(wc.website_changed(self.repo, {"FAST_E2E": "0"}))


if __name__ == "__main__":
    unittest.main()
