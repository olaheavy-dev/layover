# Follow-ups after PR E2: a budget "in total", and short place aliases: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A budget written with words that only say it is a total ("£800 in total") is read as that total (#227). Place aliases that fold to fewer than 3 characters are dropped, except 2-letter capitals codes (#226).

**Architecture:** One small change to the budget reader (`app/brief/budget.py`), test-first. One rule in the place refresh (`tools/refresh_places.py`), applied to the committed `places.json` with the same function.

**Spec:** the issues #227 and #226. They are small follow-up issues (owner, 6 Dec 2026: "Clear right after each merge (Recommended)"), so there is no separate design document.

## Global Constraints

- Money is `Decimal` or integer pence, never a float (decision 0011, rule 3). Every new money test has "Working:" and "Source:" comments (`tools/check_numeric_tests.py`).
- Never guess a currency or a meaning: anything that isn't clearly one total in pounds stays `Unclear`.
- No new traveller copy. No new dependency. British English. No attribution lines.
- Never run `make check` in a subagent. Run `make check-fast` before each commit.

## Review Focus

1. **"£800 per person", "£800 each", "£800 pp", "£800 for both of us"** stay unclear: none of them is certainly one total.
2. **A total word with another currency** ("€800 in total") is still `OtherCurrency("EUR")`, never pounds.
3. **A total word alone or with no amount** ("in total", "budget") stays unclear.
4. **An upper-case 2-letter code of any kind** ("DC", "QC") stays an alias. A single capital letter ("I") does not.
5. **The committed `places.json` obeys the rule**, checked by a test, so a later refresh can't bring short aliases back unnoticed.

---

### Task 1: The budget reader reads "in total" (#227)

**Files:** `backend/src/app/brief/budget.py`, `backend/tests/` (the existing `parse_budget` test file)

- [ ] **Step 1: Failing tests.**
  - Read as pounds, each with "Working:" and "Source:" comments:
    - `£800 in total` -> 80,000 pence;
    - `£800 total` -> 80,000;
    - `£1,200 in total` -> 120,000;
    - `£800 altogether` -> 80,000;
    - `£800 all in` and `£800 all-in` -> 80,000;
    - `budget £800 in total` -> 80,000;
    - `budget of £800` -> 80,000;
    - `about £800 in total` -> 80,000.
  - Still unclear: `£800 per person`, `£800 each`, `£800 pp`, `£800 for both of us`, `in total`, `budget`, `£0 in total`.
  - `€800 in total` is `OtherCurrency("EUR")`.
- [ ] **Step 2:** Run them. Expected: FAIL (the pound cases read as unclear).
- [ ] **Step 3:** Implement.
  - Before matching, strip one leading `budget` or `budget of`.
  - Then strip the hedge, as now.
  - Then strip one trailing total phrase: `in total`, `total`, `altogether`, `all in`, `all-in`.
  - Then match the amount as now.
- [ ] **Step 4:** The tests pass, and `make check-fast` passes.
- [ ] **Step 5:** Commit `fix: the budget reader reads a total written as "£800 in total" (#227)`.

### Task 2: Drop short place aliases (#226)

**Files:** `tools/refresh_places.py`, `backend/src/app/data/places.json`, the place refresh tests, and a backend test over the committed file

- [ ] **Step 1: Failing tests.**
  - The alias filter drops an alias whose folded form has fewer than 3 characters, unless it is exactly 2 ASCII capital letters. This applies to every kind of place.
    - Dropped: `""`, `"I"`, `"Am"`, `"cx"`, `"Sé"`.
    - Kept: `"DC"`, `"CA"`, `"Man"`.
  - A test over the committed `places.json`: no alias folds to fewer than 3 characters unless it is 2 ASCII capitals.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the rule in the refresh's alias filter. It replaces the country-only rule for 2-letter aliases.
  - Apply the same function once to the committed `places.json`, with a small script or a function flag. Do not download from Wikidata.
  - Keep the file's `source` block (date and query) unchanged, because the data comes from the same download.
  - Report how many aliases were removed, by kind.
- [ ] **Step 4:** The tests pass, `make check-fast` passes, and the web-search tests still pass.
- [ ] **Step 5:** Commit `fix: drop place aliases shorter than 3 characters (#226)`.

### Task 3: Docs

- [ ] Add register lines:
  - the total words and the "budget" prefix (#227), with the default "as built";
  - the short-alias rule and its one-off application to the committed file (#226).
- [ ] Update `docs/planning/status.md` and `backlog.md`: remove #227 and #226 and #220's rows; E2 is merged in #228.
- [ ] Find every stale mention of the old 2-letter country rule, and fix it in the same PR.
- [ ] Commit `docs: register and handover for #227 and #226`.

## Criteria to tests

| Criterion | Test |
|---|---|
| A total in pounds written with a total word is read | Task 1's pound tests |
| Words that change the meaning stay unclear | Task 1's unclear tests |
| Another currency is still named, never converted | the `€800 in total` test |
| No alias folds to fewer than 3 characters except 2-letter capitals | Task 2's filter test and the committed-file test |
