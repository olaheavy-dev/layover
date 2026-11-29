# The numeric-test check covers the website (#111) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Follow the project's `test-first` skill for the money tests.

**Goal:** `make check` fails when a website money test lacks "Working:" or "Source:", or when the website's decimal places for a currency disagree with `currencies.json`.

**Architecture:** A Node script uses the TypeScript compiler to find each test in the listed files and checks its comments. A Vitest test compares `Intl` with `currencies.json`.

**Tech Stack:** Node 26 (`node --test`), TypeScript 5.9.3 compiler API (already installed), Vitest 5.1, Python 3 (existing check).

**Spec:** `docs/superpowers/specs/2026-11-29-frontend-numeric-check-design.md`. Issue: #111 (`[66]`). Branch: `test/frontend-numeric-check`.

## Global Constraints

- One branch, one PR that closes #111. No new dependency (the script loads `typescript` from `frontend/node_modules` with `createRequire`). No agent attribution. Conventional Commit title (`test:`).
- Expected money values are never changed; only comments are added and tests moved.
- Don't edit template-owned files (`.github/template-owned/*.txt`), for example `frontend/vitest.config.ts`.
- `make check` passes before every push.

## Criteria to tests

| Criterion | Test |
|---|---|
| A test without "Working:" fails the check | `tools/check-numeric-tests.test.mjs`: "reports a test with no Working" |
| A test without "Source:" fails the check | same: "reports a test with no Source" |
| A test with both passes | same: "passes a test with both labels" |
| `it.each(...)(...)` and `test(...)` are checked too | same: "checks each and test calls" |
| A comment outside the test doesn't count | same: "ignores labels outside the test" |
| A listed file that is missing fails | same: "fails when a listed file is missing" |
| The real file passes | `make check-numeric` on the branch |
| Website decimal places match `currencies.json` for every listed currency | `formatMoney.test.ts`: "uses the same decimal places as currencies.json" |
| The money tests still pass with unchanged figures | `formatMoney.test.ts` (moved tests); review of the diff |

## Tasks

### Task 1: The script, tests first

- [ ] Write `tools/check-numeric-tests.test.mjs` with `node:test`: each case writes a small `.test.ts` into a temporary folder and runs the script's exported `check(root, files)` function. Run `node --test tools/`. Expected failure first: the module doesn't exist.
- [ ] Write `tools/check-numeric-tests.mjs`: export `check`; parse with `ts.createSourceFile`; for each call whose callee is `it`, `test`, `it.each(...)` or `test.each(...)`, read the full text of the call (comments inside it) and require both labels; print `path:line: <name> has no '<label>'`; exit 1 on any problem, else print `check-numeric-tests: ok`. `NUMERIC_TEST_FILES = ["frontend/src/components/widgets/formatMoney.test.ts"]`.
- [ ] Run `node --test tools/`: all pass.

### Task 2: Move and label the website money tests

- [ ] Move the `formatMoney`, "formatMoney with a bad amount or currency" and `shownMoney` blocks from `format.test.ts` to `formatMoney.test.ts`. Give every test a "Working:" and a "Source:" comment inside it, from the file's existing source note (the contract's `MoneyValue`, `currencies.json`, `cost_estimate/filled.json`). The bad-value cases get one shared working ("not a whole number of minor units, or not three capital letters, so null") inside the `it.each` callback.
- [ ] Add "uses the same decimal places as currencies.json": read the JSON with `node:fs` from a path built from `import.meta.url`; loop over `minor_unit_exponents`. Comment: Node's `Intl` data, close to but not always the same as a browser's.
- [ ] Run `pnpm --dir frontend test`: all pass, with the same count of money assertions as before.

### Task 3: Wire it in

- [ ] `mk/numeric.mk`: after the Python line, `node --test tools/` (only the `.test.mjs` files) and `node tools/check-numeric-tests.mjs`. Update its comment.
- [ ] Check that the Python tool tests (`python3 -m unittest discover -s tools -p 'test_*.py'`) still run and don't pick up the `.mjs` files.
- [ ] Break one label on purpose, run `make check-numeric`, see it fail with the file and line, then restore it.

### Task 4: Docs and records

- [ ] `.claude/rules/product-integrity.md` rule 3: name the new check instead of "tracked in #111". `tools/check_numeric_tests.py` docstring: one line pointing to the website check.
- [ ] `docs/planning/backlog.md`: remove the #111 row. Move the issue to the Build 2 milestone with a comment saying why (owner listed it in this batch). `docs/planning/status.md`: note the PR.
- [ ] `docs/decisions/README.md` register: one line, the owner's answer "Check + matching test (Recommended)", 29 Nov 2026, no further reason given.
- [ ] Pre-flight: search for "#111", `NUMERIC_TEST_FILES` and "website's money tests" and fix stale mentions.
- [ ] `make check`, pre-push review (fresh context, Opus), the PR with the template (a slice table, as the `test-first` skill asks), then `@codex review`.
