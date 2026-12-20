# Batch I, wave 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md), [0024](../../decisions/0024-three-builds-on-the-mac.md)): one subagent, worktree and branch per PR.

**Goal:** Close the gaps the batch G and H reviews found in what travellers already see, and build the owner's answers to #383 and #376.

**Architecture:** Seven independent PRs, each from its own issue. Each is a small change to existing components, tools or data, plus its tests. Two decision records (0025, 0026) are written in the PRs that build them.

**Tech Stack:** Next.js 16 and React (website), Vitest and Testing Library, Playwright; Python 3 tools with pytest.

**Spec:** [2026-12-20-batch-i-wave-1-design.md](../specs/2026-12-20-batch-i-wave-1-design.md). The owner's answers are in its table and in the register (20 Dec 2026).

## Global Constraints

- Decision 0011 applies everywhere: missing data is never shown as zero or a clean result (rule 4); every outside value keeps its label (rule 2, as amended by 0025 in PR 7).
- No new dependency (AGENTS.md rule 3). PR 7's tooltip is built in-house; if that proves impossible, stop and ask.
- New traveller-facing wording is listed in the PR description under "For the copy review"; existing approved wording is not rewritten.
- British spelling; Conventional Commits; no attribution lines; push only as `git push origin <branch>`; never force-push.
- `make check-fast` before every push; UI PRs add before-and-after screenshots (`make screenshots-frontend`, Linux image) and a `visual-reviewer` pass.
- Each PR moves its issue's board card and updates `docs/planning/backlog.md` and `docs/planning/status.md`.

## Review Focus

1. A Cached label whose `captured_at` is in the future beyond the skew allowance, or unparseable: the tooltip must fall back to the release date or "age not known", never a made-up age (PR 7).
2. The tooltip on a phone: a tap opens it, a second tap or Escape closes it, and it never covers the source link it belongs to (PR 7, WCAG 1.4.13).
3. A shared trip or sample opened months later: every saved Live value reads "Cached" with its real age, none says Live (PR 7).
4. A place exactly on the Near me limit (50 km) and a capital that is also below 15,000 and a territory: each is included or excluded by the stated rule, not by accident of float rounding or query order (PRs 3 and 4).
5. A phone visitor on any page with the switcher hidden can still reach Explore (PR 1).

## Lanes

Two PRs that regenerate screenshots never run at once (batch G's rule).

- **Screenshot lane, one at a time:** PR 1 → PR 3 → PR 2 → PR 5 → PR 7.
- **Other lane:** PR 4, then PR 6 once PR 5 has merged (same components).
- After each merge, every open PR in the batch merges `main` in, reruns `make check-fast`, and gets a fresh `@codex review` before its own merge.

---

### PR 1: header focus and phone switcher (#388, #389)

**Files:**
- Modify: `frontend/src/components/layout/SiteHeader.tsx`
- Test: `frontend/src/components/layout/SiteHeader.test.tsx` (create if missing), `frontend/e2e/pages.spec.ts` screenshots, a new `frontend/e2e/header.spec.ts`
- Modify: design notes that show the switcher at 390 px (`docs/design/reviews/` for Welcome and Explore): add a dated line that the owner chose to hide it below 640 px (20 Dec 2026)

**Interfaces:** none shared.

- [ ] **Step 1: Write the failing tests.** In `header.spec.ts`: `test("the Plan a trip pill's focus outline is visible in both themes")` focuses the pill by keyboard and asserts its computed `outline-color` is the focus-ring token's value and `outline-offset` is `2px`, in light and dark; `test("the Plan | Explore switcher is hidden below 640 px on every page")` loops over `PAGES` at 390 px and asserts the switcher's navigation is not visible, and at 640 px asserts it is.
- [ ] **Step 2: Run** `pnpm --dir frontend exec playwright test e2e/header.spec.ts`. Expected: FAIL on both.
- [ ] **Step 3: Implement.** The pill uses the page's focus-ring token with a 2 px offset; the switcher gets `hidden sm:flex` (or the header's equivalent).
- [ ] **Step 4: Phone route to Explore.** For each page in `PAGES`, record in the PR how a phone visitor reaches Explore without the switcher. Any page with none gets a link in the page or footer (wording to the copy review), with a test that clicks it at 390 px.
- [ ] **Step 5: Run** the tests, then `make screenshots-frontend`, look at each changed image, and commit.

### PR 2: "How it works" sources and the failed-map list name (#386, #387)

**Files:**
- Modify: `frontend/src/app/how-it-works/content.ts` (`SOURCES`)
- Modify: `frontend/src/components/map/TripMap.tsx:293` and its callers (the trip page, `/how-it-works`, the shared trip)
- Test: `frontend/src/app/how-it-works/page.test.tsx`, `frontend/src/components/map/TripMap.test.tsx`

**Interfaces:**
- Produces: `TripMap` prop `placesLabel?: string`, default `"Places from your trip"`.

- [ ] **Step 1: Decide the rows.** For each source in `docs/references/data-sources.md` missing from `SOURCES` (ISO 4217 by SIX, Overpass.ch, FSA food hygiene ratings, Wikidata), write in the PR "shown to travellers: yes/no" with the page that shows it. Only "yes" rows are added, each with its licence and link from `data-sources.md`.
- [ ] **Step 2: Write the failing tests.** `page.test.tsx`: `it("lists every source whose data travellers see")` asserts each "yes" source's name in the drawer and the count line reads `SOURCES.length`. `TripMap.test.tsx`: `it("names the failed-map list after its caller")` renders with `placesLabel="Places in the sample trip"` and finds `getByRole("list", { name: "Places in the sample trip" })`; the existing tests keep the default name.
- [ ] **Step 3: Run** `pnpm --dir frontend exec vitest run src/app/how-it-works src/components/map`. Expected: FAIL.
- [ ] **Step 4: Implement** the rows and the prop; `/how-it-works` passes "Places in the sample trip", the shared trip passes "Places in this trip" (both to the copy review).
- [ ] **Step 5: Run** tests, regenerate screenshots if the drawer changed, commit.

### PR 3: national capitals in the place list (#395)

**Files:**
- Modify: `tools/refresh_places.py` (`_POPULATION`, `_population_query`, `build_queries`)
- Modify: `backend/src/app/data/places.json` (refreshed by the tool, with its date)
- Create: `docs/decisions/0026-capitals-in-the-place-list.md`; modify `docs/decisions/0020-*.md` and `0023-*.md` with an "Amended by 0026" line
- Modify: `frontend/src/app/explore/` landing chips (fourth chip back to Valletta)
- Test: `tools/test_refresh_places.py`, the Explore landing page test

- [ ] **Step 1: Confirm the cause.** Read Valletta's population (P1082) on Wikidata and record the value and date in the PR. If it is 15,000 or more, stop and report: the cause is something else.
- [ ] **Step 2: Write the failing tests.** `test_a_capital_under_the_floor_is_kept` and `test_a_non_capital_under_the_floor_is_still_dropped`, run on recorded SPARQL results; `test_the_population_query_keeps_capitals` asserts the built query lets an item through when it is the capital (P1376 "capital of") of a sovereign state, whatever its population.
- [ ] **Step 3: Run** `uv run pytest tools/test_refresh_places.py`. Expected: FAIL.
- [ ] **Step 4: Implement** the exception in the query; refresh `places.json` with the tool; list every capital the rule adds in the PR.
- [ ] **Step 5: Write 0026** with the owner's answer ("Keep capitals (Recommended)", 20 Dec 2026) and that web search (0019) gains the same places.
- [ ] **Step 6: Chip.** The landing's fourth chip is Valletta again; its test opens `/explore/valletta`.
- [ ] **Step 7: Run** tests and `make check-fast`, regenerate screenshots, commit.

### PR 4: Near me to 50 km (#383)

**Files:**
- Modify: `frontend/src/lib/nearMe/nearestTown.ts` (`NEAR_ME_MAX_KM`)
- Test: `frontend/src/lib/nearMe/nearestTown.test.ts`
- Modify: any copy or doc naming 25 km (pre-flight: search "25 km", "25km", "twenty-five")

- [ ] **Step 1: Change the tests first.** `it("the limit is the owner's 50 km")`: `expect(NEAR_ME_MAX_KM).toBe(50)` with "Source: #383, 'Widen to 50 km (Recommended)', 20 Dec 2026 (register)". Add `it("finds a town about 40 km away")` and `it("finds none about 91 km away")` on two fixed points against one town, each distance worked by hand with the haversine formula in the comment (inputs, steps, result), not copied from the code.
- [ ] **Step 2: Run** `pnpm --dir frontend exec vitest run src/lib/nearMe`. Expected: FAIL on the limit and the 40 km case.
- [ ] **Step 3: Implement** `NEAR_ME_MAX_KM = 50`.
- [ ] **Step 4: Run** tests; fix every place the pre-flight search found; commit.

### PR 5: loading heights for the other widgets (#393)

**Files:**
- Modify: the nine widget components named in #393 (`cost_estimate`, `fare_list`, `climate_chart`, `hotel_list`, `transport_route`, `itinerary_day`, `web_results`, `choices`, `booking_approval`), `FactRow.tsx` (two or more source labels), the climate row (no months)
- Test: `frontend/e2e/` widget gallery spec

**Interfaces:**
- Consumes: P5b's pattern in `FactRow.tsx` (`loading`, `placeholder` props reserving the filled shape).

- [ ] **Step 1: Write the failing test.** `test("each widget keeps its filled height while loading")` measures loading against filled on `/dev/widgets` for all nine at 390 and 1440 px and asserts the difference is within the tolerance the builder states in the test (with its reason).
- [ ] **Step 2: Run** it. Expected: FAIL for each widget in #393's table.
- [ ] **Step 3: Implement** one widget at a time, following P5b; no figure appears in a placeholder; shimmer stops under `prefers-reduced-motion`.
- [ ] **Step 4: Run** the test, the unit tests and `make check-fast`; regenerate screenshots; commit.

### PR 6: loading cards read once in the chat (#378)

**Files:**
- Modify: `WidgetFrame.tsx:54`, `Choices.tsx`, `FactRow.tsx`, `ComparisonTable.tsx`
- Test: each component's test file

**Interfaces:**
- Produces: a way for a placeholder to know it sits in the chat log (for example a React context `InChatLog` set by the chat log), so it drops `role="status"` there.

- [ ] **Step 1: Write the failing tests.** For each component: `it("is not its own live region inside the chat log")` renders it loading inside the chat log and asserts no `role="status"`; `it("still announces itself in the trip panel")` renders it outside and asserts `role="status"`.
- [ ] **Step 2: Run** them. Expected: the first fails.
- [ ] **Step 3: Implement** the context and use it in the four components.
- [ ] **Step 4: Run** tests and `make check-fast`; commit.

### PR 7: every Cached label shows its age in a tooltip (#376)

**Files:**
- Modify: `frontend/src/components/widgets/SourceLabel.tsx` (`cachedText` splits into the word and the age)
- Create: `frontend/src/components/widgets/AgeTooltip.tsx`
- Create: `frontend/src/lib/readBack.ts`
- Modify: `frontend/src/lib/trips.ts` (`toChatMessages`), the trip panel's pinned cards, the shared trip page, the `/how-it-works` sample read
- Create: `docs/decisions/0025-cached-age-in-a-tooltip.md`; modify `docs/decisions/0011-*.md` ("Amended by 0025"), `.claude/rules/product-integrity.md` row 2
- Test: `SourceLabel.test.tsx`, `AgeTooltip.test.tsx`, `readBack.test.ts`, an end-to-end test

**Interfaces:**
- Produces: `cachedAge(label: Label, now: Date): string` in `SourceLabel.tsx`, returning today's phrases without the word "Cached": `"less than a day old"`, `"{n} day(s) old"`, `"downloaded {date}"`, `"data released {date}"`, `"age not known"`.
- Produces: `asReadBack(label: Label): Label` in `readBack.ts`: a `live` label becomes `cached` with the same `captured_at`; every other status is returned unchanged.
- Produces: `AgeTooltip({ word, age, children }: { word: string; age: string; children?: React.ReactNode })`: a focusable trigger showing `word`, whose tooltip text is `age` and is the trigger's accessible description (`aria-describedby`). It opens on hover, focus and tap; Escape, a second tap or moving away closes it (WCAG 1.4.13).

- [ ] **Step 1: Write the failing tests.**
  - `SourceLabel.test.tsx`: `it("shows only the word Cached, with the age as its description")` for a fixed `now` and `captured_at` three days earlier: visible text "Cached", `toHaveAccessibleDescription("3 days old")`. Cases for "less than a day old", "data released {date}", "downloaded {date}", "age not known", and a future `captured_at` beyond `CLOCK_SKEW_MS` (falls back, never an age). The expected strings are worked by hand from the fixed dates in each test.
  - `readBack.test.ts`: `it("turns a saved live label into cached and keeps its capture time")`; `it("leaves cached, fallback, unavailable and web search labels alone")`.
  - `AgeTooltip.test.tsx`: opens on focus, on hover and on click; closes on Escape.
  - e2e: at 390 px a tap on a Cached label shows its age and does not cover the source link; a keyboard user reaches it with Tab.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** `cachedAge`, `AgeTooltip`, `asReadBack`, and apply `asReadBack` where saved widgets are read: `toChatMessages`, pinned cards, the shared trip (replacing "Live, as of {date}"), the sample read on `/how-it-works`.
- [ ] **Step 4: Write 0025** with the owner's words ("Just live and cached maybe a tooltip over it to then say the days", 15 Dec 2026; "Your answer: tooltip only" and "Every Cached label (Recommended)", 20 Dec 2026), the amended rule 2 text, and the brief's tooltip rule named as the exception. Update `product-integrity.md` row 2 and its checks.
- [ ] **Step 5: Run** tests and `make check-fast`; regenerate screenshots; commit.

## Stop and ask

Everything AGENTS.md's batch section stops for, and also: PR 3 if Valletta has 15,000 people or more; PR 7 if an accessible tooltip needs a new dependency; PR 1 if a page cannot get a phone route to Explore without a design change.
