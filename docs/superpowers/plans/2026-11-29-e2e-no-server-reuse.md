# End-to-end runs never reuse another run's server (#97) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Playwright never reuses a server that is already running, unless `PW_REUSE_SERVER=1` is set outside CI.

**Architecture:** One constant in `frontend/playwright.config.ts` decides `reuseExistingServer` for both web servers. A Vitest test imports the config under different environment variables.

**Tech Stack:** Playwright 1.65.1, Vitest 5.1.

**Spec:** `docs/superpowers/specs/2026-11-29-e2e-no-server-reuse-design.md`. Issue: #97 (`[60]`). Branch: `fix/e2e-no-server-reuse`.

## Global Constraints

- One branch, one PR that closes #97, labelled `template-candidate`. No new dependency. No agent attribution. Conventional Commit title (`fix:`).
- `make check` passes before every push. CI behaviour doesn't change.

## Criteria to tests

| Criterion | Test |
|---|---|
| By default, neither server is reused | `frontend/playwright.config.test.ts`: "never reuses a running server by default" |
| `PW_REUSE_SERVER=1` turns reuse on for both, outside CI | same file: "reuses when asked, outside CI" |
| CI never reuses, even when asked | same file: "never reuses in CI, even when asked" |
| Any other value (`true`, `0`, empty) leaves it off | same file: `it.each` over those values |
| A busy port fails with a clear message | manual check, recorded in the PR: a dummy server on port 3100, then `pnpm --dir frontend e2e`; paste the error |

## Tasks

### Task 1: Tests first

- [ ] Add `frontend/playwright.config.test.ts` (the Vitest `include` already covers `*.test.ts` in `frontend/`). In each test: `vi.stubEnv` for `CI` and `PW_REUSE_SERVER`, `vi.resetModules()`, then `await import("./playwright.config")`, and read `webServer[i].reuseExistingServer` for both servers. `afterEach(() => vi.unstubAllEnvs())`. Check that importing the config under Vitest works; if `@playwright/test` can't load under jsdom, add `// @vitest-environment node` at the top.
- [ ] Note: `CI` must be stubbed to an empty string for the "outside CI" cases, because CI sets it.
- [ ] Run the file. Expected failure first: "never reuses by default" fails (today it is `true` outside CI).

### Task 2: The setting

- [ ] In `playwright.config.ts`: add `REUSE` as the design says, use it on both servers, and write the comment.
- [ ] Run the test file: all pass.
- [ ] Manual check: `python3 -m http.server 3100 --bind 127.0.0.1` in the background, then `pnpm --dir frontend e2e`; expect Playwright's "already used" error. Stop the dummy server.

### Task 3: Docs and records

- [ ] `.claude/rules/nextjs.md`: one sentence on `PW_REUSE_SERVER=1` in the end-to-end bullet. `mk/nextjs.mk`: the `e2e-frontend` help line, only if it stays one short line.
- [ ] `docs/decisions/README.md` register: one line, the owner's answer "Off unless asked (Recommended)", 29 Nov 2026, no further reason given.
- [ ] `docs/planning/backlog.md`: remove the #97 row; add a row to carry the change to `house-template-nextjs` (open the issue for it, as #129). `docs/planning/status.md`: note the PR.
- [ ] Pre-flight: search for `reuseExistingServer` and "reuse" in docs and fix stale mentions.
- [ ] `make check`, pre-push review (fresh context, Opus), the PR with the template and the `template-candidate` label, then `@codex review`.
