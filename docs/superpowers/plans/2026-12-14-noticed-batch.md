# Noticed batch (batch H): implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan ticket by ticket. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md)): build one issue per fresh subagent, in its own worktree and branch, follow "How work flows" in `AGENTS.md`, and use the "Order" section below.

Planned on 14 Dec 2026 from `main` at `11bb783`. Each ticket was checked against that commit. Wikidata was read on 14 Dec 2026 through the free query service (no key, no spend).

**Goal:** clear eight `noticed` issues: #307 `[158]`, #308 `[159]`, #309 `[160]`, #317 `[162]`, #320 `[163]`, #329 `[167]`, #330 `[168]` and #339 `[172]`. None is already fixed on `main`; each cause below was reproduced.

**Owner's answers (14 Dec 2026):** all four answered; see "Questions for the owner". Every ticket can build in batch H's order ([2026-12-14-batch-h.md](2026-12-14-batch-h.md)); #317 waits at merge for the owner's VoiceOver check.

**Architecture:** tools and data (#307, #308, #309), backend tests (#330), one website change (#317), build files (#339) and a CI list (#329). No new dependency, no model call, no paid service. #309 needs one full place refresh (Wikidata, free, about 17 minutes).

## Global Constraints

- Every ticket follows `AGENTS.md`: one issue per branch (`type/short-description`), test first, `make check-fast` before every push (CI runs `make check`), a fresh-context pre-push review, then a PR with `@codex review`. Squash-merge only under "When merging", one merge at a time, never `gh pr merge --auto`.
- Move the issue's board card at each step. Each PR updates `docs/planning/status.md` and `docs/planning/backlog.md` (#339's row `172` was added by the batch H planning PR), and uses `.github/pull_request_template.md`. Every PR lists "Noticed, not changed", each item also opened as a `noticed` issue.
- No new dependency, no model call, no spending, no secrets. British English. No attribution lines in commits or PRs.
- Live services stay out of the merge check. The place refresh (#309) runs by hand; the merge check reads only committed files.
- Expected values in tests are worked by hand and cite their source and the date read. Never weaken or skip an assertion to make a test pass (#330 sets limits from measurements, never just raises them).
- Template changes are PRs only: agents open them in `house-template-base` or `house-template-fastapi` and never merge there (register, 9 Dec 2026). The copier update into Layover stays owner-only.
- No ticket touches an owner-only area (`LICENSE`, rulesets, repository settings, CI permissions, `.claude/settings.json`, `.claude/hooks/`, the merge rules). `.github/template-owned/fastapi.txt` is not owner-only (register, 9 Dec 2026: `.github/` is owner-only only for permissions, rulesets or merge rules).
- Stop and ask the owner for: an undecided product choice, a dependency not approved, work well beyond the issue, three failed attempts at one problem, a plan that proves wrong, a finding you dispute, or a site the network proxy refuses.

## Review Focus

1. **The dissolved-country rule must not drop real towns** (#309). The rule drops a *path* through a dissolved country, never a place with its own end date: that blunter rule would drop 232 listed places, including Biên Hòa and Cherbourg. Test: `test_places.py::test_a_place_reached_only_through_a_dissolved_country_is_not_listed` and the drift report.
2. **An extra alias never beats a place's own name** (#308, if the owner picks the alias list). Test: `test_refresh_places.py::test_an_extra_alias_never_replaces_a_name`.
3. **A lock test that no longer times anything still catches a leaked lock** (#330). Test: `test_chat_run.py::test_a_leaked_lock_makes_the_retry_busy` fails if the release is removed.

---

## Order

| Round | Lane A | Lane B |
|---|---|---|
| 1 | #309 dissolved countries, with the place refresh (and #320) | #329 the template-owned list |
| 2 | #307 the currency refresh reads the UK like any country | #330 wall-clock limits |
| 3 | #308 extra aliases (after #309's merge) | #339 Make 3.81 |
| 4 | #317 the double announcement (the owner's VoiceOver check before merge) | — |

**File checks per round** (no two tickets in one round share a file; `status.md`, `backlog.md` and the register don't count):
- R1: #309 touches `tools/refresh_places.py`, `tools/test_refresh_places.py`, `backend/src/app/data/places.json`, `backend/tests/data/test_places.py`, a new drift report and `backend/src/app/main.py` (#320). #329 touches `.github/template-owned/fastapi.txt` and an upstream PR. No overlap.
- R2: #307 touches `tools/refresh_country_currencies.py`, `tools/test_refresh_country_currencies.py` and `backend/tests/sources/test_currency.py`. #330 touches `backend/tests/test_recorded.py`, `tests/api/test_chat_run.py`, `tests/test_db.py`, `tests/test_llm_maf_tracing.py`, `tests/evals/test_runner.py` and `tools/test_check_boards.py`. No overlap.
- R3: #308 touches `refresh_places.py`, its tests, `places.json`, a new alias file, `test_search_query.py` and `data-sources.md`. #339 touches a new `mk/make-381.mk`, a new `tools/test_project_make_shell.py` and an upstream PR. No overlap.

**Shared files, so these never build at once:** #308 and #309 (`refresh_places.py`, `test_refresh_places.py`, `places.json`). #308 goes second so its aliases are applied to the refreshed list without a second download. #307's `test_currency.py::test_every_country_in_the_place_list_is_in_the_file` reads `places.json`, so #307 merges `main` after #309 and reruns.

**Grouping:** one issue per PR, except #320. It is a one-line code comment about `places.json`'s size, which #309's refresh changes again, so it rides in #309's PR, with a comment on #309 extending its scope (`AGENTS.md`, "Keeping agent cost down", allows grouping small documentation changes). If the owner prefers, it is its own PR in round 1, lane B.

---

## H1. #309 `[160]`: places listed under a country that no longer exists

**Goal:** a place is listed under a country only when Wikidata reaches it through a country that still exists.

**Cause (checked on `11bb783`):** the settlement and island queries find the country with `?item wdt:P17/wdt:P17? ?country` (`_ITEM_COUNTRY`, `tools/refresh_places.py` line 131). The optional second hop goes through any item's own country, including one that has ended. Kowloon Walled City (Q1022918) has P17 = British Hong Kong (Q1054923), whose P17 is the United Kingdom. British Hong Kong has a dissolution date (P576). The issue's suggested rule (a country statement with an end date, P582) would not catch it: the statement has no end date.

**The bug is wider than one entry.** On 14 Dec 2026, 10 listed entries are reached only through a dissolved country: Kowloon Walled City (UK), Frankfurt (France), Tripoli (Italy), Sfax (France), Estepona (Morocco), Pontianak and Serang (Netherlands), Senftenberg (Poland), Babylon (Iran) and Greater Kushtia District (Pakistan). Each is also listed under its real country, so "Frankfurt" asks "which country?" today (reproduced with `build_query`).

**Approach (agent's calls; the build PR adds their register line):**
- `_ITEM_COUNTRY` becomes `{ ?item wdt:P17 ?country } UNION { ?item wdt:P17 ?mid . ?mid wdt:P17 ?country . FILTER NOT EXISTS { ?mid wdt:P576 [] } }`. `_TERRITORY_COUNTRY` keeps its P131 branch and uses the same P17 part.
- No filter on the place's own P576. Measured on 14 Dec 2026: 232 listed places have one, mostly merged municipalities such as Biên Hòa, Cherbourg and Quảng Ngãi, which travellers still name. Kowloon Walled City goes anyway, through the path rule.
- No P582 rule: no listed case needs it. If one turns up, it gets its own issue.
- Then run the full refresh (`uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_places.py`, about 17 minutes, free). The drop guard applies. Write `docs/planning/places-refresh-2026-12-<dd>.md` in the style of the 13 Dec report: counts, size, entries gone and new, and the cause of each (this rule, or Wikidata changed since 13 Dec 2026).
- #320 rides along: `backend/src/app/main.py` line 66 says "(about 2 MB)". Reword it to "The place list (its size limit is checked in `tests/data/test_places.py`)", so no figure drifts.

**Files:** `tools/refresh_places.py`, `tools/test_refresh_places.py`, `backend/src/app/data/places.json`, `backend/tests/data/test_places.py`, `backend/tests/tools/test_search_query.py`, the new drift report, `backend/src/app/main.py`, `docs/references/data-sources.md` (Wikidata places row, one line). Not template-owned.

**Acceptance criteria and tests:**
- Both population queries skip a dissolved middle country: `tools/test_refresh_places.py::test_the_country_path_skips_a_dissolved_middle_country` (query text, for `build_queries()` and `build_territory_queries()`).
- The territory P131 branch stays: `::test_a_territory_query_also_finds_places_that_wikidata_puts_in_the_territory_by_location` passes unchanged.
- After the refresh, none of the 10 entries is under its dissolved-path country, and each is still under its real one (Frankfurt under Germany, Tripoli under Libya): `backend/tests/data/test_places.py::test_a_place_reached_only_through_a_dissolved_country_is_not_listed`. Working cites Q1022918 P17 Q1054923 and Q1054923 P576, read 14 Dec 2026. Kowloon Walled City may be absent altogether.
- Edge: a place reached directly and through a dissolved country keeps its direct listing (Debrecen, Hungary): `::test_a_place_with_a_current_country_keeps_it`.
- "Frankfurt" is searched as Frankfurt, Germany: `backend/tests/tools/test_search_query.py::test_frankfurt_is_only_in_germany`.
- `test_places_file_is_under_the_size_limit` passes.

- [ ] **Step 1:** write the query and data tests. Run `make check-design` and `uv --directory backend run pytest tests/data/test_places.py tests/tools/test_search_query.py -q`. Expected: FAIL.
- [ ] **Step 2:** change `_ITEM_COUNTRY` and `_TERRITORY_COUNTRY`. The query tests pass.
- [ ] **Step 3:** run the refresh. If the guard refuses, stop and report; never pass `--accept-drop` without the owner. Write the drift report. The data tests pass.
- [ ] **Step 4:** reword the `main.py` comment, run `make check-fast`, commit: `fix: a place reached through a dissolved country is not listed under it`.

**Live run:** one full refresh, Wikidata, free. **Size:** M.

---

## H2. #307 `[158]`: the currency refresh reads the UK like any country

**Goal:** `tools/refresh_country_currencies.py` takes the UK from `places.json`, like every country, and stops adding it by hand.

**Cause (checked on `11bb783`):** `countries()` ends with `found.setdefault(*UNITED_KINGDOM)` (line 110; the constant at lines 77 and 78). Since #305, `places.json` has the country entry Q145, so the line does nothing today. It can't double up (the result is a dict). But if the UK entry ever went missing, the tool would quietly keep GBP from a hand-typed row.

**Approach (agent's call):** remove `UNITED_KINGDOM` and the `setdefault`. If `places.json` has no Q145 country entry, the tool stops with an error and writes nothing: GBP is the traveller's home currency, so a missing UK is a broken list. No data refresh is needed: the set of countries, and so the recorded query, are unchanged.

**Files:** `tools/refresh_country_currencies.py` (docstring lines 9 and 10 too), `tools/test_refresh_country_currencies.py`, `backend/tests/sources/test_currency.py` (the docstring at line 49 says "places.json lists no UK place").

**Acceptance criteria and tests:**
- The UK comes from the place list: `tools/test_refresh_country_currencies.py::test_takes_country_entries_only` (replaces `test_takes_country_entries_and_adds_the_united_kingdom`; a document with Portugal and the UK gives both, one without the UK gives no Q145).
- A place list with no UK entry is refused, and no file is written: `::test_refuses_a_place_list_with_no_united_kingdom`.
- The real file lists the UK exactly once, as a country: `backend/tests/sources/test_currency.py::test_the_place_list_has_the_united_kingdom_once`.
- The UK still uses GBP: `::test_united_kingdom_uses_pounds` passes, its working now saying the UK comes from `places.json` (Q145, read 14 Dec 2026).
- `test_writes_source_and_date` still expects GBP for Q145, so its `places` document now lists the UK as a country entry.

- [ ] **Step 1:** write the tests. Run `make check-design`. Expected: FAIL.
- [ ] **Step 2:** remove the constant, add the refusal, fix the docstrings.
- [ ] **Step 3:** run `make check-design` and `uv --directory backend run pytest tests/sources/test_currency.py -q`. Expected: PASS.
- [ ] **Step 4:** `make check-fast`, commit: `fix: the currency refresh reads the UK from the place list`.

**Spend:** none. **Size:** S.

---

## H3. #308 `[159]`: common names that search the wrong place

**Goal:** "City of London", "Westminster", "Newcastle" and "US" search what a UK traveller means, or nothing, never a wrong place.

**Checked on 14 Dec 2026 (`build_query` on `main`, and Wikidata):**
- "City of London" finds London, Canada (Q92561): its Wikidata aliases include "City of London". The City of London (Q23311) has 8,583 people, under the 15,000 floor, so it is not listed.
- "Westminster" finds Westminster, United States (Q948129). The City of Westminster (Q179351) is listed, with no aliases.
- "Newcastle" asks which country among Newcastle (Australia), Newcastle Local Municipality (South Africa) and Neuchâtel (Switzerland, alias "Newcastle"). Newcastle upon Tyne (Q1425428) has no English "Newcastle" alias, so "Newcastle, UK" finds nothing. **Corrected 14 Dec 2026, review of #308:** Wikidata does have "Newcastle" on Q1425428, but as a multi-language (`mul`) alias (a bot moved it from English on 16 Nov 2025); our query read only English aliases.
- "US" finds nothing. Q30 has English aliases "U.S.", "the US" and "USA", but not "US". "U.S." folds to "u s", which "US" ("us") does not match (register, 8 Dec 2026). **Corrected 14 Dec 2026, review of #308:** Wikidata has "US" on Q30 as a `mul` alias (moved from English on 27 Sep 2026); likewise "Westminster" on Q179351 is a `mul` alias. So the fix is to read `mul` aliases (owner, 14 Dec 2026: "Read multi-language names (Recommended)"), and the list keeps one row, "City of London" to Q84. *(Corrected again 14 Dec 2026: the first `mul` refresh made 128 new "which country?" clashes, 92 of them two-letter codes, so the refresh reads `mul` aliases only at 3 letters or more, and "US" is a second row; owner: "Skip 2-letter, keep US by hand (Recommended)".)*

**Why it needs the owner:** the register line of 5 Dec 2026 says "no alias is added by hand (#202). Default: Wikidata's", and the tool's docstring says it never types a place. Question 1 below.

**Plan if the owner picks the recorded alias list (Recommended):**
- **Data contract:** a new file `tools/data/place-aliases.json`: `{"source": {...}, "add": [{"wikidata": "Q1425428", "alias": "Newcastle", "reason": "...", "issue": 308, "added": "2026-12-14"}], "remove": [{"wikidata": "Q92561", "alias": "City of London", "reason": "...", ...}]}`. Each row gives the Wikidata ID and a reason; no row adds a place, a name, a country or a position.
- Rows *(corrected 14 Dec 2026, review of #308: only the last one is a row now; the other three are `mul` aliases the refresh reads)*: add "Newcastle" (Q1425428), "Westminster" (Q179351), "US" (Q30), and "City of London" to London (Q84), shown as "London, United Kingdom". Adding "City of London" to a UK entry drops Canada's alias through the 0023 alias rule; so does "Newcastle" for Neuchâtel and the South African municipality. Then "Westminster" and "Newcastle" ask which country (UK or abroad, decision 0023 point 2), and "Newcastle, UK" finds Newcastle upon Tyne.
- The tool applies the file after Wikidata's aliases and before the generic-word, short-alias and UK rules, in a full refresh and in `--reapply-alias-rules` (no download). A row whose ID is not in the list stops the tool.
- A new register line replaces the 5 Dec 2026 line (marked "amended"), with the owner's answer.

**Files:** `tools/refresh_places.py`, `tools/test_refresh_places.py`, `tools/data/place-aliases.json`, `backend/src/app/data/places.json` (a full refresh on 14 Dec 2026 after the `mul` change, owner-approved live run), `backend/tests/tools/test_search_query.py`, `docs/references/data-sources.md`, the register.

**Acceptance criteria and tests:**
- An added alias is applied, and a removed one is gone: `tools/test_refresh_places.py::test_extra_aliases_are_added_and_removed`.
- An extra alias never replaces a name and never adds an entry: `::test_an_extra_alias_never_replaces_a_name` (Review Focus 2).
- A row for an ID not in the list stops the tool: `::test_an_alias_row_for_a_missing_place_is_refused`.
- Each row has an ID, a reason, an issue and a date: `::test_every_alias_row_has_its_reason_and_date`.
- "US" searches the United States: `backend/tests/tools/test_search_query.py::test_us_means_the_united_states`.
- "Newcastle" asks which country, and "Newcastle, UK" searches Newcastle upon Tyne: `::test_newcastle_asks_and_newcastle_uk_finds_newcastle_upon_tyne`.
- "Westminster" asks which country, and "Westminster, England" searches the City of Westminster: `::test_westminster_asks_which_country`.
- "City of London" searches London, United Kingdom, never Canada: `::test_city_of_london_is_never_london_canada`.
- *(Added 14 Dec 2026, review of #308.)* A `mul` alias is read in its own column, and the query still reads English aliases as before: `tools/test_refresh_places.py::RecordedAliases::test_the_queries_read_mul_aliases_in_their_own_column`.
- *(Added.)* A two-letter `mul` alias is ignored, a three-letter one is kept, and a bracketed suffix is stripped before measuring ("UK (country)" is dropped): `::test_a_two_letter_mul_alias_is_ignored_and_a_three_letter_one_is_kept`.
- *(Added.)* A `mul` alias that repeats an English one is listed once: `::test_a_mul_alias_that_repeats_an_english_one_is_listed_once`.
- *(Added.)* Hand-added aliases go through the Latin-script, comma, length and generic-word rules: `::test_a_row_with_a_too_short_or_generic_alias_is_dropped_by_the_rules`.
- *(Added.)* The committed list equals the committed aliases reapplied, so the two stay in step: `::test_the_committed_list_equals_the_committed_aliases_reapplied`.
- *(Added.)* A UK alias removes the same alias abroad, and the reapply mode applies the list and that rule: `::test_a_uk_alias_removes_the_same_alias_abroad` and `::test_the_reapply_mode_applies_the_list_and_the_uk_rule`.
- *(Added.)* The known trade-off, "Newcastle" with South Africa finds no place (#358): `backend/tests/tools/test_search_query.py::test_newcastle_with_south_africa_finds_nothing_a_known_trade_off`.

**Live run:** none planned *(corrected 14 Dec 2026, review of #308: one full refresh, because reading `mul` aliases needs a download)*. **Size:** M.

---

## H4. #330 `[168]`: wall-clock limits in tests

**Goal:** no test can fail only because the machine was busy, and none gets weaker.

**Checked on `11bb783`.** Seven timed assertions; the issue lists five, and two more were found by searching (`tools/test_check_boards.py:724`, `backend/tests/evals/test_runner.py:1233`).

| Test | Times | Change (agent's call) |
|---|---|---|
| `tests/test_recorded.py:175` `test_a_long_value_with_no_at_sign_is_checked_quickly` (< 0.5 s; old code about 2 s) | work | thread CPU time (`time.thread_time`), as #271 did; limit kept |
| `tools/test_check_boards.py:724` `test_checks_finish_fast_on_pathological_input` (< 3 s; old code about 26 s) | work | thread CPU time; limit kept |
| `tests/api/test_chat_run.py:846` `a_retry_gets_in_at_once` (< 0.9 s, against a 1 s lock wait: a 0.1 s margin) | a wait | no clock: set `LOCK_WAIT_SECONDS` to 0. A free lock is taken on the first try (200); a leaked one gives the busy answer at once (409). The status code is the test |
| `tests/test_db.py:128` (< 5 s; a 0.5 s timeout against a 30 s hang) | a wait | wall clock is right. Measure under load; keep the limit unless the measurement says otherwise, and say why in a comment |
| `tests/test_db.py:144` (< 3 s; refused at once against a 10 s timeout) | a wait | as above |
| `tests/test_llm_maf_tracing.py:219` (< 2 s; a 0.5 s bound against a 30 s hang) | a wait | as above |
| `tests/evals/test_runner.py:1233` (< 2 s) | a wait | as above |

**Measuring:** run the seven tests 3 times while three busy loops run (`python -c "while True: pass"` ×3, at most 2 minutes, holding the heavy-check lock), as #271 did. Record each duration and `cpu.stat`'s `nr_throttled` in the PR. A limit changes only to a value from the measurement, still well below the failure value (30 s, 10 s or the old code's time), with a comment giving the measurement.

**Files:** the six test files above. `test_db.py` and `test_llm_maf_tracing.py` come from house-template-fastapi (they are not in its owned list yet; see #329): label the PR `template-candidate`, and open an upstream PR if either changes.

**Acceptance criteria and tests:**
- Waiting is not counted, and slow code still fails: `test_recorded.py::test_the_secret_scan_timing_ignores_waiting` (a scan that sleeps passes) and the existing test still fails against the old unbounded pattern (shown in the PR, not committed).
- A leaked lock makes the retry busy: `test_chat_run.py::test_a_leaked_lock_makes_the_retry_busy` (hold the lock, retry with `LOCK_WAIT_SECONDS = 0`, expect 409; Review Focus 3). The three `test_the_lock_is_free_after_*` tests pass with no time assertion.
- The board check: `tools/test_check_boards.py::test_checks_finish_fast_on_pathological_input` uses CPU time.
- The four wait tests: the PR's measurement table, and each kept or changed limit has a comment.

**Spend:** none. **Size:** M.

---

## H5. #329 `[167]`: the template-owned list misses the template's tests

**Goal:** a PR that changes a test file the FastAPI template ships gets CI's template-owned warning.

**Checked on `11bb783`:** `.github/template-owned/fastapi.txt` lists five test files. House-template-fastapi v0.11.1 (Layover's `_commit`) ships 93 files under `template/backend/tests/` apart from cassettes; 57 of them are in Layover, and only 5 are listed. The gap is wider than the redaction tests: it includes `test_db.py`, `test_llm_maf_tracing.py` (#330 changes both), `conftest.py`, `harness/maf.py` and `test_llm_core_redaction.py` (#271 changed it). The list is itself rendered from the template (`template/.github/template-owned/fastapi.txt.jinja`), whose header says "The product's own code in backend/src/app and backend/tests is the project's, except these files". So the scope is a template choice: question 3.

**Plan (Recommended answer):** an upstream PR in house-template-fastapi adds the test files the template ships to the `.jinja` list, behind the same `{% if %}` blocks as the files, with a test there that every shipped test file is listed. The same lines go into Layover's `fastapi.txt` now (the register's 29 Nov 2026 "fix here and upstream" pattern), so the next copier update merges cleanly. Label `template-candidate`.

**Files:** `.github/template-owned/fastapi.txt` (template-owned, not owner-only), the new `tools/data/template-fastapi-files.json` (the template's file list at Layover's `_commit` tag: `{ "template": "house-template-fastapi", "tag": "<_commit>", "captured": "<date>", "source": "<repository URL at the tag>", "files": ["backend/tests/...", ...] }`, written by hand from `gh api` at the tag and refreshed with each template update), `tools/test_check_template_owned.py`, and the upstream `.jinja`.

**Acceptance criteria and tests:**
- Every template-shipped test file in Layover is listed: `tools/test_check_template_owned.py::test_every_template_test_file_is_listed` (new file; it reads a committed list of the template's files at the `_commit` tag, recorded with its date, since CI can't reach the template).
- A PR that changes `backend/tests/test_db.py` gets the warning: `::test_a_template_test_file_gets_the_warning`.
- A Layover-only test (`backend/tests/test_recorded.py`) gets none: `::test_a_project_test_file_gets_no_warning`.

**Spend:** none. **Size:** S here, plus the upstream PR.

---

## H6. #339 `[172]`: Make 3.81 runs recipes without `-e` and `pipefail`

**Goal:** on GNU Make 3.81 and on Make 4, a recipe whose first command fails makes the target fail.

**Reproduced on 14 Dec 2026** (macOS `/usr/bin/make` 3.81, Homebrew `gmake` 4.4.1): with the Makefile's `SHELL := bash` and `.SHELLFLAGS := -eu -o pipefail -c`, `false; echo` passes on 3.81 and fails on 4.4.1; so do `false | true` and an unset variable. With `SHELL := bash -eu -o pipefail` set only when `MAKE_VERSION` is 3.81, all three fail on both, and quoting and loops still work.

**Can Layover fix it alone?** Partly. `Makefile` is owned by house-template-base, but it includes `mk/*.mk` after setting `SHELL`, and the last assignment wins. So a project-owned file can override `SHELL` on 3.81 only. The real fix is upstream: an agent opens a PR in house-template-base (the owner merges it), and a later copier update brings it in. Question 4: stopgap here too, or upstream only.

**Plan (Recommended answer):**
- New `mk/make-381.mk` (project-owned, like `mk/tools-python.mk`): `ifneq ($(filter 3.81,$(MAKE_VERSION)),)` then `SHELL := bash -eu -o pipefail`. A comment cites the GNU Make manual (`.SHELLFLAGS` "new in 3.82", and `SHELL`) and says to remove the file once the template update lands.
- Upstream PR in house-template-base: the same guard in the template's `Makefile`, with its own test. Label Layover's PR `template-candidate`, and link the upstream PR.
- On the owner's Mac, `make check-quick` may now stop on a recipe that failed silently before. The PR says so. The builder runs `/usr/bin/make check-quick` locally if the machine has 3.81, and fixes any recipe that fails, in this PR.

**Files:** `mk/make-381.mk`, `tools/test_project_make_shell.py`, `docs/planning/backlog.md` (updates row 172). Not owner-only.

**Acceptance criteria and tests:**
- A failing first command fails the target with the repository's Makefile, on the Make in use: `tools/test_project_make_shell.py::test_a_failing_first_command_fails_the_target` (a temporary makefile that includes the real `Makefile` and adds `false; true`).
- The same with 3.81 simulated (`make MAKE_VERSION=3.81`, which takes the guard on Make 4): `::test_the_381_guard_fails_a_failing_first_command`.
- A failed command in a pipe fails the target: `::test_a_failing_pipe_fails_the_target`.
- On a real 3.81 (`/usr/bin/make` reports 3.81), the same: `::test_real_make_381_fails_a_failing_first_command`, skipped elsewhere (CI has Make 4), and the skip says why.

**Spend:** none. **Size:** S here, plus the upstream PR.

---

## H7. #317 `[162]`: a streamed error card may be announced twice

**Goal:** an error card that arrives in the chat is announced once.

**Checked on `11bb783`:** a live card's error is `role="alert"` (`ErrorText` in `frontend/src/components/widgets/announce.tsx`, used by `PlaceParts.tsx`, `BookingApproval.tsx` and `WidgetFrame.tsx`). It sits inside the chat log, `role="log" aria-live="polite"` (`frontend/src/components/layout/ChatColumn.tsx` lines 264 and 265). An alert inside a live region is a nested live region; screen readers differ on it. The run's own `FailureNotice` is outside the log (`ChatNow`) and is not affected. On a phone, the Chat tab switches from `hidden` to `flex` (`Workspace.tsx` line 46), which may make Chromium read a live alert again.

**Why it needs the owner:** the issue asks for a real screen reader check first. Agents can't run VoiceOver or NVDA in the sandbox. Question 2.

**Plan if the owner picks "the log announces it" (Recommended):**
- `ErrorText` never sets `role="alert"`. The chat log's polite announcement reads the card once, with the rest of the reply. `AnnounceErrors` and its context then have no job: remove them, and their uses in `ChatLog.tsx` and `widgets/testing.tsx`. The `live` flag on `ChatMessage` stays only if something else reads it (the builder checks).
- The owner checks with VoiceOver on their Mac before merge (about 10 minutes): one streamed error card, then switch tabs on a narrow window. NVDA is not checked (no Windows machine); the PR says so.

**Files:** `frontend/src/components/widgets/announce.tsx`, `PlaceParts.tsx`, `BookingApproval.tsx`, `WidgetFrame.tsx`, `frontend/src/components/chat/ChatLog.tsx`, `frontend/src/components/widgets/testing.tsx`, and their tests. Not template-owned.

**Acceptance criteria and tests:**
- A streamed error card is inside the log and has no alert: `ConnectedChat.test.tsx`, "an error card that arrives in the stream is read by the chat log, not as an alert" (replaces "an error card that arrives in the stream is an alert").
- A saved error card has no alert: "a trip opened with saved error cards has no alert" passes unchanged.
- No element with `role="alert"` or `aria-live` sits inside the log: `ChatColumn.test.tsx`, "the chat log holds no nested live region".
- The run's failure notice is still an alert, outside the log: the existing `ChatLog` tests pass.
- Edge: a card's error text is still visible and in page order: the widget tests pass with their text assertions unchanged.

**Spend:** none. **Size:** S.

---

## Risks

- **#309's refresh picks up a day or more of Wikidata drift** as well as the new rule. The drift report names the cause of each change. The refresh takes about 17 minutes and runs once.
- **#308 changes a register rule** ("no alias added by hand"). Whatever the owner picks is recorded in the register in their words.
- **#339 may surface hidden failures on the owner's Mac:** recipes that failed quietly on 3.81 will now stop.
- **#330's load test slows other sessions** for up to 2 minutes; it holds the heavy-check lock.

## Questions for the owner

**Answered by the owner, 14 Dec 2026** (one prompt window; no reasons given). Each is also a register line.

| Question | Answer | What the build does |
|---|---|---|
| 1. #308 aliases | "Recorded alias list (Recommended)" | H3 as planned: `tools/data/place-aliases.json`, each row with its Wikidata ID, alias, reason, issue and date; it reverses the 5 Dec 2026 register line "no alias is added by hand" for this list only |
| 2. #317 announcement | "Log reads it; you test (Recommended)" | H7 as planned. The PR waits at merge for the owner's VoiceOver check (an owner step; the rest of the batch goes on) |
| 3. #329 template list | "Every template test (Recommended)" | H5 lists every test file the template ships, here and in a house-template-fastapi PR the owner merges |
| 4. #339 Make 3.81 | "Here now + template (Recommended)" | H6 adds `mk/make-381.mk` here and opens the house-template-base PR (the owner merges it); the Layover file goes when the template update lands |

The batch-wide order is in [2026-12-14-batch-h.md](2026-12-14-batch-h.md), which replaces this plan's "Order" table where they differ.


Four questions, asked in prompt windows on 14 Dec 2026 and answered (table above). Kept as asked:

1. **#308:** may Layover keep a small recorded list of extra aliases? Options: recorded list (Recommended); only the "US" code match in code; ask Wikidata's editors and wait; leave as is.
2. **#317:** how is a streamed error card announced? Options: the chat log announces it, and the owner checks with VoiceOver (Recommended); keep the alert and take the card out of the log; wait for the owner's screen reader check before choosing.
3. **#329:** which template test files should count as template-owned? Options: every test file the template ships (Recommended); only the redaction tests; leave the list as it is.
4. **#339:** fix Make 3.81 in Layover now as well as upstream, or upstream only? Options: both (Recommended); upstream only; stop with a message on 3.81.
