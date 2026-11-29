# The Python numeric check fails a file with no tests (#138) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development or executing-plans, with superpowers:test-driven-development.

**Goal:** `tools/check_numeric_tests.py` reports `<file>: no tests found` for a listed numeric test file with no `test_` functions, as the website check (`tools/check-numeric-tests.mjs`) already does.

**Architecture:** in `check_tests`, count the `test_` functions while walking the tree; when the count is 0, add the problem. A file that fails to parse already reports its own problem and stays as it is.

**Issue:** #138 (`[76]`). Branch: `fix/numeric-check-empty-file`.

## Criteria to tests (`tools/test_check_numeric_tests.py`)

| Criterion | Test |
|---|---|
| A listed file with no `test_` functions fails with `<file>: no tests found` | new: a stub file (a docstring and an import only) |
| A file with only helper functions (no `test_` prefix) also fails | new |
| A file with one good test still passes | existing passing case, kept |
| A missing file still reports "missing" (not "no tests found" as well) | existing case; add an assertion that the message appears once |
| The real repository still passes | `make check` |

## Tasks

- [ ] Write the new tests first. Expected failure: the stub file returns 0 problems, so the assertion on `no tests found` fails.
- [ ] Change `check_tests`; run the tool tests (`python3 -m pytest tools/test_check_numeric_tests.py` or the command `make check` uses); then `make check`.
- [ ] Update the module docstring's "Fails when" list. Pre-flight: search docs for how this check is described (for example `.claude/rules/product-integrity.md`, `.claude/skills/test-first/`) and fix stale wording.
- [ ] Backlog: remove the #138 row. Status: note the PR. Board card moves. No register line (no owner choice).
- [ ] Pre-push review, PR, `@codex review`, merge.
