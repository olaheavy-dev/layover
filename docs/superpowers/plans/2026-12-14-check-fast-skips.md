# #334 `[169]`: `make check-fast` skips the test suites a change can't affect: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** faster pushes from the agent sandbox. `make check-fast` already skips the browser tests when the website didn't change (#251). It now also skips the backend tests, and the website unit tests, when nothing they can be affected by changed. `make check-quick` (lint, format, types) always runs. CI's full `make check` is unchanged and still runs everything on every PR, so the merge rule (every check green) is unaffected.

**Owner's answer (13 Dec 2026, in a prompt window):** "Yes, next session (Recommended)".

**Merge:** no owner-only file changes (`.claude/hooks/`, `.claude/settings.json`, CI workflows and "When merging" stay as they are), so the PR merges under the normal merge rules. If the build finds that the pre-push hook's entry in `.pre-commit-config.yaml` must change (not only its comment), stop: that PR is the owner's to merge (issue note).

**Template-owned files** (`.github/template-owned/*.txt`): `Makefile`, `AGENTS.md` and `.pre-commit-config.yaml` (base), `mk/fastapi.mk` (fastapi), `mk/nextjs.mk` (nextjs). CI will warn; label the PR `template-candidate` and add a comment to the open upstream issue #258. `tools/changed_suites.py` and its tests are Layover's own.

## Global constraints

- Err on the side of running. A path no rule names runs the unit suites. Any failure (git missing, timeout, no `origin/main`, no merge base, the script crashing, `uv` missing) runs the suite: only exit code 10 skips.
- Standard library only, run with `$(TOOLS_PYTHON)`; no new dependency.
- Heavy steps keep their fixed order (backend, then website), never in parallel (`.NOTPARALLEL: check-fast` stays).
- The comparison is the same as today: the merge base of `HEAD` and `origin/main`, plus uncommitted and untracked files, renames counted at both paths.

## Which paths run which suite

Checked on 14 Dec 2026 by searching both test suites for files they read outside their own folder: backend tests read `schemas/`, `evals/`, `tools/`, `mk/agents.mk`, `docs/evaluations/cases.md` and `docs/product/01-research-and-direction.md`; website unit tests read `schemas/` and `backend/src/app/data/*.json` (`formatMoney.test.ts`, `Money.test.tsx`). Rules are checked in this order; the first match decides for that path.

| Changed path | Backend tests | Website unit tests | Browser tests |
|---|---|---|---|
| Shared build files: `Makefile`, `mk/`, `.python-version`, `.node-version`, `compose.yaml`, `backend/pyproject.toml`, `backend/uv.lock`, `frontend/package.json`, `frontend/pnpm-lock.yaml`, `frontend/pnpm-workspace.yaml` | run | run | run |
| `schemas/` | run | run | run (as today) |
| `tools/` | run | run | skip (see question 1) |
| `docs/evaluations/`, `docs/product/` (backend tests read them) | run | skip | skip |
| `backend/src/app/data/` (website tests read it) | run | run | skip |
| Rest of `backend/` | run | skip | skip (as today) |
| `evals/` | run | skip | skip |
| Rest of `frontend/` | skip | run | run (as today) |
| Rest of `docs/` (handover files, plans, decisions), `floorplan/`, `apphost/`, `.claude/`, `.github/`, root `*.md`, `LICENSE` | skip | skip | skip |
| Anything else (a new folder, `.gitignore`, `.pre-commit-config.yaml`) | run | run | skip |

A suite runs when any one changed path says "run". No changed path at all skips every suite (as the browser rule does today).

## Tasks

### Task 1: the changed-suites check (test first)

- [ ] `git mv tools/website_changed.py tools/changed_suites.py` and `git mv tools/test_website_changed.py tools/test_changed_suites.py`, so the history follows. The old script is removed in this PR (the browser rule moves into the new one).
- [ ] `tools/changed_suites.py SUITE`, where `SUITE` is `backend`, `website` or `browser`. It keeps today's `git()`, merge-base and status code. A table of path rules (as above) decides per path. Exit 0 runs the suite; exit 10 (`SKIP`) skips it; a wrong or missing argument exits 2 (which also runs it).
- [ ] It prints one line for the make output, on both paths:
  - run: `backend tests: running (backend/src/app/x.py changed)`, naming the first path that made it run, or the reason (`no origin/main`, `FAST_ALL=1`);
  - skip: `backend tests skipped: no change they can be affected by, compared with origin/main (FAST_ALL=1 runs them; CI runs them)`.
- [ ] Overrides for a run by hand: `FAST_ALL=1` runs all three suites. `FAST_E2E=1` or `0` still forces the browser tests only, as today. When both are set, `FAST_ALL=1` wins.
- [ ] Port every test in today's `test_website_changed.py` to the `browser` suite (renames, deletes, non-ASCII names, git missing, timeout, the `GIT_*` clean-up in `setUpModule`), then add the tests in the table below. Write each test first and watch it fail for the stated reason.

### Task 2: the make targets

- [ ] `mk/fastapi.mk`, `test-fast-fastapi`: a `# Layover:` comment, then `@rc=0; $(TOOLS_PYTHON) tools/changed_suites.py backend || rc=$$?; if [ "$$rc" -ne 10 ]; then env -u LLM_EVAL $(BACKEND) pytest; fi`. Help text: "Backend: the tests, as in make check (they need Docker); skipped when nothing they read changed".
- [ ] `mk/nextjs.mk`, `test-fast-nextjs`: the same guard around `$(FRONTEND) test` with `website`, and the existing browser guard switches to `changed_suites.py browser`. The script prints the messages, so the recipe no longer echoes its own. Update the help text and the `# Layover:` comment.
- [ ] `Makefile`: the `check-fast` help text says "check-quick plus the tests the change can affect (FAST_ALL=1 runs them all)".

### Task 3: docs and handover

- [ ] `AGENTS.md`: the "Checks" line and the "Commands" row for `make check-fast` say it runs each test suite only when the branch changes something that suite reads (with `FAST_ALL=1` to run all), and CI always runs everything. Don't change "When merging".
- [ ] `.pre-commit-config.yaml`: the header comment only ("its tests, each only when the change can affect it"). The hook entry stays `make check-fast`.
- [ ] `docs/planning/speed-proposals.md`: add an update line under proposal 1 (a docs-only push now skips the tests).
- [ ] The register (`docs/decisions/README.md`): one line dated 13 Dec 2026 with the owner's answer in their words, plus the answer to question 1 below if asked.
- [ ] `docs/planning/backlog.md` and `docs/planning/status.md`: record #334; move its board card at each step.
- [ ] Pre-flight check: search the repository for `website_changed`, `FAST_E2E`, `check-fast` and "browser tests only", and fix every stale mention in the same PR.
- [ ] Comment on #258 that this change joins the template upstream.

## Acceptance criteria and edge cases, each with its test

Tests are in `tools/test_changed_suites.py` (unittest, a throwaway git repository), run by `make check-design`.

| Criterion or case | Test |
|---|---|
| A docs-only change skips the backend and website unit tests | `test_docs_only_skips_backend_and_website` |
| It says so in the output | `test_skip_message_names_the_suite`, `test_run_message_names_the_path`; plus a by-hand `make check-fast` on a docs-only branch, output pasted in the PR |
| A handover-only change (`status.md`, `backlog.md`, the register) skips both | `test_handover_only_skips_backend_and_website` |
| A `backend/` change runs the backend tests only | `test_backend_change_runs_backend_only` |
| A `tools/` change runs both unit suites | `test_tools_change_runs_unit_suites` |
| A `schemas/` change runs all three | `test_schemas_change_runs_all` |
| A `frontend/` change runs the website and browser tests, not the backend | `test_frontend_change_runs_website_and_browser` |
| Docs the backend tests read run them | `test_eval_and_product_docs_run_backend` |
| Backend data the website tests read runs them | `test_backend_data_runs_website` |
| `Makefile`, `mk/`, version pins and lock files run everything | `test_shared_files_run_all` (one `subTest` per path in the table) |
| A path no rule names runs both unit suites | `test_unknown_path_runs_unit_suites` |
| An uncommitted backend change runs the backend tests | `test_uncommitted_backend_runs_backend` |
| An untracked frontend file runs the website tests | `test_untracked_frontend_runs_website` |
| No `origin/main` runs everything | `test_no_origin_main_runs_all` |
| No merge base (unrelated history) runs everything | `test_no_merge_base_runs_all` |
| A detached `HEAD` still compares with the merge base | `test_detached_head_compares_with_merge_base` |
| After merging `main` (main changed `backend/`, the branch only `docs/`), the backend tests are skipped | `test_merge_from_main_counts_only_branch_changes` |
| No change at all skips every suite | `test_no_change_skips_all` |
| A forced full run: `FAST_ALL=1` | `test_fast_all_runs_every_suite` |
| `FAST_E2E` still forces the browser tests; `FAST_ALL=1` beats `FAST_E2E=0` | `test_fast_e2e_forces_browser`, `test_fast_all_beats_fast_e2e` |
| A wrong suite name runs (exit 2) | `test_unknown_suite_exits_2` |
| `AGENTS.md` and `make help` say what is skipped | Review; `make help \| grep -E 'check-fast\|test-fast'` output pasted in the PR |

The make wiring has no test harness. Paste three by-hand runs in the PR with their times: a docs-only branch (both unit suites skipped), a `backend/`-only change (website skipped), and `FAST_ALL=1` (all run).

## Agent's call (14 Dec 2026)

A change in `tools/` runs the backend and website unit tests but not the browser tests: nothing in the browser tests or their set-up reads `tools/`, and CI runs everything before a merge. The planning brief had said shared files including `tools/` "run everything"; that was the agent's default, not the owner's rule. Register line, 14 Dec 2026.

## Known limits (said in the PR)

- A new test that reads a file outside its suite's folder (for example another `docs/` page) needs a rule here, or the fast check may skip it. CI's full check still catches it before any merge.
- A `backend/` change can still break a browser journey (the browser tests start the real backend); as chosen on 11 Dec 2026, the fast check skips them and CI catches it.
- When `origin/main` is stale (no recent fetch), the diff is larger and more suites run: the safe side.
