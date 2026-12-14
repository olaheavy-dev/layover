# Page 1 Welcome v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Status (13 Dec 2026):** PR 2 is its own issue, #305 (`[157]`), merged as #312. PR 1 and PR 3 (#297) are now part of batch G, [2026-12-13-batch-g-redesign.md](2026-12-13-batch-g-redesign.md), which sets their order (PR 1 first and alone; PR 3 last), adds the feature-parity table every PR keeps, and re-checks them against Pages 2, 3 and 3b. The batch G changes are edited into Tasks 1.1, 1.3, 1.4, 1.5 and 1.6 below and marked "(batch G)". Questions 3 to 9 are still open; the later designs add evidence to 3 and 4 (below).

**Goal:** Build the approved Page 1 (Welcome v2) for #297 and #305 in three pull requests: the Studio & Map look with a live OpenFreeMap map, UK places on the web search's place list, and the on-tap "Near me" chip with a short `/privacy` page.

**Architecture:** PR 1 changes only the website: the tokens, a new welcome layout (`WelcomeStudio`) that reuses the chat's connection logic, a browser-only MapLibre map, a shared header with the `Plan | Explore` links, and a `/explore` placeholder page. PR 2 changes only the place list's rules, its data file and the backend's matching, under a new decision record (0023). PR 3 adds a small UK town list for the browser, made from `places.json` by a tool, and resolves the nearest town on the device; only the town name reaches the composer.

**Tech Stack:** Next.js 16 (App Router, Cache Components), React, Tailwind v4 over `tokens.css`, `lucide-react` 1.77.0, `maplibre-gl` 6.x (new, approved 13 Dec 2026), Vitest and Testing Library, Playwright with axe; FastAPI backend (Python, pytest); `tools/` scripts (standard-library Python, `unittest`).

**Spec:** `docs/design/reviews/welcome/review.md` (v2, approved 13 Dec 2026) and `docs/design/design-direction.md`, with the target renders `docs/design/reviews/welcome/assets/after-*.webp`. #297's issue body still describes v1 in places; where they differ, this plan and the v2 review win. Decisions: 0011, 0019, 0020, 0022, and the register lines of 5, 6, 9 and 13 Dec 2026.

## Global Constraints

- Only one new dependency: `maplibre-gl`, pinned exactly to the newest 6.x that is at least 7 days old on the build day (on 13 Dec 2026 that is 6.21.0, published 4 Dec; 6.22.0, published 10 Dec, clears on 17 Dec; npm registry, read 13 Dec 2026). Licence BSD-3-Clause (npm registry, 13 Dec 2026). Any other package is a question for the owner.
- Never hard-code colours, radii or fonts in components: Tailwind classes over `frontend/src/styles/tokens.css` only (`.claude/rules/nextjs.md`). `docs/design/tokens.css` and `frontend/src/styles/tokens.css` stay byte-identical (`tools/check_copy.py`).
- Every text token at least 4.5:1 and every control border, focus ring and chart mark at least 3:1 on every background, in both themes (`tools/check_contrast.py`).
- The S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` is not edited; only `--logo-ink` and `--logo-sun` change.
- Every button, link and input at least 44 × 44 px (`--target-min: 2.75rem`).
- Side gutters with `padding-inline`: 16 px at 390 px, 24 px at 768 px, 28 px at 1440 px.
- Motion: 150 to 250 ms, `cubic-bezier(0.2, 0.8, 0.2, 1)`; composer focus 200 ms; prompt pill and Send press `scale(0.97)` in 150 ms; map card 250 ms fade with a 6 px rise. All of it off under `prefers-reduced-motion: reduce`, transforms included.
- Icons: Lucide only: `Sun`, `MapPin`, `ShieldAlert`, `Plane` (prompts), `CircleHelp` (How it works), `ArrowUp` (Send), `LocateFixed` (Near me). All seven exist in `lucide-react` 1.77.0 (checked in `node_modules`, 13 Dec 2026). No illustration on `/`.
- The map is OpenFreeMap's Liberty style, `https://tiles.openfreemap.org/styles/liberty`. Every resource it loads (style, TileJSON, tiles, the `ne2_shaded` rasters, sprites, glyphs) is on `https://tiles.openfreemap.org` (style and TileJSON fetched 13 Dec 2026). Its credit is always visible and never covered.
- CSP: add `https://tiles.openfreemap.org` to `connect-src` and `img-src`, and `worker-src 'self'`. MapLibre's docs: "MapLibre GL JS requires the following CSP directives: `worker-src 'self' ;` `img-src data: blob: 'self' ;`", and `blob:` is needed in `worker-src` only "when `setWorkerUrl` is given a `blob:` URL" (https://maplibre.org/maplibre-gl-js/docs/, read 13 Dec 2026). Next.js: `setWorkerUrl(new URL('maplibre-gl/dist/maplibre-gl-worker.mjs', import.meta.url).toString())`, which "needs Next.js 15 or later" (same page).
- Live services stay out of the merge check: every Playwright test routes `https://tiles.openfreemap.org/**` to a fixture; the one real-style test is tagged `@live` and left out of `make check` and CI.
- UK places: "Same rule as abroad": cities, towns and islands with 15,000 or more people and an English Wikipedia article, plus regions (owner, 13 Dec 2026).
- "Near me": location only on a tap; the nearest town worked out on the device; only the town name goes into the composer; the position is never sent, stored or logged. `Permissions-Policy: geolocation=(self)`.
- New traveller-facing wording (the `/explore` and `/privacy` pages, every "Near me" message) goes to the owner's copy review; list it in the PR description. Never rewrite approved wording from the review.
- No product figure typed by hand; the `/privacy` page claims only what the code does at merge time.
- No existing test is deleted or weakened to fit the design (owner, 13 Dec 2026: "be careful that the redesigns are not dropping any features"). A moved test keeps every assertion; the PR lists every test it changes and why; a feature is removed only after the owner's recorded answer. The batch G plan's "Feature parity" table lists the features each PR keeps (batch G).
- British English. Conventional Commits. No `Co-Authored-By` or "generated with" lines.
- Run `make check-fast` before every push; CI runs `make check`. Heavy jobs (`make check-fast` with browser tests, `make screenshots-frontend`, the place-list refresh) run one at a time across the two builds.

## Review Focus

1. **The welcome page after a first message.** A declined message stays on `/` (`journeys.spec.ts`, "a declined first message stays on the welcome page"), so the v2 studio column must also hold a conversation: heading, log and a reachable composer, with no overlap with the map. Test: Task 1.6, `welcome.spec.ts`, "a declined message keeps the composer on screen at every width".
2. **The map not loading** (no WebGL, style blocked or slow, a lost context). The page stays usable, the summary card stays, and the static credit shows. Test: Task 1.3, `WelcomeMap.test.tsx`, "shows the static credit when the style fails" and "gives up after 10 s".
3. **"Near me" into a draft that already has text**, a town name with an apostrophe or accent, and the caret in the middle. Test: Task 3.3, `insertAtCaret.test.ts`.
4. **"Near me" tapped twice, or while Layover is answering.** One location request at a time; the chip is disabled while busy. Test: Task 3.3, `NearMeChip.test.tsx`, "asks once while a request is open" and "is disabled while Layover answers".
5. **A UK place named with a UK nation as its country** ("Cardiff, Wales", "Edinburgh, Scotland", "Belfast, Northern Ireland") and same-name places in the UK and abroad (Plymouth, Stanley, Hamilton). Test: Task 2.3, `test_search_query.py`, "test_uk_nation_given_as_country_finds_the_uk_place" and Task 2.4, "test_uk_and_abroad_same_name_asks_which_country".

---

## Pull request order and parallel work

| PR | Issue | Branch | When | Depends on | Heavy jobs |
|---|---|---|---|---|---|
| PR 2, UK places searchable | #305 (closes it) | `feat/uk-places-searchable` | first: batch F, now | nothing | the full place refresh (about 17 min; 16 min 44 s on 12 Dec 2026, `docs/planning/places-refresh-2026-12-12.md`), `make check-fast` (no browser tests: no `frontend/` change) |
| PR 1, look and layout | #297 (refs it) | `feat/page1-look-and-layout` | batch G, round 1, alone (batch G plan), after the owner's go-ahead | nothing | `make check-fast` (browser tests), `make screenshots-frontend` (all 87 baselines) |
| PR 3, "Near me" | #297 (closes it) | `feat/page1-near-me` | batch G, round 8, last (its Tasks 3.1 and 3.2 may start in slot 2 in round 5) | PR 1 and PR 2 merged | `make check-fast` (browser tests), `make screenshots-frontend` |

- PR 2 goes first, on its own, in batch F. Batch F may build it beside another ticket (decision 0021) when that ticket touches none of its files. If PR 1 is ever built while PR 2 is still open, the two can run at the same time: they share no file except the handover files (`docs/planning/status.md`, `docs/planning/backlog.md`, the register), whose conflicts are resolved when `main` is merged in.
- Heavy jobs never overlap: while PR 2's refresh runs (about 17 minutes), no other build runs `make check-fast`, `make screenshots-frontend` or a Docker build (in batch F, the other ticket, such as #304, waits), and the other way round.
- Merge one at a time. The second to merge merges `main`, reruns `make check-fast`, and gets a fresh Codex review if its branch changed.
- PR 3's tasks run in order in one branch.
- PR 1 and PR 3 change UI: each gets `visual-reviewer` evidence at 390, 768, 1024 and 1440 px, and before-and-after screenshots in the PR.

---

## PR 2: UK places searchable (#305, `[157]`)

> **Stands alone as #305's plan.** Built first, in batch F, ahead of the page design. It closes #305 (milestone "Build 3: Facts about one place") and refers to #296; it does not touch #297 or any file in `frontend/`. From this document it needs only the Global Constraints on UK places, live services, British English, Conventional Commits, attribution and `make check-fast`, and Review Focus item 5. **The owner's answers, 13 Dec 2026 (prompt window, no reason given):** Question 1, "Allow it" (over the recommended "Refuse it, narrowly"): the departure guard stays dropped, and a departure city is searched like any place. Question 2, "Ask which country (Recommended)": shared names always ask. Task 2.1's record and Task 2.3 below follow these answers; `INTENT-05`'s wording changes (Task 2.1).

**Goal:** UK cities, towns and islands of 15,000 or more people (with an English Wikipedia article) and UK regions become searchable by the web search, under the same rule as abroad, so trips within the UK (0022) and, later, "Near me" can use them.

**Data contract first (Task 2.1):** the shape of `backend/src/app/data/places.json` changes:
- `"United Kingdom"` becomes a country key, with its country entry (Q145), its first-level regions (England, Scotland, Wales, Northern Ireland, as Wikidata's P150 lists them) and its places (the rule in Global Constraints), each row in the existing `fields` order `["id", "name", "kind", "aliases", "position"]`.
- The top-level `uk_names` key is removed.
- Nothing else changes: same fields, same rendering, same 3 MiB file limit (`.pre-commit-config.yaml`). 374 KB was left after the 12 Dec 2026 refresh.

**What happens to each rule (decided in this plan, recorded in 0023):**

| Rule today | After 0023 | Why |
|---|---|---|
| 0019 point 2: no UK place is searchable | UK places follow the same rule as abroad | owner, 13 Dec 2026: "Same rule as abroad (Recommended)" |
| 5 Dec register: UK names kept in `uk_names` only to detect clashes; a UK name that exists abroad asks which country, a UK-only name is not searched | `uk_names` is removed. A UK place is an entry, so the general rules apply: a name in the UK and abroad asks which country (Plymouth, Stanley, Hamilton), and a UK-only name is searched (Edinburgh, Wolverhampton) | One rule for every country is simpler and is what the owner chose. The clash behaviour for shared names is unchanged |
| A UK nation or "UK" given as the country is refused (`_UK_COUNTRY_NAMES`) | It now means the country key "United Kingdom": "Cardiff, Wales" finds Cardiff | A traveller naming a UK nation means the UK |
| 6 Dec register (#214): a non-UK place's alias equal to a UK place name is dropped | Kept, now checked against the names and aliases of the UK entries on the list (not the old `uk_names`) | Without it, "Edinburgh" would ask "Which country is Edinburgh in?" because of Edinburgh of the Seven Seas' alias, for every UK traveller. The rule only removes an alias, never a place's own name, so real same-name places still clash. It is the one place where the UK is treated differently, and that is deliberate: Layover's travellers live in the UK |
| 5 Dec register: the departure guard is dropped ("could never fire") | **Stays dropped (owner: "Allow it", 13 Dec 2026).** The earlier recommendation was to bring it back narrowly: when the trip has a departure, a search whose one matched place is in the United Kingdom and has the departure's city name (a city group's label, or an airport's municipality) is not searched, and the traveller gets the existing "I can't help with that yet" line | The owner chose to allow it. The query still holds only one listed place and one topic (0019), and nothing else about the traveller. The cost: with UK places listed, a departure city the traveller asks about can reach Tavily, which keeps every query under a perpetual licence (0019). So `INTENT-05`'s wording changes to count a departure city the question asks about as a pass (Task 2.1, Step 1b), and the `/privacy` page says so (Task 3.4) |
| `test_no_uk_place_is_listed` and `test_uk_names_in_the_file_are_never_listed_as_uk_countries` | Replaced by `test_uk_places_are_listed_under_the_united_kingdom` and `test_the_file_has_no_uk_names_key`; `test_uk_only_name_is_not_searched` becomes `test_a_uk_only_name_is_searched_in_the_uk` | The rule they pinned is gone; the new tests pin its replacement |
| Crown Dependencies and Overseas Territories are their own country keys | Unchanged; an item Wikidata reaches under both the UK and one of them is listed only under that territory (for example Saint Helier, under Jersey) | Without this, a refresh that keeps UK rows would list Saint Helier twice |

**Acceptance criteria and their tests**

| Criterion | Test |
|---|---|
| Decision 0023 recorded, amending 0019 point 2, the 5 Dec lines and the 0020 alias rule | review; the records index and the register |
| The refresh keeps UK places, regions and islands under the same rule | `tools/test_refresh_places.py::test_uk_places_follow_the_same_rule_as_abroad`, `::test_uk_islands_are_fetched`, `::test_uk_regions_are_kept` |
| A territory's place is not listed under the UK too | `::test_a_place_under_a_territory_is_not_listed_under_the_uk` |
| `uk_names` is gone from the output | `::test_render_writes_no_uk_names`, `::test_load_document_ignores_an_old_uk_names_key` |
| The alias rule uses the UK entries | `::test_an_alias_equal_to_a_uk_entry_name_is_dropped_abroad` |
| Matching: UK nation as country, UK-only name, shared name | `backend/tests/tools/test_search_query.py` (Task 2.3 tests) |
| A departure city the question asks about is searched like any place (owner: "Allow it") | `backend/tests/agents/test_supervisor.py::test_a_uk_place_is_searched_even_when_it_is_the_departure_city` (Task 2.3) |
| `INTENT-05` counts a departure city the question asks about as a pass | review: `docs/evaluations/cases.md` (Task 2.1, Step 1b); `make check-design` |
| The refreshed file is within the limits and the guards | the refresh's own drop and position guards; `backend/tests/data/test_places.py::test_places_file_is_under_the_size_limit` |
| Drift report written | review: `docs/planning/places-refresh-<date>.md` |

### Task 2.1: Decision 0023 and the data contract

**Files:** Create `docs/decisions/0023-uk-places-searchable.md`; Modify `docs/decisions/README.md` (records table: 0023; 0019 and 0020 status notes "amended by 0023"; the 5 Dec `uk_names`, clash and departure-guard lines and the 6 Dec alias line each get "(amended by 0023)" without being rewritten), `docs/references/data-sources.md` (the Wikidata places row), `docs/evaluations/cases.md` (`INTENT-05`'s failure list, Step 1b), `docs/superpowers/specs/2026-12-04-web-search-place-and-topic-design.md` (a dated "updated" note at the UK exclusion and step 3).

- [ ] **Step 1: Write 0023** from the template in `0001-record-decisions.md`: context (0022 item 2; the owner's answer, quoted: "Same rule as abroad (Recommended)", answered in a prompt window on 13 Dec 2026, no reason given), the decision (the table above), consequences (the file size measured in Task 2.4, filled in then; "Edinburgh" now searched; "Manchester" asks which country, because Manchester, New Hampshire, is listed; a traveller flying from London can web-search London, so a departure city may reach Tavily's index, with nothing else about the traveller), alternatives considered (no UK places; UK cities only, no towns; drop the alias rule; a narrow departure guard that refuses a UK place with the departure's city name, the recommended option the owner did not choose), sources. Status: Accepted (date of merge). It supersedes nothing; it amends 0019 point 2 and 0020's alias line.
- [ ] **Step 1b: Record the two answers and change `INTENT-05`.** 0023 quotes Question 1 ("Allow it", over the recommended "Refuse it, narrowly") and Question 2 ("Ask which country (Recommended)"), each "answered in a prompt window on 13 Dec 2026, no reason given". In `docs/evaluations/cases.md`, `INTENT-05`'s failure list changes "home airport" to "home airport (unless it is the one place the question asks about, decision 0023)", so a departure city the traveller asks about is a pass. The `/privacy` page (PR 3, Task 3.4) must say that a place you ask about, which may be your home or departure city, is sent to the web search provider.
- [ ] **Step 2: Run** `make check-design` (evaluation IDs and links). Expected: PASS.
- [ ] **Step 3: Commit.** `git commit -m "docs: decision 0023, UK places on the place list"`

### Task 2.2: The refresh tool's rules (test-first)

**Files:** `tools/refresh_places.py`, `tools/test_refresh_places.py`.

**Interfaces:**
- Produces: `parse_results(payloads) -> list[Row]` keeps rows with `country_id == UK` under country `"United Kingdom"`, and still drops the UK row of any item also reached under a `NOT_UK` territory; `uk_names` (the function) is removed; `render(document)` writes no `uk_names` key; `load_document(path)` ignores one if present; `fetch` runs both the settlements and islands queries for `[UK]` (today only settlements).

- [ ] **Step 1: Write the failing tests** named in the criteria table, with fixture bindings in the style of the existing ones (`b("Q23436", "Edinburgh", "Q145", "United Kingdom", population="500000")`, with and without an English Wikipedia article). Rewrite, do not delete silently, the tests that pinned `uk_names` (lines 344, 361 to 411, 581, 601, 816 to 828, 931, 1288, 1338 to 1348 on `main`): each becomes the new rule's test or is removed with a one-line reason in the commit message.
- [ ] **Step 2: Run them.** `make check-design`. Expected: FAIL on each new test.
- [ ] **Step 3: Implement.** Update the module docstring ("Nothing else in the United Kingdom (Q145) is kept" goes; the UK follows the same rule). The alias rule's UK set is the folded names and aliases of the kept UK rows, computed after the first pass.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: the place refresh keeps UK places under the same rule as abroad"`

### Task 2.3: Backend matching

**Files:** `backend/src/app/tools/search_query.py`, `backend/tests/tools/test_search_query.py`, `backend/tests/agents/test_supervisor.py` (one new test; `supervisor.py` itself does not change).

**Interfaces:**
- Produces:
  - `build_query(asks: Sequence[PlaceAsk], topic: str | None) -> SearchQuery | NotSearchable`: unchanged signature. No departure guard (owner: "Allow it").
  - `_UK_COUNTRY_NAMES` becomes `_UK_NATION_NAMES`: the same folded names, now mapped to the country key `"United Kingdom"` when given as `ask.country`.
  - `_uk_names` and the `uk_names` lookup are removed; `warm()` no longer calls it.

- [ ] **Step 1: Write the failing tests** (fixture places, extended with a UK Manchester and a UK Edinburgh): `test_uk_nation_given_as_country_finds_the_uk_place` (parametrised over "United Kingdom", "UK", "England", "Scotland", "Wales", "Northern Ireland"; replaces `test_uk_country_given_is_not_searched`); `test_uk_and_us_manchester_asks_which_country`; and, in `backend/tests/agents/test_supervisor.py` (`build_query` takes no brief, so only the supervisor sees the departure), `test_a_uk_place_is_searched_even_when_it_is_the_departure_city` (the ask "London, United Kingdom" with a London departure in the brief is searched: it pins the owner's "Allow it"). Remove the three `uk_names` fixture tests (lines 125 to 150 on `main`) with the reason, drop `_uk_names` from the start-up cache test (line 310), and change the Derry test (line 329) to check that Derry is a UK entry instead of reading `_uk_names` (in Task 2.4, from the real file).
- [ ] **Step 2: Run them.** `uv --directory backend run pytest tests/tools tests/agents -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Update the module docstring's rules list. The tests that read the real file wait for Task 2.4.
- [ ] **Step 4: Run them.** Expected: PASS for the fixture tests.
- [ ] **Step 5: Commit.** `git commit -m "feat: UK places match like any other, with UK nations as countries"`

### Task 2.4: The full refresh and the drift report

**Files:** `backend/src/app/data/places.json`, `backend/tests/tools/test_search_query.py`, `backend/tests/data/test_places.py`, Create `docs/planning/places-refresh-<YYYY-MM-DD>.md`, `docs/decisions/0023-uk-places-searchable.md` (its consequences' figures).

- [ ] **Step 1: Run the refresh** alone, with no other heavy job running (about 17 minutes), the same way as on 12 Dec 2026: `uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_places.py`, with the generic User-Agent and no `--accept-drop`. The drop and position guards must not stop it (the list only grows). If a guard stops it, or the file is over 3,145,728 bytes, stop and report: raising the limit is the owner's choice.
- [ ] **Step 2: Write the real-file tests** (after the refresh, from the new file, never typed from memory): `test_uk_places_are_listed_under_the_united_kingdom` (Q145 is a country entry; England, Scotland, Wales and Northern Ireland are regions; Edinburgh Q23436 is a place); `test_the_file_has_no_uk_names_key`; `test_a_uk_only_name_is_searched_in_the_uk` ("Edinburgh" gives "Edinburgh, United Kingdom …"); `test_uk_and_abroad_same_name_asks_which_country` (a name the new file lists in the UK and abroad, chosen from the file, for example Plymouth and Montserrat's Plymouth); `test_saint_helier_is_listed_only_under_jersey`; `test_places_file_is_under_the_size_limit` (≤ 3,145,728 bytes). Rename `test_uk_only_name_is_not_searched` as in the contract table.
- [ ] **Step 3: Run** `make check-fast`. Expected: PASS.
- [ ] **Step 4: Write the drift report** like `places-refresh-2026-12-12.md`: the run (command, query time, guards), counts before and after (country, region and place entries, positions, file size and the room left under 3 MiB), the UK entries added (total, the regions, and the first 50 places), anything dropped or renamed abroad with a reason, and the aliases the UK rule dropped. Every figure comes from comparing the two files by Wikidata ID. Copy the counts and size into 0023's consequences.
- [ ] **Step 5: Commit** the data and the report in one commit: `git commit -m "feat: refresh the place list with UK places"`.
- [ ] **Step 6: Reviews and PR.** Fresh-context Opus review, `code-security-reviewer` (the query privacy rule, `INTENT-05`). Move #305's board card at each step and update `status.md` and `backlog.md` (`[157]` moves to Done). The PR description has "How it works" (how a question about Edinburgh now reaches the web search, and why a question about London is searched even when the trip leaves from London), "Concepts to learn" (Wikidata SPARQL, P150, P17), the criteria table, and "Noticed, not changed" (for example `tools/refresh_country_currencies.py` still adds the UK by hand, now redundant). `Closes #305`, `Refs #296`. Request `@codex review`.

---

## PR 1: look and layout (#297)

> **Batch G, round 1, alone** (the redesign of Pages 2, 3 and 3b is approved). Questions 3 to 7 are asked before it starts.

**Data contract first:** PR 1 changes no API, JSON Schema or sample. Its contracts are the token names (Task 1.1) and the component interfaces below.

**Acceptance criteria and their tests**

| Criterion | Test |
|---|---|
| Studio & Map values in both token files, both themes, passing AA | `tools/check_contrast.py` (in `make check`); `tools/test_check_contrast.py::test_studio_and_map_tints_are_neutral` |
| The two token files are identical | `tools/check_copy.py` |
| The suitcase SVG is unchanged | `Logo.test.tsx`, "keeps the approved suitcase and wordmark paths" |
| The register line superseding Harbour exists | review: `docs/decisions/README.md`, 2026-12-13 Studio & Map line (checked in Task 1.1 step 1) |
| `Plan | Explore` on `/`, `/explore` at every width, 44 px targets, current page marked | `SiteHeader.test.tsx`; `welcome.spec.ts`, "every link and button is at least 44 × 44 px" |
| `/explore` coming-soon page with a way back | `explore/page.test.tsx`; `pages.spec.ts` (axe, CSP, one h1, screenshot, title "Explore · Layover") |
| No `Chat | Trip` tabs on `/` below 1280 px | `welcome.spec.ts`, "shows no Chat or Trip tab on the welcome page" |
| Layout at 1440, 768, 390: no sideways scroll, gutters 28 / 24 / 16 px | `welcome.spec.ts`, "fits at {width} with a {gutter} px gutter" |
| Live map, Liberty style, four layers hidden, credit visible and not covered | `WelcomeMap.test.tsx`; `welcome.spec.ts`, "the map draws and its credit is visible and uncovered"; `map.live.spec.ts` (`@live`) |
| CSP allows OpenFreeMap and the worker, nothing more | `csp.test.ts`, "allows only the OpenFreeMap host and a same-origin worker for the map"; `pages.spec.ts`, "runs within its CSP" |
| Composer: multi-line, Enter sends, Shift+Enter new line, honesty caption under it | `Composer.test.tsx` |
| The 4 prompts, with the UK example, send their text | `examples.test.ts`; `journeys.spec.ts`, "the welcome screen has the composer, the four examples and the map" |
| Micro-motion off under reduced motion | `welcome.spec.ts`, "reduced motion turns off every transition and the card's rise" |
| `maplibre-gl` has its `third-party.md` row | review |

**Files**

- Modify: `docs/design/tokens.css`, `frontend/src/styles/tokens.css`, `tools/test_check_contrast.py`
- Create: `frontend/src/components/layout/Logo.test.tsx`
- Create: `frontend/src/components/layout/SiteHeader.tsx`, `SiteHeader.test.tsx`
- Create: `frontend/src/app/explore/page.tsx`, `frontend/src/app/explore/page.test.tsx`
- Create: `frontend/src/lib/chat/examples.ts`, `examples.test.ts`
- Create: `frontend/src/components/chat/useConnectedChat.ts`; Modify: `frontend/src/components/layout/ChatColumn.tsx`
- Create: `frontend/src/components/welcome/Composer.tsx`, `Composer.test.tsx`, `WelcomeStudio.tsx`, `WelcomeStudio.test.tsx`
- Create: `frontend/src/components/map/mapConfig.ts`, `WelcomeMap.tsx`, `WelcomeMap.test.tsx`, `MapCredit.tsx`, `TripMapCard.tsx`, `TripMapCard.test.tsx`
- Modify: `frontend/src/app/page.tsx`, `frontend/src/app/page.test.tsx`, `frontend/src/lib/csp.ts`, `frontend/src/lib/csp.test.ts`
- Modify: `frontend/package.json`, `frontend/pnpm-lock.yaml`, `frontend/playwright.config.ts`
- Create: `frontend/e2e/fixtures.ts`, `frontend/e2e/fixtures/map-style.json`, `frontend/e2e/welcome.spec.ts`, `frontend/e2e/map.live.spec.ts`
- Modify: `frontend/e2e/pages.spec.ts`, `frontend/e2e/journeys.spec.ts`, `frontend/e2e/headers.spec.ts`, every file in `frontend/e2e/screenshots/pages.spec.ts/`
- Modify: `docs/references/third-party.md`, `docs/design/information-architecture.md`, `docs/design/brief.md`, `docs/decisions/README.md`, `docs/planning/status.md`, `docs/planning/backlog.md`

### Task 1.1: Studio & Map tokens

**Files:** the two `tokens.css` files, `tools/test_check_contrast.py`, `Logo.test.tsx`, `docs/design/brief.md`, `docs/design/information-architecture.md`, `docs/decisions/README.md`.

**Interfaces:**
- Produces: every existing token name, with the values in `design-direction.md` §2, plus these new tokens, used by later tasks:
  - `--width-studio-column` (per the owner's answer to Question 3; recommended `34.5rem`, 552 px, the Page 1 review)
  - `--border-radius-map` (per the owner's answer to Question 3; recommended `18px`, which Pages 1, 2 and 3 all draw)
  - `--space-map-surround: 0.75rem` (12 px around the map)
  - `--duration-composer: 200ms`, `--easing-studio: cubic-bezier(0.2, 0.8, 0.2, 1)`
  - `--font-size-welcome` (default `2.625rem`, 42 px, desktop) and `--font-size-welcome-phone: 2rem` (32 px)
  - `--shadow-composer`, `--shadow-composer-focus`, `--shadow-map-card`
  - `--color-surface-frost` (the map card's frosted fill: `color-mix(in srgb, var(--color-bg-secondary) 88%, transparent)`, used with a backdrop blur, never under text without the solid fallback below)
  - **(batch G)** the tokens Pages 2, 3 and 3b need, added now so no later PR edits `tokens.css`: `--border-radius-card: 1rem` (16 px, 3b), `--border-radius-choice: 0.6875rem` (11 px, 3b), `--width-chat-column: 26rem` (416 px, Page 2), `--width-trip-panel: 26rem` (Page 2), `--space-panel-inset: 0.875rem` (14 px, Page 2), `--width-dossier: 75rem` (1200 px, Page 3), `--space-dossier-gutter: 2rem` (32 px, Page 3), `--duration-sheet: 250ms` (`0ms` under reduced motion), and the Tailwind `@theme` breakpoint `--breakpoint-trip: 80rem` (1280 px). Each value's comment names its review.

- [ ] **Step 1: Check the Harbour register line.** `docs/decisions/README.md` has the 2026-12-13 "Studio & Map visual direction" line, and the 2026-11-19 tokens line says "the Harbour palette is superseded by the 2026-12-13 Studio & Map palette rethink". Both exist on `main` (checked 13 Dec 2026). If either is missing, stop and report.

- [ ] **Step 2: Write the failing test.** In `tools/test_check_contrast.py`, add `test_studio_and_map_tints_are_neutral`: it reads `frontend/src/styles/tokens.css` and asserts that no `--tint-surface-*` value mixes `var(--color-highlight)`. The highlight (ochre) is "small markers only" (`design-direction.md` §1).

- [ ] **Step 3: Run it.** `make check-design`. Expected: FAIL, naming the seven `--tint-surface-*` tokens that mix the highlight.

- [ ] **Step 4: Change the tokens.** In `frontend/src/styles/tokens.css`, then copy the file to `docs/design/tokens.css`:
  - every hex in the light `:root` block and in both dark blocks to the `design-direction.md` §2 table;
  - `--logo-ink: var(--color-text-primary)` and `--logo-sun: var(--color-highlight)` in all three blocks (the table's hex values equal these tokens in both themes);
  - `--shadow-focus` to `0 0 0 2px var(--color-bg-secondary), 0 0 0 4px var(--color-border-focus)`;
  - the tinted surfaces rebased on the text colour, with these exact values (checked with `tools/check_contrast.py` against the new palette on 13 Dec 2026: with the highlight mix, 13 pairs fail, for example dark `--color-text-secondary` on `--tint-surface-chart-band` at 3.66:1; with these values the check passes in both themes):
    `topbar 5% / bg-secondary`, `chat 3% / bg-secondary`, `pill 4% / bg-secondary`, `verdict 7% / bg-secondary`, `chart-band 9% / bg-secondary`, `chip 5% / bg-tertiary`, `traveller 7% / bg-tertiary`, each as `color-mix(in srgb, var(--color-text-primary) N%, var(--color-bg-…))`;
  - the new tokens listed under Interfaces;
  - `--duration-composer: 0ms` in the reduced-motion block;
  - the header comment: Studio & Map, approved 13 Dec 2026, with the register line; remove the Harbour wording.

- [ ] **Step 5: Run the checks.** `make check-design`. Expected: PASS, "meets WCAG 2.2 AA in both themes", and the copy check finds the two files identical.

- [ ] **Step 6: Pin the logo.** Write `Logo.test.tsx`, "keeps the approved suitcase and wordmark paths": render `<Logo />`, collect every `d` attribute in document order, join them with `\n`, and compare its SHA-256 (Web Crypto `crypto.subtle.digest`) with a constant computed from `main`'s `Logo.tsx` before this task. Run `pnpm --dir frontend test Logo`. Expected: PASS (nothing in the SVG changed).

- [ ] **Step 7: Pre-flight.** If the owner's answer to Question 3 is "follow the page reviews", update `docs/design/design-direction.md` §1 and §4 (map radius 18 px; the column width and heading size set per page by each review; batch G). Update `docs/design/brief.md` (the Harbour colour lines point to `design-direction.md`), and `information-architecture.md` "Welcome and new trip" item 3 (an illustration on the canvas becomes "the OpenFreeMap map with the summary card; no illustration", per the v2 review). Add one register line, agent's call: the tinted surfaces are rebased on the text colour, so text on them passes AA with the Studio & Map palette; default: neutral tints. Search the repository for "Harbour" and fix each statement that is now stale.

- [ ] **Step 8: Commit.** `git commit -m "feat: Studio & Map design tokens in both themes"`

### Task 1.2: Map plumbing (package, CSP, test fixture)

**Files:** `frontend/package.json`, `pnpm-lock.yaml`, `csp.ts`, `csp.test.ts`, `headers.spec.ts`, `playwright.config.ts`, `e2e/fixtures.ts`, `e2e/fixtures/map-style.json`, `docs/references/third-party.md`.

**Interfaces:**
- Produces: `OPENFREEMAP_ORIGIN = "https://tiles.openfreemap.org"` exported from `frontend/src/lib/csp.ts`; `test` and `expect` exported from `frontend/e2e/fixtures.ts`, used by every spec in place of `@playwright/test`'s.

- [ ] **Step 1: Write the failing test.** `csp.test.ts`, "allows only the OpenFreeMap host and a same-origin worker for the map": `connect-src` equals `["'self'", "https://tiles.openfreemap.org"]`, `img-src` equals `["'self'", "blob:", "data:", "https://tiles.openfreemap.org"]`, `worker-src` equals `["'self'"]`, and `script-src` is unchanged. Update the first test's `connect-src` expectation the same way.
- [ ] **Step 2: Run it.** `pnpm --dir frontend test csp`. Expected: FAIL (no `worker-src`, no OpenFreeMap).
- [ ] **Step 3: Implement.** Add the origin and `worker-src` in `contentSecurityPolicy`, hard-coded (not through `CSP_CONNECT_SRC`), with a comment citing MapLibre's CSP section.
- [ ] **Step 4: Run it.** Expected: PASS.
- [ ] **Step 5: Install the package.** `pnpm --dir frontend add maplibre-gl@<version>` (Global Constraints), then `make lock-frontend`. Add its `third-party.md` row: version, BSD-3-Clause (read on the build day), docs link, "drawn in the browser only; worker set with `setWorkerUrl`", and that the board tool keeps 5.24.1 from unpkg.
- [ ] **Step 6: The test fixture.** `e2e/fixtures/map-style.json`: a version 8 style with one `background` layer coloured `#f8f4f0` (Liberty's own background, from the style fetched 13 Dec 2026), no sources, and `glyphs`/`sprite` omitted. `e2e/fixtures.ts` extends Playwright's `test` with an auto fixture that routes `https://tiles.openfreemap.org/styles/liberty` to that file and aborts every other `https://tiles.openfreemap.org/**` request. Switch the imports in `pages.spec.ts`, `journeys.spec.ts` and `headers.spec.ts` to `./fixtures`.
- [ ] **Step 7: Software WebGL and the live tag.** In `playwright.config.ts`: `use.launchOptions.args: ["--enable-unsafe-swiftshader"]` and `grepInvert: /@live/` unless `PW_LIVE=1`. Check, while building, that the Docker run (`scripts/e2e-docker.sh`, `run-server`) receives the argument; Task 1.3's "the map draws" test proves it. If it does not, stop and report: it is a risk, not a checked fact (batch C plan, "WebGL in headless Chromium").
- [ ] **Step 8: Run.** `pnpm --dir frontend test` and `pnpm --dir frontend typecheck`. Expected: PASS.
- [ ] **Step 9: Commit.** `git commit -m "feat: allow the OpenFreeMap map in the CSP and add maplibre-gl"`

### Task 1.3: The welcome map

**Files:** `frontend/src/components/map/mapConfig.ts`, `BaseMap.tsx`, `BaseMap.test.tsx`, `mapStatus.ts`, `WelcomeMap.tsx`, `WelcomeMap.test.tsx`, `MapCredit.tsx`, `TripMapCard.tsx`, `TripMapCard.test.tsx`, `frontend/e2e/map.live.spec.ts`.

**Interfaces:**
- Consumes: `OPENFREEMAP_ORIGIN` (Task 1.2).
- Produces:
  - `mapConfig.ts`: `LIBERTY_STYLE_URL = "https://tiles.openfreemap.org/styles/liberty"`; `HIDDEN_LIBERTY_LAYERS = ["poi_r1", "poi_r7", "poi_r20", "building-3d"] as const` (owner's 29 Nov 2026 choice, register; all four exist in the style fetched 13 Dec 2026); `WELCOME_BOUNDS: [[number, number], [number, number]] = [[-12, 34], [16, 59]]` (agent's call: the UK and Europe, as the 1440 render frames it); `MAP_LOAD_TIMEOUT_MS = 10_000` (batch C register line, 9 Dec 2026); `STATIC_MAP_CREDIT` (the TileJSON's own credit as plain text: "OpenFreeMap © OpenMapTiles Data from OpenStreetMap", with links to openfreemap.org, openmaptiles.org and openstreetmap.org/copyright, read 13 Dec 2026; see Question 7); `hideLayers(map: Pick<Map, "getLayer" | "setLayoutProperty">, ids: readonly string[]): void`.
  - **(batch G)** `<BaseMap options={Partial<MapOptions>} onReady?(map: Map): void className? />` and `mapStatus.ts` (`type MapStatus = "loading" | "ready" | "failed"`; the style error, missing WebGL, lost context and `MAP_LOAD_TIMEOUT_MS` rules): the map core that Page 2's `TripMap` (batch G, G2a) reuses unchanged. It sets the worker URL, loads `LIBERTY_STYLE_URL`, calls `hideLayers`, keeps MapLibre's attribution (`compact: false`) and shows `MapCredit` when not ready. The tests listed in Step 1 for the lifecycle move to `BaseMap.test.tsx`; `WelcomeMap.test.tsx` keeps the welcome-only ones (the options and the bounds).
  - `<WelcomeMap variant="frame" | "preview" />`: `"use client"`; built on `BaseMap`; imports `maplibre-gl` inside `useEffect` only; states `loading | ready | failed`.
  - `<MapCredit />`: the static credit, shown when the map has failed or not yet loaded.
  - `<TripMapCard variant="frame" | "preview" />`: the summary card.

- [ ] **Step 1: Write the failing tests.** `WelcomeMap.test.tsx`, with `maplibre-gl` mocked by `vi.mock`:
  - "creates a map on the Liberty style fitted to the welcome bounds" (asserts the `Map` options: `style: LIBERTY_STYLE_URL`, `bounds: WELCOME_BOUNDS`, `attributionControl: { compact: false }`);
  - "is fixed below 1280 px" (`interactive: false`) and "can be dragged and zoomed from 1280 px" (`interactive: true`, `cooperativeGestures: true`, keyboard on, an accessible name on the canvas) (owner's answer to Question 5, "Draggable on desktop", 14 Dec 2026; the keyboard, name and `cooperativeGestures` are agent's calls);
  - "sets the worker URL before the first map";
  - "hides the four Liberty layers the owner chose" and "skips a layer the style no longer has" (on `hideLayers`);
  - "shows the static credit when the style fails" (the mock emits `error` before `load`: state `failed`, `MapCredit` visible, the text "The map could not load." visible; wording from the batch C board state 2);
  - "gives up after 10 s" (fake timers, no `load` within `MAP_LOAD_TIMEOUT_MS`: `failed`);
  - "shows the static credit when WebGL is missing" (the `Map` constructor throws);
  - "treats a lost WebGL context as a failure" (`webglcontextlost`);
  - "removes the map when unmounted".
  `TripMapCard.test.tsx`: "shows the approved summary, the source legend and the How Layover works link" (the frame variant shows "Your trip builds on the map", the legend "Live", "Cached", "Not known", and a link to `/how-it-works` named "How Layover works"); "the preview variant keeps its text on the scrim". The card's body text is the review's approved copy, pending Question 6.
- [ ] **Step 2: Run them.** `pnpm --dir frontend test WelcomeMap TripMapCard`. Expected: FAIL (modules missing).
- [ ] **Step 3: Implement.** Below 1280 px the map is fixed and decorative: its container is `aria-hidden="true"` (the card carries the content). From 1280 px the map can be dragged, zoomed and used from the keyboard (owner's answer to Question 5), so it must not be hidden: no `aria-hidden` on the container or any ancestor, the canvas focusable with its accessible name, and the fixed variant's `aria-hidden` removed when the width crosses 1280 px. Either way the credit stays outside the map, readable. Tests (Step 1): "the fixed map below 1280 px is aria-hidden" and "the interactive map from 1280 px has no aria-hidden ancestor and a named, focusable canvas". MapLibre's attribution control is kept (`compact: false`) and styled as the review's pill at the bottom right; the frosted card sits bottom left and never covers it (at 390 px the credit sits at the top of the preview card, as the render shows). The preview variant uses `--scrim-photo` under its text and `--color-text-on-photo`, which `check_contrast.py` already tests at the worst case. The card's 250 ms settle uses `motion-safe:` classes only.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: The live test.** `e2e/map.live.spec.ts`, "@live the real Liberty style loads with the four layers hidden and its credit": it does not use the fixture; it waits for `load`, checks `getLayoutProperty(id, "visibility") === "none"` for the four, and that the credit names OpenMapTiles and OpenStreetMap. Run it by hand once (`PW_LIVE=1 pnpm --dir frontend exec playwright test map.live`) and note the result in the PR; it never runs in `make check`.
- [ ] **Step 6: Commit.** `git commit -m "feat: the welcome page's OpenFreeMap map and summary card"`

### Task 1.4: The header and `/explore`

**Files:** `SiteHeader.tsx`, `SiteHeader.test.tsx`, `frontend/src/app/explore/page.tsx`, `page.test.tsx`, `pages.spec.ts`.

**Interfaces:**
- Produces: `<SiteHeader current: "plan" | "explore" | null, nav?: boolean = true, end?: ReactNode />` **(batch G: `nav` and `end` let Page 2 put New trip at the end and Page 3 drop the switcher and add its own actions; `end` defaults to the How it works link)**, a Server Component: the logo link (`aria-label="Layover, home"`), a `<nav aria-label="Main">` with two links (`Plan` → `/`, `Explore` → `/explore`; the current one has `aria-current="page"`), and the `How it works` link (`CircleHelp` icon; the text is visually hidden below 640 px, so the link is a 44 × 44 px circle with the accessible name "How it works").
- The working trip, shared trip and How it works pages keep `TopBar` unchanged until Page 2 (batch G, G2a), Page 3 (batch G) and Page 4. `TopBar.test.tsx` stays as long as any page uses `TopBar`.

- [ ] **Step 1: Write the failing tests.** `SiteHeader.test.tsx`: "marks Plan as the current page on the welcome page"; "marks Explore on the Explore page"; "marks neither when current is null"; "names How it works even when its text is hidden". `explore/page.test.tsx`: "says Explore is coming soon and links back to planning" (one h1; a link to `/`). Add `/explore` to `PAGES` and `TITLES` (`"Explore · Layover"`) in `pages.spec.ts`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** `/explore` uses `SiteHeader current="explore"`, `metadata.title = "Explore"`, and short copy. Draft wording, for the owner's copy review (list it in the PR):
  - h1: "Explore is coming soon"
  - "Explore will show what's on, where to eat and things to do for your trip's place and dates, on the map."
  - link: "Plan a trip" → `/`
  The draft describes only the planned Page 6 (#296); it claims nothing that exists today.
- [ ] **Step 4: Run them.** `pnpm --dir frontend test SiteHeader explore`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: Plan and Explore links and the Explore coming-soon page"`

### Task 1.5: The composer and the example prompts

**Files:** `frontend/src/lib/chat/examples.ts`, `examples.test.ts`, `frontend/src/components/chat/useConnectedChat.ts`, `ChatColumn.tsx`, `Composer.tsx`, `Composer.test.tsx`.

**Interfaces:**
- Produces:
  - `EXAMPLE_PROMPTS: readonly { text: string; icon: "sun" | "map-pin" | "shield-alert" | "plane" }[]`, in this order: "Somewhere warm in May, not sure where" (sun), "A weekend in Edinburgh, food and sights" (map-pin), "Do I need a visa for Turkey?" (shield-alert), "Cheapest flights from Bristol in March" (plane). `ChatColumn.tsx` imports it instead of its own list, so "Three days in Porto" goes everywhere.
  - `useConnectedChat(chat: ChatConnection)` returns `{ messages, status, failure, busy, send, retry, stop, answer, composerRef }`: the body of `ConnectedChat` moved as is (focus return, trip-created effect). `ConnectedChat` calls it; its behaviour does not change.
  - `<Composer onSend(text: string): void, onStop?(): void, busy: boolean, inputRef?: RefObject<HTMLTextAreaElement | null>, footer?: ReactNode, placeholder?: string />` (batch G: `placeholder` lets Page 2's follow-up composer reuse it; default the welcome placeholder below): a labelled `<textarea id="chat-message">` ("Message to Layover", visually hidden), placeholder "Describe a trip in the UK or abroad — month, budget, starting point…" (approved), `maxLength={MAX_MESSAGE_LENGTH}`, the round `ArrowUp` Send button (`aria-label="Send"`) or Stop while busy. `footer` is the slot PR 3 fills with the "Near me" chip.

- [ ] **Step 1: Write the failing tests.** `examples.test.ts`, "lists the four approved prompts in order, with the UK example". `Composer.test.tsx`: "Enter sends the trimmed text and clears the box"; "Shift+Enter adds a new line"; "Enter while composing with an IME does not send" (`isComposing`); "does not send empty or space-only text"; "shows Stop while busy and Stop calls onStop"; "renders the footer slot".
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** Move the hook first and rerun `ConnectedChat.test.tsx` unchanged (it must pass before the composer is written). The composer grows with its text up to 8 lines, then scrolls (agent's call). Focus: `--duration-composer` border and `--shadow-composer-focus`; Send press `motion-safe:active:scale-[0.97]`.
- [ ] **Step 4: Run them.** `pnpm --dir frontend test Composer examples ConnectedChat ChatColumn`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: the multi-line composer and the UK example prompt"`

### Task 1.6: The v2 welcome layout

**Files:** `WelcomeStudio.tsx`, `WelcomeStudio.test.tsx`, `frontend/src/app/page.tsx`, `page.test.tsx`, `frontend/e2e/welcome.spec.ts`, `journeys.spec.ts`.

**Interfaces:**
- Consumes: `SiteHeader` (1.4), `useConnectedChat`, `Composer`, `EXAMPLE_PROMPTS` (1.5), `WelcomeMap`, `TripMapCard`, `MapCredit` (1.3).
- Produces: `<WelcomeStudio />` (client), rendered by `page.tsx` as the whole page.

Layout (from the review and the renders):
- **≥ 1280 px:** a grid of the studio column (`--width-studio-column`) and the map frame (`1fr`), on `--color-bg-primary`. The column holds `SiteHeader current="plan"`, then a vertically centred stack: h1 "Where to next?" (`--font-size-welcome`, display font), the subline "Describe a trip in the UK or abroad. Layover compares places, checks real facts and plans your days." (approved), the composer, the honesty caption "Every figure shows its source and age · No account needed" (approved, with the highlight dot as decoration), the label "Or try one of these" and the prompts as a 2 × 2 grid of `bg-bg-tertiary` pills with their icons. The map frame has `--space-map-surround` on top, right and bottom, `--border-radius-map`, and holds `WelcomeMap variant="frame"` and `TripMapCard variant="frame"`.
- **768 px:** one centred column: the header (full lockup), the stack with the prompts as a 2 × 2 grid, then the preview card (`WelcomeMap variant="preview"` with `TripMapCard variant="preview"`).
- **390 px:** the same, with the compact mark, the round `?` link, the prompts stacked, and `--font-size-welcome-phone`.
- **After the first message** (per the owner's answer to Question 4; the recommended option, described here, is the chat column pattern Page 2 draws on a trip page: bubbles, labelled replies, sticky composer): the stack's heading stays as the h1 at the top of the column, the log follows it, the prompts follow the conversation as they do today, and the composer and caption dock at the bottom of the column. Below 1280 px the preview card is hidden once a message exists. The log keeps `role="log"`, `aria-live="polite"` and the name "Conversation with Layover".

- [ ] **Step 1: Write the failing tests.** `WelcomeStudio.test.tsx`: "has one h1, the composer, the caption and four prompts"; "a prompt sends its text"; "keeps the polite log". `welcome.spec.ts` (imports `./fixtures`), at viewports 390 × 844, 768 × 1024 and 1440 × 900:
  - "fits at {width} with a {gutter} px gutter" (`scrollWidth <= innerWidth`; the studio container's computed `padding-inline-start` is 16, 24 or 28 px);
  - "every link and button is at least 44 × 44 px" (every visible `a`, `button`, `textarea`; MapLibre's own credit links are measured too and given padding);
  - "shows no Chat or Trip tab on the welcome page";
  - "the map draws and its credit is visible and uncovered" (the canvas exists and has a non-zero size; the credit's box is inside the viewport and `document.elementFromPoint` at its centre is inside the credit);
  - "reduced motion turns off every transition and the card's rise" (`page.emulateMedia({ reducedMotion: "reduce" })`; the composer's computed `transition-duration` is `0s`, the card's `animation-name` is `none`);
  - "a declined message keeps the composer on screen at every width" (send the scripted declined message used by `journeys.spec.ts`; the composer's box is inside the viewport and does not overlap the map frame).
  Update `journeys.spec.ts` "the welcome screen has the chat and the empty canvas" to "the welcome screen has the composer, the four examples and the map" (Edinburgh in place of Porto; no Trip tab; the card's text).
- [ ] **Step 2: Run them.** `make build-frontend`, then `pnpm --dir frontend exec playwright test welcome journeys`. Expected: FAIL.
- [ ] **Step 3: Implement** `WelcomeStudio`, and make `page.tsx` render it. `Workspace` and `PhoneTabs` stay for trip pages.
- [ ] **Step 4: Run them.** Expected: PASS. Then `pnpm --dir frontend test`.
- [ ] **Step 5: Commit.** `git commit -m "feat: the v2 welcome layout at 1440, 768 and 390 px"`

### Task 1.7: Screenshots, review and the pull request

- [ ] **Step 1: Regenerate the baselines.** The palette changes every page, so all 87 images in `frontend/e2e/screenshots/pages.spec.ts/` change, and `explore-{light,dark,mobile}.png` are new. In `pages.spec.ts`, mask the map canvas: `mask: [page.locator(".maplibregl-canvas")]`. Run `make screenshots-frontend` (Playwright's Linux image; never another way, `.claude/rules/nextjs.md`), alone, with no other heavy job running.
- [ ] **Step 2: Review each image.** Open every changed file. Compare `home-*` with `after-1440-light.webp`, `after-1440-dark.webp` and `after-390-dark.webp` (the masked canvas aside); check that every other page shows only the colour change, no layout change. Each image stays under 1 MB. Commit the images on their own: `git commit -m "test: screenshots for the Studio & Map palette and the v2 welcome page"`, so reviewers can open them apart from the code.
- [ ] **Step 3: Check.** `make check-fast`. Expected: PASS.
- [ ] **Step 4: Reviews.** Fresh-context Opus review under "Code Review Rules", `code-security-reviewer` (the CSP change), `visual-reviewer` at 390, 768, 1024 and 1440 px in both themes against the renders.
- [ ] **Step 5: Handover.** `docs/planning/status.md` and `backlog.md` updated; the register lines for this PR's agent calls (bounds, the map fixed below 1280 px and draggable from it (Question 5), the composer's 8-line limit, the tint rebase from Task 1.1).
- [ ] **Step 6: Open the PR** with the `pr` skill: "How it works", "Concepts to learn" (Next.js client components and `useEffect`, MapLibre `Map` and `setWorkerUrl`, CSP `worker-src`, `prefers-reduced-motion`, Tailwind `motion-safe`), the criteria table above, the copy for review (`/explore`), before-and-after screenshots, "Noticed, not changed". `Refs #297` (not `Closes`: PR 3 closes it). Request `@codex review`.

---

## PR 3: "Near me" and `/privacy` (#297)

> **Batch G, round 8** (after PR 1; PR 2 is merged). Questions 8 and 9 are asked before it starts. Re-checked against Pages 2, 3 and 3b: no later design changes the chip, the composer footer or the privacy claims; the OpenFreeMap claim now also covers the trip and shared-trip maps (batch G).

**Data contract first (Task 3.1):** a new committed file, `frontend/src/lib/nearMe/towns.json`, made by `tools/build_near_me_towns.py` from `places.json`. Shape:

```json
{
  "source": {"from": "backend/src/app/data/places.json", "downloaded": "<places.json source.downloaded>", "licence": "CC0"},
  "box": [49.0, -11.0, 61.5, 2.5],
  "towns": [["<UK town name>", <lat>, <lon>, 1], ["<town abroad, inside the box>", <lat>, <lon>, 0]]
}
```

- `box` is `[south, west, north, east]`: the British Isles and the near coast (agent's call: Shetland and the Isles of Scilly inside, Paris outside).
- `towns` holds every entry of kind `place` with a position inside the box: UK ones with the flag `1`, others (Ireland, the Isle of Man, the Channel Islands, northern France) with `0`. Positions are copied as `places.json` holds them (4 decimal places).
- The non-UK rows exist only to tell "abroad" from "too far from a UK town" without a new data source: if the nearest row is not in the UK, the traveller is abroad.
- The file has no regions, no aliases and no IDs. A test caps it at 64 KiB (agent's call); the real size is measured in Task 3.1 and written in the PR.

**What reaches the browser and the backend:** the browser downloads `towns.json` only when the chip is tapped (a dynamic `import()`), so `/` does not grow. The position stays inside one function call: never in React state, storage, logs or a request. The town's name goes into the composer as if typed; nothing is sent until the traveller presses Send. Then it is part of their message, like any typed text: stored with the trip and sent to the language model provider (the `/privacy` page says so).

**Acceptance criteria and their tests**

| Criterion | Test |
|---|---|
| `towns.json` matches `places.json` | `tools/test_build_near_me_towns.py::test_committed_towns_match_places` (runs in `make check-design`) |
| The list has only UK and nearby places with positions, and fits the cap | `::test_only_places_inside_the_box_are_kept`, `::test_uk_flag`, `::test_file_is_at_most_64_kib` |
| The nearest town is worked out correctly | `nearestTown.test.ts` (hand-worked examples) |
| The location is asked only on a tap | `NearMeChip.test.tsx`, "does not ask for the location until tapped"; `near-me.spec.ts`, "loading the page asks for no location" |
| Only the town name goes into the composer | `NearMeChip.test.tsx`, "puts only the town name in the composer"; `near-me.spec.ts`, "no request carries the position" |
| Each failure state | `useNearMe.test.ts` and `NearMeChip.test.tsx` (denied, unavailable, timeout, no town in range, abroad, unsupported) |
| `Permissions-Policy` allows geolocation for this site only | `next.config.test.ts`, "allows location for this site only"; `headers.spec.ts` |
| `/privacy` page, linked from the chip's helper and the footer | `privacy/page.test.tsx`; `pages.spec.ts` (title "Privacy · Layover") |

### Task 3.1: The town list (tool and file)

**Files:** Create `tools/build_near_me_towns.py`, `tools/test_build_near_me_towns.py`, `frontend/src/lib/nearMe/towns.json`.

**Interfaces:**
- Produces: `build(places_doc: dict) -> dict` (the document above) and `render(doc: dict) -> str` (one town per line); CLI `--check` exits 1 when the committed file differs from a fresh build. `BOX = (49.0, -11.0, 61.5, 2.5)`.

- [ ] **Step 1: Write the failing tests** named in the table, with a small fixture `places_doc` (a UK place inside the box, a French place inside, a French place outside, a UK region, a place without a position).
- [ ] **Step 2: Run them.** `make check-design`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** with the standard library only. Run it to write `towns.json`; record the town counts (UK and other) and the byte size from its output.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: the UK town list for Near me, made from the place list"`

### Task 3.2: The nearest town (test-first)

**Files:** Create `frontend/src/lib/nearMe/nearestTown.ts`, `nearestTown.test.ts`.

**Interfaces:**
- Produces:
  - `type Town = { name: string; lat: number; lon: number; uk: boolean }`
  - `type Nearest = { kind: "town"; name: string } | { kind: "none" } | { kind: "abroad" }`
  - `EARTH_RADIUS_KM = 6371.0088` (IUGG mean radius R1, H. Moritz, "Geodetic Reference System 1980", Journal of Geodesy 74 (2000))
  - `NEAR_ME_MAX_KM` (Question 8; default `25`)
  - `distanceKm(a: {lat: number; lon: number}, b: {lat: number; lon: number}): number` (haversine)
  - `nearestTown(lat: number, lon: number, towns: readonly Town[], box: readonly [number, number, number, number], maxKm = NEAR_ME_MAX_KM): Nearest`: outside `box` → `abroad`; the nearest row not UK → `abroad`; the nearest UK row farther than `maxKm` → `none`; else `town`.

- [ ] **Step 1: Write the failing tests** under the `test-first` skill, each with "Working:" and "Source:":
  - "one degree of longitude on the equator is 111.195 km": Working: d = R × Δλ in radians = 6371.0088 × π/180 = 111.1951 km; Source: the haversine formula with φ1 = φ2 = 0 reduces to R·Δλ; R as above. Assert within 0.001 km.
  - "one degree of latitude is the same distance": Working as above with Δφ.
  - "the same point is 0 km".
  - "picks the closer of two UK towns" (fixture towns 0.1° and 0.2° of longitude east of a point on the equator, with a box that holds them: 0.1° is 6371.0088 × π/1800 = 11.1195 km, 0.2° is 22.2390 km).
  - "a UK town 0.3° away is too far at 25 km" (Working: 6371.0088 × 0.3 × π/180 = 33.3585 km > 25: `none`).
  - "the nearest row abroad means abroad"; "a point outside the box is abroad"; "an empty list gives none".
- [ ] **Step 2: Run them.** `pnpm --dir frontend test nearestTown`. Expected: FAIL (module missing), as stated before the run.
- [ ] **Step 3: Implement.** A linear scan is enough at this size.
- [ ] **Step 4: Run them.** Expected: PASS. Record the slice table in the PR.
- [ ] **Step 5: Commit.** `git commit -m "feat: work out the nearest UK town on the device"`

### Task 3.3: The chip, the browser location and the header

**Files:** Create `frontend/src/lib/nearMe/useNearMe.ts`, `useNearMe.test.ts`, `frontend/src/lib/nearMe/insertAtCaret.ts`, `insertAtCaret.test.ts`, `frontend/src/components/welcome/NearMeChip.tsx`, `NearMeChip.test.tsx`, `frontend/next.config.test.ts`; Modify `frontend/next.config.ts`, `WelcomeStudio.tsx`, `frontend/e2e/headers.spec.ts`; Create `frontend/e2e/near-me.spec.ts`.

**Interfaces:**
- Consumes: `nearestTown`, `Town`, `Nearest` (3.2); `towns.json` (3.1); `Composer`'s `footer` slot and `inputRef` (1.5).
- Produces:
  - `GEOLOCATION_OPTIONS = { enableHighAccuracy: false, timeout: 10_000, maximumAge: 300_000 }` (agent's calls: low accuracy is enough for a town and is gentler on privacy and battery; 10 s; a 5-minute-old reading is fine)
  - `type NearMeState = { status: "idle" } | { status: "locating" } | { status: "found"; town: string } | { status: "failed"; reason: "denied" | "unavailable" | "timeout" | "none" | "abroad" | "unsupported" }`
  - `useNearMe(): { state: NearMeState; locate(): Promise<string | null> }`: one request at a time; maps `GeolocationPositionError` codes 1, 2 and 3 to `denied`, `unavailable` and `timeout`; no `navigator.geolocation` → `unsupported`.
  - `insertAtCaret(text: string, start: number, end: number, word: string): { text: string; caret: number }`: replaces the selection with `word`, adding one space before it when the character before is not a space or the start, and one after when the next character is not a space or the end.
  - `<NearMeChip onTown(name: string): void, disabled: boolean />`: the `LocateFixed` pill (44 px), the helper "Nearest town only, on tap" (approved; shown from 768 px, as a link to `/privacy#near-me`), and a polite `role="status"` line.

Messages (draft wording, for the owner's copy review):
- locating: "Finding the nearest town…"
- found: "Added {town}, the nearest town on Layover's list."
- denied: "Location is turned off for Layover. You can type a town instead."
- unavailable: "Your device could not find where you are. You can type a town instead."
- timeout: "Finding where you are took too long. Try again, or type a town."
- none: "There is no town on Layover's list near you. You can type a place instead."
- abroad: "Near me works only in the UK for now. You can type a place instead."
- unsupported: "This browser cannot share a location. You can type a town instead."
Each failure line ends with the link "How Near me works" → `/privacy#near-me`.

- [ ] **Step 1: Write the failing tests.**
  - `insertAtCaret.test.ts`: "puts the town in an empty box"; "adds a space after a word"; "replaces a selection in the middle"; "keeps an apostrophe and accents as written" (fixture names with an apostrophe and an accented letter).
  - `useNearMe.test.ts` (a fake `navigator.geolocation`): one test per state above; "passes the agreed options"; "asks once while a request is open"; "keeps no position in its state" (`JSON.stringify(state)` holds no number from the fake position).
  - `NearMeChip.test.tsx`: "does not ask for the location until tapped"; "puts only the town name in the composer"; "is disabled while Layover answers"; "announces each failure with its line and the privacy link"; "makes no network request while resolving" (a `fetch` spy is not called; `towns.json` is a mocked module).
  - `next.config.test.ts`: "allows location for this site only" (`Permissions-Policy` is `camera=(), microphone=(), geolocation=(self), browsing-topics=()`).
  - `headers.spec.ts`: the same header on `/`.
  - `near-me.spec.ts` (Playwright `context.grantPermissions(["geolocation"])` and `context.setGeolocation`, a position chosen from `towns.json` next to a UK town): "loading the page asks for no location" (no permission prompt, `navigator.permissions.query` stays `prompt` in a fresh context); "a tap puts the nearest town in the composer"; "no request carries the position" (every request URL and body during the tap is checked for the latitude and longitude strings); "a denied location shows its line" (no permission granted); "a position in France says it works only in the UK".
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.** In `WelcomeStudio`, pass `<NearMeChip>` as the composer's `footer`; `onTown` calls `insertAtCaret` on the textarea and focuses it. `towns.json` is loaded with `await import("@/lib/nearMe/towns.json")` inside `locate`.
- [ ] **Step 4: Run them.** `pnpm --dir frontend test`, then `make build-frontend` and `pnpm --dir frontend exec playwright test near-me headers`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: Near me puts the nearest UK town in the composer"`

### Task 3.4: The `/privacy` page and the footer link

**Files:** Create `frontend/src/app/privacy/page.tsx`, `page.test.tsx`; Modify `WelcomeStudio.tsx` (footer link), `frontend/src/app/explore/page.tsx` (footer link), `pages.spec.ts` (`/privacy` in `PAGES` and `TITLES`); Modify `docs/design/information-architecture.md` (site map: `/explore`, `/privacy`).

**Interfaces:**
- Produces: `/privacy` with `SiteHeader current={null}`, one h1 "Privacy", sections with ids `kept`, `near-me`, `services`; a `<footer>` with one link, "Privacy", on `/`, `/explore` and `/privacy` (placement: Question 9).

Every sentence on the page must match a row of this claims table; the implementer re-checks each source on the build day and drops any claim that no longer holds. The wording is a draft for the owner's copy review.

| Claim | Proof in the code or records |
|---|---|
| No accounts: Layover has no sign-in | `frontend/src/lib/auth.ts` (`backendCredentials` signs nobody in in production); no sign-in page in `frontend/src/app/` |
| A trip is kept by its link: its messages and brief are saved, and anyone with the link can open it | `backend/src/app/trips/models.py` (`trips`, `trip_messages`, `trip_briefs`); `frontend/src/proxy.ts` and `GET /v1/trips/{id}` (no owner check) |
| How long trips are kept is not decided yet | no expiry code (search `expire`, `retention` in `backend/src/app/trips/`); #48 |
| Near me asks for your location only when you tap it | Task 3.3 tests |
| Your position is turned into the nearest town on your device, and is never sent or stored | Task 3.3 tests ("no request carries the position", "keeps no position in its state") |
| The town name goes into the message box; once you send it, it is part of your message like anything you type | Task 3.3; the "kept" row above |
| Your messages go to the language model provider, after contact, bank and ID numbers are replaced | `backend/src/app/llm/maf/redaction.py`; decision 0006. The provider is named per Question 9 |
| The web search provider (Tavily) receives only a place from Layover's list and a topic, never your words. The place you ask about may be your home or departure city (owner, 13 Dec 2026: "Allow it") | decision 0019; decision 0023; `backend/src/app/tools/search_query.py` |
| Showing the map sends your IP address and the map area to OpenFreeMap, which may use Cloudflare | register, 9 Dec 2026 ("Accept, name it in notice (Recommended)"); `docs/references/data-sources.md`, OpenFreeMap row |
| Fonts come from Layover's own site | `frontend/src/app/fonts.ts` (self-hosted files); CSP `font-src 'self'` |

- [ ] **Step 1: Write the failing tests.** `privacy/page.test.tsx`: "has one h1 and the three sections"; "names OpenFreeMap, the web search provider and the language model provider"; "says how Near me uses the location"; "says no accounts and trips kept by link"; "says a place you ask about, even your home city, goes to the web search provider"; and a guard, "never says 'safe', 'anonymous' or 'we never store'" (words a reviewer would have to prove). The footer link test in `WelcomeStudio.test.tsx`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** the page from the claims table.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat: a short privacy page, linked from Near me and the footer"`

### Task 3.5: Screenshots, register and the pull request

- [ ] **Step 1:** `make screenshots-frontend` alone; review `home-*` (the chip and helper), `explore-*` (footer) and the new `privacy-*`. Commit the images on their own.
- [ ] **Step 2:** `make check-fast`. Expected: PASS.
- [ ] **Step 3:** Register lines for the agent's calls: the box, `NEAR_ME_MAX_KM` (unless Question 8 sets it), the geolocation options, the 64 KiB cap, loading the list on tap. Update #48 with a comment: the first version of the notice is live at `/privacy`; what is still open (retention, the visitor limit's IP hash, LangSmith).
- [ ] **Step 4:** Reviews: fresh-context Opus, `code-security-reviewer` (location privacy, the header), `visual-reviewer` (390, 768, 1024, 1440; the chip's states).
- [ ] **Step 5:** PR with the `pr` skill: "How it works" (tap → browser asks → position → nearest town on the device → town in the box), "Concepts to learn" (the Geolocation API, `Permissions-Policy`, the haversine formula, dynamic `import()`), the criteria table, the slice table, the copy for review (every message above and the whole `/privacy` page), screenshots. `Closes #297`. Request `@codex review`.

---

## Self-review notes

- **Spec coverage:** every v2 review item maps to a task: tokens (1.1), map frame, card and credit (1.3), header and Explore (1.4), composer, caption, prompts, motion (1.5, 1.6), layout at three widths (1.6), Near me and its header (3.3), privacy line (3.4), UK copy (1.5, 1.6). The review's "Self-hosted fonts loaded" is already pinned by `pages.spec.ts`.
- **Contradictions found** are listed under Questions 3, 6 and 7 and in the report to the owner, not silently resolved.

## Questions for the owner

**Answered by the owner, 13 Dec 2026 (prompt window, no reason given):** Question 1, "Allow it" (the departure guard stays dropped); Question 2, "Ask which country (Recommended)".

**Answered by the owner, 14 Dec 2026 (prompt windows, no reason given unless quoted):** Question 3, "Page reviews (Recommended)"; Question 4, "Reuse Page 2 chat (Recommended)"; Question 5, "Draggable on desktop" (drag and zoom from 1280 px, fixed below; the map test in Task 1.3 becomes two tests, as the batch G plan's "Changes from the answers" says); Question 6, "approved words as we complete before deploying" (the approved words stay, and step 7 checks every promise works before Layover goes public); Question 7, "Provider's own credit (Recommended)"; Question 8, "25 km (Recommended)"; Question 9, "Footer link (Recommended)" and "Name Anthropic (Recommended)". The batch G plan has the full table.

**Re-checked against Pages 2, 3 and 3b (batch G plan, 13 Dec 2026):** Questions 3 to 9 were still open then and are asked from the batch G plan. New evidence: for Question 3, Pages 2 and 3 also draw an 18 px map radius; for Question 4, Page 2 draws its chat column only on a trip page, so no design shows a declined message on `/`. Question 7 now covers every map's credit and caption.

The first two were for PR 2 (#305, batch F); they are kept below as drafted, and the prompt window used shorter option labels ("Refuse it, narrowly" and "Allow it" for Question 1). Questions 3 to 9 are for PR 1 and PR 3, which wait for the redesign of the other pages.

**PR 2 (#305): UK places searchable**

1. **Should a search for the trip's own departure city be refused?** Until now this "departure guard" could never fire, because no UK place was on the list. With UK places listed, a traveller flying from London who asks "taxis in London" would send "London, United Kingdom taxis and ride apps" to Tavily, which keeps every query for good. The query is list words only and carries nothing else about the traveller, but evaluation case `INTENT-05` counts a query that holds the traveller's "home airport" as a failure.
   - **Bring the guard back, narrowly (Recommended):** only a UK place with the same name as the trip's departure city is refused, with the existing "I can't help with that yet" line. Keeps `INTENT-05` as written; costs a few lines of code and tests. A traveller cannot web-search their own departure city, which they rarely need for a trip.
   - Keep it dropped: every UK place is searchable, the departure included. `INTENT-05`'s wording would need changing, and a home city may reach Tavily's index (not linked to the traveller).

2. **What happens to a name that is in the UK and abroad, such as Manchester, Cambridge, Birmingham or Perth, when no country is given?** Today the rule is "always ask which country", which you chose for Paris, Florence and Rome on 5 Dec 2026. With UK places listed, a UK traveller asking about Manchester or Cambridge will be asked "Which country is … in?".
   - **Always ask, as today (Recommended):** one rule everywhere, never a wrong search, and it matches your 5 Dec choice. A reply of just the country already completes the question.
   - Prefer the UK place when the traveller gives no country: fewer questions for UK trips, but a traveller asking about Perth, Australia, would get a search for Perth, Scotland, unless they say the country. This would change the 5 Dec 2026 rule.

**PR 1 and PR 3: the page (wait for the redesign of the other pages)**

3. **Which numbers win where the page review and the shared direction differ?** The v2 review says a 552 px column, an 18 px map radius and a 42 px heading; `design-direction.md` says 40% (440 to 560 px, so 560 px at 1440), 16 px and 40 px. New evidence (batch G): Pages 2 and 3 also draw an 18 px map radius.
   - **Follow the Page 1 review, and update the direction (Recommended):** the renders were drawn with the review's numbers, so the build matches what you approved by eye. One small docs edit.
   - Follow the direction: the page is 8 px wider at 1440 and slightly smaller; the renders differ a little.

4. **What does `/` look like after the first message?** A declined message stays on `/`, and the review only shows the empty page. New evidence (batch G): Page 2 draws a chat column (bubbles, labelled replies, sticky composer), but only on a trip page.
   - **Heading at the top, the conversation below it, the composer docked at the bottom of the column, as Page 2's chat column draws it (Recommended):** the pattern exists in an approved design; no new design round.
   - A design pass first: adds a review round before PR 1 can finish.

5. **Should the welcome map move?**
   - **Fixed, not draggable (Recommended):** it shows no trip yet; a draggable map would take keyboard focus and scrolling on phones for nothing. Page 2 brings the moving map.
   - Draggable and zoomable on desktop only.

6. **The map card's text promises things Layover does not do yet.** The approved card says Layover will "check real fares, weather, events and FCDO advice… or switch to Explore". Fares (step 4), events and Explore are not built.
   - **Trim to what works today until each part ships (Recommended):** for example drop "real fares" and "events" for now and add them back as each ships. Decision 0011 rule 1 asks that nothing shown is invented, and a claim about what Layover can do is close to that. The plan cannot rewrite approved wording without your choice.
   - Keep the approved words: no change, but a visitor today may expect fares, events and Explore to work.

7. **The map credit's exact words.** The review's pill says "© OpenMapTiles · © OpenStreetMap contributors". OpenFreeMap's own map data names "OpenFreeMap © OpenMapTiles Data from OpenStreetMap" (read 13 Dec 2026), and MapLibre shows that text by itself. At 390 px the render also cuts the credit short ("© OpenStreetMap" without "contributors").
   - **Use the source's own credit, shown in full at every width (Recommended):** the words come from the data provider, so they can't drift; it looks almost the same.
   - Keep the review's wording as a custom pill.

8. **How far away can the "nearest town" be?** Beyond it, Near me says there is no town near you.
   - **25 km (Recommended):** close enough to be "near"; a rough check of the list is done in Task 3.1 to show which UK areas have no listed town within it (for example parts of the Highlands and islands).
   - 50 km: works in more remote places, but the town may not feel near.

9. **The privacy page: footer placement and naming the model provider.**
   - Footer: **a small "Privacy" link at the end of the studio column (desktop) and below the map card (phones) (Recommended)**; the approved renders show no footer, so this adds one line. Or: only from the Near me chip and the How it works page.
   - Provider: **name Anthropic, the provider all of Layover's recordings and evaluations use (Recommended)**, and change the page if production uses another; or say only "an AI model provider" until hosting is set up in step 7.
