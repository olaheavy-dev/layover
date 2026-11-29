# The numeric-test check covers the website (#111) — design

Issue: [#111](https://github.com/olaheavy-dev/layover/issues/111) (`[66]`). A small change. Planned on 29 Nov 2026 as the third issue of the ticket batch #117, #97 and #111 ([0015](../../decisions/0015-unattended-ticket-batches.md)). The issue was in the Build 4 milestone; the owner listed it for this batch, so it moves to Build 2.

## Intent

Decision [0011](../../decisions/0011-product-integrity-rules.md) rule 3 and the `test-first` skill need every money test to show a hand-worked expected value and its source. `tools/check_numeric_tests.py` enforces that only for `backend/tests/test_money.py`. The website also does money arithmetic (`formatMoney` in `frontend/src/components/widgets/format.ts`: minor units to major units with BigInt), and nothing checks its tests. Failure case today: a new website money test with a figure copied from the code's output passes `make check`.

Second gap: the website takes a currency's number of decimal places from `Intl.NumberFormat`, while the backend takes it from ISO 4217 (`backend/src/app/data/currencies.json`). Two sources for one figure could disagree for a currency added later.

## Approaches

- **A. Check plus a matching test.** Extend the check to the website's money tests, and add a test that compares `Intl`'s decimal places with `currencies.json` for every currency listed there. No contract change. **Chosen.**
- **B. Check only**, leaving the two-sources question for Build 4.
- **C. Check plus the exponent in the contract** (`MoneyValue` carries it). Changes the schema, samples, backend and website, and is a contract decision.

Owner's choice, 29 Nov 2026: "Check + matching test (Recommended)", in a prompt window; no further reason was given.

## Design

1. **Website money tests in one file.** Move the `formatMoney` and `shownMoney` tests out of `format.test.ts` into `frontend/src/components/widgets/formatMoney.test.ts`, as the backend keeps its money tests in `test_money.py`. Every test there (each `it`, `test`, `it.each` and `test.each`) has both "Working:" and "Source:" in a comment inside the test. The existing tests gain their missing "Source:" lines, citing the contract's `MoneyValue` (integer minor units), `currencies.json` (decimal places), or the sample file a figure comes from. Expected values are never changed.
2. **The check reads TypeScript properly.** A Node script, `tools/check-numeric-tests.mjs`, parses each listed file with the TypeScript compiler (`typescript` 5.9.3, already a website devDependency, loaded from `frontend/node_modules`), finds each test call, and reports `file:line: <test name> has no 'Working:'` (or `'Source:'`). It mirrors the Python check: syntax only; it can't tell that the working is right. The list of files is a constant at the top (`NUMERIC_TEST_FILES`); a listed file that is missing is a failure. `make check-numeric` runs it after the Python check (so `make check` and `make check-fast` run it too).
3. **The two sources agree.** A test in `formatMoney.test.ts` reads `backend/src/app/data/currencies.json` and, for every code in `minor_unit_exponents`, expects `new Intl.NumberFormat("en-GB", { style: "currency", currency }).resolvedOptions().maximumFractionDigits` to equal the exponent. A currency added to the file that `Intl` treats differently fails `make check`. It checks Node's `Intl` data, which is close to, but not always the same as, a visitor's browser; the test comment says so.
4. **Docs.** `.claude/rules/product-integrity.md` rule 3: replace "(the website's money tests are tracked in #111)" with the new check. The Python check's docstring and `mk/numeric.mk` comment mention the website check.

## Goals, non-goals

- Goal: a website money test without "Working:" and "Source:" fails `make check`; so does a currency whose decimal places disagree.
- Non-goals: changing `formatMoney`, the contract or the samples; checking widget rendering tests (`FareList.test.tsx`, `badMoney.test.tsx`), which show contract values without calculating.
- Anti-goal: an expected value edited to make a test pass.

## Left to the builder

The script's internals and its tests (Node's built-in `node --test`, run from `mk/numeric.mk`); how `formatMoney.test.ts` finds the JSON file.
