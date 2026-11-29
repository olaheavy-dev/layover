# Lint and format tools/*.mjs (#139) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development or executing-plans.

**Goal:** `make check` formats-checks and lints `tools/check-numeric-tests.mjs` and `tools/check-numeric-tests.test.mjs` (and any later `tools/*.mjs`).

**Architecture:** owner's choice, 29 Nov 2026: "Prettier + ESLint in place (Recommended)". The scripts stay in `tools/`. `mk/numeric.mk` runs the website's own Prettier (with `frontend/.prettierrc.json`) and ESLint on `tools/*.mjs`. If `frontend/eslint.config.mjs` doesn't fit plain Node scripts outside `frontend/`, add a small config for them (Node globals, the recommended JavaScript rules) that uses packages the website already has. **No new dependency:** if a fit needs one, stop and report.

**Issue:** #139 (`[77]`). Branch: `chore/lint-tools-mjs`.

## Criteria to tests

| Criterion | Proof |
|---|---|
| A badly formatted `tools/*.mjs` fails `make check` | temporary bad formatting makes the new target fail (record the output in the PR), then revert |
| A lint error (for example an unused variable) in `tools/*.mjs` fails `make check` | same, with an unused variable |
| The current files pass | `make check` green |
| The new target also runs in `make check-fast` only if it is quick (under a few seconds) | timing in the PR |

## Tasks

- [ ] Find how `frontend/` runs Prettier and ESLint (`mk/nextjs.mk`, `frontend/package.json`). Check the pinned versions' docs (Prettier CLI `--config`; ESLint flat config, files outside the base path) and cite them in the PR.
- [ ] Add a `check-tools-js` step (or extend `check-numeric`) in `mk/numeric.mk`. Show it failing on a bad file first.
- [ ] Format the two files if Prettier changes them; fix any lint findings without changing behaviour (`node --test tools/check-numeric-tests.test.mjs` still passes).
- [ ] Register line: the owner's answer above, no further reason given. Backlog: remove #139. Status: note the PR. Board moves.
- [ ] Pre-flight: search for `tools/*.mjs`, "lints" and the make target names in docs (`AGENTS.md` commands table only if it lists targets; `make help` picks up the `##` comment).
- [ ] Pre-push review, PR, `@codex review`, merge.
