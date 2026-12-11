# #251: `make check-fast` runs the tests, and the hooks run a light check: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** answer infra's request #251 (infra tracking issue olaheavy-dev/infra#206). Agents run `make check-fast` in the sandbox before a push: lint, types, unit tests, and the browser tests only when the website changed. CI keeps running the full `make check` on every pull request, unchanged.

**Owner's answers (11 Dec 2026, in a prompt window):**

- Hooks: "Hooks get a light target (Recommended)". A new `make check-quick` holds today's lint, format and type checks. The stop hook runs it. The pre-push hook and agents run `make check-fast`.
- Browser tests: "Run all if website changed (Recommended)". `check-fast` runs the whole browser suite only when the branch changes `frontend/` or the contract (`schemas/`) compared with `main`, and skips it otherwise.

**Owner-only merge:** the PR changes `.claude/hooks/stop-checks.py`, so the owner merges it (`AGENTS.md`, "When merging").

## What changes

| Target | Runs | Who runs it |
|---|---|---|
| `make check-quick` (new) | Today's `FAST_CHECKS`: backend lint, format and types; website lint and types; design, numeric and `tools/*.mjs` checks | The stop hook |
| `make check-fast` | `check-quick`, then the backend tests, the website's unit tests, and, when the website changed, the website build and the browser tests | The pre-push hook; agents before a push |
| `make check` | Unchanged: everything CI runs | CI on every PR |

## Tasks

### Task 1: the changed-files check (test first)

- [ ] Add `tools/website_changed.py` (standard library only, run with `$(TOOLS_PYTHON)`). It answers whether the branch changes `frontend/` or `schemas/`. It compares against the merge base with `origin/main` and also counts uncommitted and untracked files. Exit code 0 means "changed", and 1 means "not changed". When `origin/main` is missing or git fails, it says "changed": running the tests is the safe side. `FAST_E2E=1` forces "changed" and `FAST_E2E=0` forces "not changed", for a run by hand.
- [ ] Tests in `tools/test_website_changed.py` (unittest, a throwaway git repository in a temporary folder):
  - a committed `frontend/` change: changed
  - a committed `schemas/` change: changed
  - a `backend/`-only change: not changed
  - an uncommitted `frontend/` change: changed
  - an untracked `frontend/` file: changed
  - no `origin/main`: changed
  - each `FAST_E2E` value
- [ ] Add the test file to the `tools/` test run `make check` already uses.

### Task 2: the make targets

- [ ] `Makefile`: add `check-quick: $(FAST_CHECKS)`. `check-fast` depends on `check-quick` and `$(FAST_TESTS)`, a new list each layer appends to. Update the help texts.
- [ ] `mk/fastapi.mk`: `FAST_TESTS += test-fast-fastapi`, which runs `env -u LLM_EVAL $(BACKEND) pytest` (the same tests as `make check`; they need Docker, as in `make check`).
- [ ] `mk/nextjs.mk`: `FAST_TESTS += test-fast-nextjs`, which runs `$(FRONTEND) test`. Then, if `tools/website_changed.py` says "changed", it runs `$(FRONTEND) build` and `$(E2E)`; otherwise it prints "browser tests skipped: no website change" and why.
- [ ] Keep the `$(FAST_TESTS)` order fixed (backend, then website): heavy steps run one at a time in the 2 GB sandbox.

### Task 3: the hooks (owner-only file)

- [ ] `.claude/hooks/stop-checks.py`: run `make check-quick` instead of `make check-fast`, from the repository root (`git rev-parse --show-toplevel`). This also fixes #171, where the hook failed from `backend/`. Update the docstrings.
- [ ] `.pre-commit-config.yaml`: the pre-push hook keeps `make check-fast`. Update its name and comment to say it now runs the tests.

### Task 4: docs and handover

- [ ] `AGENTS.md`:
  - "Checks": in the agent sandbox, run `make check-fast` before a push; CI runs `make check`. The stop hook runs `make check-quick`.
  - The "Commands" table: add `check-quick` and the new meaning of `check-fast`.
  - Step 4 of the workflow table and "Keeping agent cost down": say `make check-fast` in the sandbox.
  - Do not change "When merging".
- [ ] The register: one line with both owner answers in their words, dated 11 Dec 2026.
- [ ] `docs/planning/backlog.md`: add #251, and add #171 as closed by this PR. `docs/planning/status.md`: record the change.
- [ ] Pre-flight check: search the repository for every `check-fast` and `stop hook` mention, and fix stale ones.
- [ ] Open a `template-candidate` issue to upstream the change to house-template-base, -fastapi and -nextjs (batch D).

## Edge cases and the test for each

| Case | Test |
|---|---|
| A `backend/`-only branch skips the browser tests | `test_backend_only_is_not_changed` |
| An uncommitted or untracked website file still runs them | `test_uncommitted_frontend_is_changed`, `test_untracked_frontend_is_changed` |
| No `origin/main` (a fresh clone, or no fetch) runs them | `test_no_origin_main_is_changed` |
| Overrides by hand | `test_fast_e2e_forces` |
| The stop hook runs from a subfolder | Run by hand from `backend/`, with the output pasted in the PR (the hooks have no test harness) |

## Known limits (said in the PR)

- A backend change can break a browser journey (the browser tests start the real backend). `check-fast` skips the browser tests for it, as the owner chose; CI's full check still catches it.
- When the website changed, `check-fast` still runs the whole browser suite (104 tests). The saving is for branches that don't touch the website.

## After the merge

- Post a "Project reply" (Status, What changed, What is left and for whom) on #251 and on olaheavy-dev/infra#206, then close #251.
