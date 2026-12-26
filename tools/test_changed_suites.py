"""Tests for tools/changed_suites.py (#251, #334). Run with: make check-design."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import changed_suites as cs  # noqa: E402

def setUpModule() -> None:
    """Drop every GIT_* variable, such as GIT_DIR and GIT_INDEX_FILE, which git sets while a hook
    runs. Left in place, they point these tests' git commands at the real repository, not the
    throwaway one (found when the pre-push hook ran them, #251)."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    patcher = mock.patch.dict(os.environ, clean, clear=True)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
}


ALL = ("backend", "website", "browser")


class ChangedSuites(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        for name in ("backend/src/app/x.py", "frontend/page.tsx", "schemas/a.json",
                     "docs/page.md", "tools/t.py", "Makefile"):
            self.write(name, "one\n")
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

    def runs(self, env: dict[str, str] | None = None) -> set[str]:
        """The suites that run for the current state of the throwaway repository."""
        return {s for s in ALL if cs.decide(self.repo, env or {}, s)[0]}

    def check(self, expected: tuple[str, ...], env: dict[str, str] | None = None) -> None:
        self.assertEqual(self.runs(env), set(expected))

    # --- which paths run which suite (the plan's table) ---

    def test_docs_only_skips_backend_and_website(self) -> None:
        self.commit("docs/page.md")
        self.check(())

    def test_handover_only_skips_backend_and_website(self) -> None:
        for name in ("docs/planning/status.md", "docs/planning/backlog.md", "docs/decisions/README.md"):
            self.commit(name)
        self.check(())

    def test_backend_change_runs_backend_only(self) -> None:
        self.commit("backend/src/app/x.py")
        self.check(("backend",))

    def test_tools_change_runs_unit_suites(self) -> None:
        self.commit("tools/t.py")
        self.check(("backend", "website"))

    def test_schemas_change_runs_all(self) -> None:
        self.commit("schemas/a.json")
        self.check(ALL)

    def test_frontend_change_runs_website_and_browser(self) -> None:
        self.commit("frontend/page.tsx")
        self.check(("website", "browser"))

    def test_eval_and_product_docs_run_backend(self) -> None:
        for name in ("docs/evaluations/cases.md", "docs/product/01-research-and-direction.md", "evals/x.py"):
            with self.subTest(name=name):
                self.git("reset", "-q", "--hard", "origin/main")
                self.commit(name)
                self.check(("backend",))

    def test_backend_data_runs_website(self) -> None:
        self.commit("backend/src/app/data/currencies.json")
        self.check(("backend", "website"))

    def test_shared_files_run_all(self) -> None:
        shared = ("Makefile", "mk/fastapi.mk", ".python-version", ".node-version", "compose.yaml",
                  "backend/pyproject.toml", "backend/uv.lock", "frontend/package.json",
                  "frontend/pnpm-lock.yaml", "frontend/pnpm-workspace.yaml")
        for name in shared:
            with self.subTest(name=name):
                self.git("reset", "-q", "--hard", "origin/main")
                self.commit(name)
                self.check(ALL)

    def test_unknown_path_runs_unit_suites(self) -> None:
        for name in ("newfolder/x.txt", ".gitignore", ".pre-commit-config.yaml"):
            with self.subTest(name=name):
                self.git("reset", "-q", "--hard", "origin/main")
                self.commit(name)
                self.check(("backend", "website"))

    def test_no_change_skips_all(self) -> None:
        self.check(())

    def test_rule_order_first_match_decides(self) -> None:
        """backend/pyproject.toml is a shared file, so it beats the general backend/ rule."""
        self.commit("backend/pyproject.toml")
        self.assertIn("website", self.runs())

    # --- how changes are found ---

    def test_uncommitted_backend_runs_backend(self) -> None:
        self.write("backend/src/app/x.py", "edited\n")
        self.check(("backend",))

    def test_untracked_frontend_runs_website(self) -> None:
        self.write("frontend/new.tsx", "new\n")
        self.check(("website", "browser"))

    def test_committed_rename_counts_both_paths(self) -> None:
        self.git("mv", "frontend/page.tsx", "backend/src/app/page.tsx")
        self.git("commit", "-q", "-m", "move")
        self.check(("backend", "website", "browser"))

    def test_staged_rename_into_frontend_runs_browser(self) -> None:
        self.git("mv", "backend/src/app/x.py", "frontend/x.py")
        self.check(("backend", "website", "browser"))

    def test_committed_delete_in_frontend_runs_browser(self) -> None:
        self.git("rm", "-q", "frontend/page.tsx")
        self.git("commit", "-q", "-m", "delete")
        self.check(("website", "browser"))

    def test_untracked_non_ascii_name_runs_website(self) -> None:
        self.write("frontend/caf\u00e9.tsx", "new\n")
        self.check(("website", "browser"))

    def test_no_origin_main_runs_all(self) -> None:
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.check(ALL)

    def test_no_merge_base_runs_all(self) -> None:
        self.git("checkout", "-q", "--orphan", "other")
        self.git("commit", "-q", "--allow-empty", "-m", "unrelated")
        self.check(ALL)

    def test_detached_head_compares_with_merge_base(self) -> None:
        self.commit("backend/src/app/x.py")
        self.git("checkout", "-q", "--detach")
        self.check(("backend",))

    def test_merge_from_main_counts_only_branch_changes(self) -> None:
        self.git("switch", "-q", "main")
        self.commit("backend/src/app/x.py")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", "feature")
        self.commit("docs/page.md")
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.check(())

    def test_git_missing_runs_all(self) -> None:
        with mock.patch.object(cs.subprocess, "run", side_effect=FileNotFoundError("git")):
            self.check(ALL)

    def test_git_timeout_runs_all(self) -> None:
        timeout = subprocess.TimeoutExpired(["git"], 30)
        with mock.patch.object(cs.subprocess, "run", side_effect=timeout):
            self.check(ALL)

    # --- messages, overrides and exit codes ---

    def test_skip_message_names_the_suite(self) -> None:
        run, line = cs.decide(self.repo, {}, "backend")
        self.assertFalse(run)
        self.assertEqual(
            line,
            "backend tests skipped: no change they can be affected by, compared with origin/main "
            "(FAST_ALL=1 runs them; CI runs them)")

    def test_run_message_names_the_path(self) -> None:
        self.commit("backend/src/app/x.py")
        run, line = cs.decide(self.repo, {}, "backend")
        self.assertTrue(run)
        self.assertEqual(line, "backend tests: running (backend/src/app/x.py changed)")

    def test_run_message_names_the_reason(self) -> None:
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.assertEqual(cs.decide(self.repo, {}, "website"), (True, "website tests: running (could not compare with origin/main)"))
        self.assertEqual(cs.decide(self.repo, {"FAST_ALL": "1"}, "website"),
                         (True, "website tests: running (FAST_ALL=1)"))

    def test_fast_all_runs_every_suite(self) -> None:
        self.commit("docs/page.md")
        self.check(ALL, {"FAST_ALL": "1"})

    def test_fast_e2e_forces_browser(self) -> None:
        self.commit("backend/src/app/x.py")
        self.assertIn("browser", self.runs({"FAST_E2E": "1"}))
        self.commit("frontend/page.tsx")
        self.assertNotIn("browser", self.runs({"FAST_E2E": "0"}))
        self.assertIn("website", self.runs({"FAST_E2E": "0"}))

    def test_fast_all_beats_fast_e2e(self) -> None:
        self.check(ALL, {"FAST_ALL": "1", "FAST_E2E": "0"})

    def test_exit_codes(self) -> None:
        """0 runs the suite and SKIP skips it; a crash exits 1 and a bad suite 2, which also run it."""
        for run, code in ((True, 0), (False, cs.SKIP)):
            with mock.patch.object(cs, "decide", return_value=(run, "x")), \
                    mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(cs.main(["backend"]), code)
            self.assertEqual(out.getvalue(), "x\n")
        self.assertNotIn(cs.SKIP, (0, 1, 2))
        self.assertEqual(cs.SKIP, 10)  # mk/fastapi.mk and mk/nextjs.mk test -ne 10

    def test_unknown_suite_exits_2(self) -> None:
        self.assertEqual(cs.main(["nonsense"]), 2)
        self.assertEqual(cs.main([]), 2)


if __name__ == "__main__":
    unittest.main()
