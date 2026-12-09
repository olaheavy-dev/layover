# Batch A: step 2 leftovers (#236, #235, #179): implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan ticket by ticket. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md)): build one issue per fresh subagent, follow "How work flows" in `AGENTS.md`, and use the "Build order and pairing" section at the end of this plan.

**Goal:** the three build-step-2 leftovers are fixed: on Haiku the agent team makes the `with_children` search (INTENT-09), the evaluation runner no longer refuses a gate run on a worst-case guess, and `make record-llm` no longer re-records the agents' cassettes.

**Architecture:** no new dependency and no contract change. #236 changes the classifier prompt only. #235 changes the runner's pre-trial check and adds one fixed reason to a log line. #179 adds a test-collection hook in `backend/tests/agents/conftest.py`.

**Spec:** GitHub issues #236 `[128]`, #235 `[126]` (with P3-5) and #179 `[97]`; decisions 0011, 0019, 0021; `docs/evaluations/cases.md` (`INTENT-09`); the E2 design `docs/superpowers/specs/2026-12-07-pr-e2-baseline-evaluations-design.md`.

## Global Constraints

- Every ticket follows `AGENTS.md`: one issue per branch (`type/short-description`), test first, `make check` before every push (a subagent runs `make check-fast`; the main session runs `make check`), a fresh-context pre-push review, then a PR with `@codex review`. Squash-merge only under "When merging", one merge at a time, never `gh pr merge --auto`.
- Numbers are test-first (`test-first` skill): each expected figure is worked by hand and cites its source.
- No new dependency, no model call and no spending beyond what a ticket names. No secrets. British English. No attribution lines in commits or PRs.
- Check the official documentation for the pinned version before using any package API, and cite it in `docs/references/third-party.md`.
- Each PR updates `docs/planning/status.md` and `docs/planning/backlog.md` when it changes what is done, open or next, and uses `.github/pull_request_template.md` (feature PRs add "How it works" and "Concepts to learn"; every PR lists "Noticed, not changed", each item also opened as a `noticed` issue).
- Generated files (`schemas/**`, `frontend/src/lib/api/schema.d.ts`, gallery screenshots) are regenerated after merging `main` (`make api-types`, `python -m app.contract.export`, the screenshot refresh), never merged by hand.
- Decision 0021: at most two tickets build at once, only when they share no files (the handover files `status.md`, `backlog.md` and the register in `docs/decisions/README.md` don't count); heavy checks run one at a time; merges are one at a time.
- Stop and ask the owner for: an undecided product choice, a dependency not approved, work well beyond the issue, three failed attempts at one problem, a plan that proves wrong, a finding you dispute, a PR on the owner-only list, or a site the network proxy refuses.
- Cassettes: check each re-recorded file for keys and personal data before committing (VCR matches on the request body, so every cassette that sends the classifier prompt changes).
- The real-model rerun uses `ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY" make eval-step2 ...` on that one command only, within the $20 month.

## Review Focus

1. **#236 changes the prompt only.** No copy, contract or topic-list change (decision 0019 stands). A trip message with children must stay `plan_trip`.
2. **The rerun is all 16 cases.** No case may drop against `docs/evaluations/reports/build-2.md` without an explanation in the PR.
3. **#235's reason string** is a fixed string from code for Layover's own three agent errors, never the traveller's words, and nothing new goes on the wire (`RunError` keeps `code="run_failed"`).
4. **#235's tests keep their working.** Each money test has "Working:" and "Source:" (`tools/check_numeric_tests.py`); no assertion is weakened.
5. **#179 deselects, it does not skip.** Replay in `make check` still runs the agents' tests.

## Summary of the tickets

| Issue | Title | Size | Owner decision | Files touched (main) | Depends on |
|---|---|---|---|---|---|
| #236 `[128]` | On Haiku, the agent team never makes the `with_children` search (INTENT-09) | M | Decided | `backend/src/app/prompts/classifier.md`, `backend/tests/agents/test_classifier.py`, `backend/tests/agents/cassettes/**` (re-recorded), `docs/evaluations/reports/build-2-cases.md` (new) | #235 |
| #235 `[126]` (+ P3-5) | The step 2 runner's pre-trial estimate is far above the real trial cost | M | Decided | `backend/src/app/evals/step2.py`, `evals/trips.py`, `evals/checks/_types.py`, `backend/src/app/chat/run.py`, `backend/tests/evals/test_runner.py`, a chat run test | none |
| #179 `[97]` | `make record-llm` also re-records the agents' cassettes | S | No | `backend/tests/agents/conftest.py`, new `backend/tests/agents/test_recording_scope.py`, `backend/src/app/prompts/README.md` | none |


Every PR also updates `docs/planning/status.md` and `docs/planning/backlog.md`.

---

## #236 `[128]`: Haiku team never searches `with_children`

**Goal:** a traveller who asks what to do with children in a listed place gets the `with_children` search from the production design (Haiku team), or the cause is recorded with the owner's choice.

**What I found.**
- The production classifier is Haiku (`classifier_model = "claude-haiku-5-5"`, `backend/src/app/settings.py:90`), so this is a production bug, not only an evaluation result.
- The team searches only when the classifier says `unsupported_travel` and gives a listed topic (`agents/supervisor.py` `_search`, `agents/classifier.py` `to_classified`). The report says "no search was made", not "the run ended in an error", so the classifier gave a confident answer that did not lead to a search. The report can't say which one, because the check only records "no search".
- Likely causes, from the prompt (`prompts/classifier.md`):
  - `plan_trip` covers "how many people", and the script says "We are taking our two children to Lisbon".
  - `destination_facts` covers "what it is like", close to "what is there to do".
  - `unsupported_travel`'s examples (packing, luggage, tipping, plugs) show none of the "things to do" topics; the topic list sits under "Searching the web", after the intent is chosen. The baseline prompt lists "local transport" as a `web_search` example and reads the topic list in the same step, which may be why the Haiku baseline picks it (2/3).
  - `unsupported_travel` with a null topic would also give no search (the "can't help" reply).

**Approach.**
1. Reproduce first, test-first: a new classifier cassette test with the script's exact message, expecting `unsupported_travel`, Lisbon and `with_children`. Record it on Haiku with `make record-agents` (it fails: that shows which intent Haiku picks, which is the cause to record).
2. Change the classifier prompt only: say that a question about any topic in the search list (for example things to do with children, nightlife, food) is `unsupported_travel`, even when it mentions who is going; and that saying who is going inside a question about a place does not make it a trip plan. No copy, contract or topic list change (decision 0019 stands).
3. Add a guard test that a trip message with children ("Two adults and two children from Manchester in May") stays `plan_trip`.
4. Re-record every cassette that sends the classifier prompt (VCR matches on the body, `tests/conftest.py:162`, so all of them miss): `tests/agents/cassettes/test_classifier` (18 files), plus the supervisor and end-to-end ones. Check each for keys and personal data.
5. After #235 has merged, rerun all 16 step 2 cases on both models, as the owner chose, and write `docs/evaluations/reports/build-2-cases.md` (the runner refuses `build-2.md` for a narrowed run, so pass all 16 case IDs in `case=`). Pass `spent=` as in the "Agent's call" on the month's spend below.
6. If three prompt attempts don't pass, stop and ask (house rule), with the recorded cause.

**Acceptance criteria and tests.**
- The script's message is sorted as `unsupported_travel`, place Lisbon, topic `with_children`: `backend/tests/agents/test_classifier.py::test_things_to_do_with_children_is_a_web_question_with_its_topic` (new).
- A trip message that names children stays `plan_trip` with no search fields: `test_classifier.py::test_a_trip_with_children_is_still_a_trip_plan` (new).
- Every existing classifier, supervisor and end-to-end cassette test still passes after re-recording: the existing tests in `backend/tests/agents/` under `make check`.
- `INTENT-09` passes on the Haiku team (3/3 hoped; the issue says "passes"), with no case dropping against `build-2.md`: the `INTENT-09` row in `docs/evaluations/reports/build-2-cases.md`, from `make eval-step2 case=...`.
- Error state: the classifier still refuses a bad answer as `ClassifierError` (existing tests, unchanged).

**Size:** M. **Depends on:** #235 (the owner chose the wide rerun, which the trial check would refuse without it).
**Owner-only?** No.

**Model calls and money.**
- Re-recording the agents' cassettes on Haiku: about 25 to 35 calls of roughly 1,500 to 4,500 tokens at $0.10 in and $0.50 out per million (`app/llm/prices.py`): well under $0.01. `make record-agents` caps it at $0.50.
- The evaluation rerun: all 16 cases, about $3.30 (the gate run cost $3.1081). The single-case figures below stay as a record of the cheaper choice that was not taken.

### Cost of a single-case rerun (`make eval-step2 case=INTENT-09`)

The script has one message, so the run is 1 script x 3 runs x 2 models x 2 designs = 12 trips, plus the trial's 4 trips (the trial is the longest script of the set, here the same one) = 16 trips, 16 messages. This is from the dry run (`--dry-run --case INTENT-09`, no call made) and the code.

Worst case per message, before the trial (`estimate_before_trial_micro`: 13 calls, each the gateway's ceiling for 8,000 prompt tokens and 1,024 output tokens, at the highest rates in `app/llm/prices.py`):
- Haiku: highest input rate is max($0.50, $1.00 cache write long) = $1.00 per million; output $2.50 per million (the long-prompt rates). One call: 8,000 x 1.00 + 1,024 x 2.50 = 8,000 + 2,560 = 10,560 micro-USD. 13 calls: 137,280 micro-USD = $0.13728 per message.
- Sonnet: max($2, $4) = $4 per million in; $10 out. One call: 8,000 x 4 + 1,024 x 10 = 32,000 + 10,240 = 42,240 micro-USD. 13 calls: 549,120 = $0.54912 per message.
- The whole set: 6 Haiku messages x $0.13728 + 6 Sonnet x $0.54912 = $0.82368 + $3.29472 = **$4.1184** (matches the dry run's printed figure).
- The trial's check: 4 trips x 1 message = $0.13728 x 2 + $0.54912 x 2 = **$1.3728**. With the month at $12.9081 (the gate run's ledger figure) that is $14.28, under $20: the run is allowed today, even before #235.

Expected real cost, from the gate run's measured cost per trip (`build-2.md`, the cost tables: cost / 78 trips):
- Haiku team $0.0465 / 78 = about $0.0006; Haiku baseline $0.0935 / 78 = about $0.0012.
- Sonnet team $0.8095 / 78 = about $0.0104; Sonnet baseline $1.9586 / 78 = about $0.0251.
- 4 trips of each (3 runs + 1 trial): 4 x ($0.0006 + $0.0012 + $0.0104 + $0.0251) = 4 x $0.0373 = **about $0.15**.
- This is an average over all cases (1.5 messages per trip on average, so a one-message trip may cost less), but the baseline's web cases carry the search results in its context, so they may cost more. A fair range is **$0.10 to $0.25**. Almost all of it is Sonnet (about $0.14); the Haiku part is under $0.01.

For comparison, all 16 cases on both models: the gate run cost $3.1081 (including its $0.20 trial), so **about $3.30**. Its trial check, today: 4 trips of the 8-message longest script = 8 x $1.3728 = $10.98; $12.91 + $10.98 = $23.89, over $20, so it is refused unless #235 lands first or the limit is raised again.

---

## #235 `[126]`: the pre-trial check is far above the real trial cost (+ P3-5)

**Goal:** a gate run in a month with $9 to $16 already spent is not refused by a worst-case guess when the real trial costs about $0.20; and the report names the kind of error when a run ends in one.

**Approach (the trial check, as the owner chose: each trial trip alone).**
1. Test-first (`test-first` skill, "Working:" and "Source:" in each money test). Replace the one check of all 4 trial trips together with a check before each trial trip: the month so far (read fresh from the ledger) plus that trip's own worst case must fit the limit. The gateway's per-call reservation and monthly check stay the hard stop. After the trial, the measured estimate decides, as now.
2. Keep printing the whole set's worst case as information, labelled as now ("assumed prompt size, not measured").
3. Update the E2 design's description of the check (`docs/superpowers/specs/2026-12-07-pr-e2-baseline-evaluations-design.md`, line 69), the module docstring, and the register line (decision register, 8 Dec 2026 "Agent's calls in PR E2") with the owner's answer.

Worked example for the new check (hand-worked, from the figures above): the longest script has 8 messages. Haiku trial trip: 8 x 137,280 = 1,098,240 micro-USD ($1.0982). Sonnet trial trip: 8 x 549,120 = 4,392,960 micro-USD ($4.3930). With $9.80 spent and a $20 limit, every trial trip fits (largest: $9.80 + $4.39 = $14.19), where today's check refused ($9.80 + $10.98 = $20.78). With $16.00 spent, a Sonnet trial trip is refused ($20.39), and the report says so.

**Approach (P3-5: name the kind of error).**
1. `chat/run.py` already logs `chat_run_failed` with the exception's class name. Add its message only for Layover's own agent errors (`BaselineError`, `ClassifierError`, `BriefAgentError`), whose messages are fixed strings in code ("no brief step", "SchemaMismatch", "no structured answer", "no search"), never the traveller's words. Other exceptions keep the class name only. No change to the wire event (`RunError` keeps `code="run_failed"`).
2. `RealDriver` (`evals/trips.py`) captures that log event around each trip with structlog's `capture_logs` ([structlog testing docs](https://www.structlog.org/en/stable/testing.html), structlog 26.1.0 is already a dependency, listed in `third-party.md`), and keeps it in a new `RunRecord.error_kind` field.
3. `step2._result` adds the kind to the reason: "the run ended in an error (BaselineError: no brief step)". The "Why runs failed" table then shows a model mistake apart from an outage.

**Acceptance criteria and tests.**
- A trial whose 4-trip worst case passes the limit, but whose every single trip fits, runs: `backend/tests/evals/test_runner.py::test_the_trial_runs_when_each_trip_fits_though_the_four_together_do_not` (new, with the $9.80 / $20 worked example).
- A trial trip whose own worst case passes the limit is not run, nothing more runs, and the note says which trip: `test_runner.py::test_a_trial_trip_that_does_not_fit_stops_the_run` (new; $16.00 example). The existing "the trial does not fit" test is updated to the new rule, never weakened.
- Empty state: a month already at the limit runs nothing and spends nothing: `test_runner.py::test_a_full_month_runs_no_trial` (new or the existing one, kept).
- The measured estimate after the trial is unchanged: the existing `measured_micro` tests pass as they are.
- An errored run's reason names its kind: `test_runner.py::test_an_errored_run_names_its_error_kind` (new: a record with `error_kind="BaselineError: no brief step"` reports that reason).
- An error with no kind (an unknown exception) still reads "the run ended in an error": `test_runner.py::test_an_error_without_a_kind_keeps_the_plain_reason` (new).
- The log carries the fixed reason for the agents' own errors and only the class name for any other: `backend/tests/chat/test_run.py::test_a_failed_run_logs_the_agent_error_reason_and_nothing_else` (new; file name to confirm when building).
- The driver puts the logged kind in the record: `backend/tests/evals/test_runner.py::test_the_driver_records_the_error_kind` (new, with a fake team that raises `BaselineError("no brief step")`).

**Files touched:** `backend/src/app/evals/step2.py`, `backend/src/app/evals/trips.py`, `backend/src/app/evals/checks/_types.py`, `backend/src/app/chat/run.py`, `backend/tests/evals/test_runner.py`, a chat run test file, `docs/superpowers/specs/2026-12-07-pr-e2-baseline-evaluations-design.md`, `docs/decisions/README.md` (register line), possibly the `eval-step2` help text in `mk/agents.mk` (project-owned).
**Size:** M. **Depends on:** none.
**Owner-only?** No. The monthly limit and the gateway's checks are unchanged; only the runner's own early refusal changes. The owner decided how much a run may spend before it has measured anything (see "Decided").
**Model calls or money?** None to build (tests use fakes). In use, the new check lets a trial start that the old one refused; a trial has cost about $0.20 (the "Trial:" lines in the console summaries of the 8 Dec 2026 runs, kept in the commit bodies: $0.1968 in `2a65d01` and $0.2001 in `e7e62ff`, the gate's run), and the gateway still refuses any call past the limit.

---

## #179 `[97]`: `make record-llm` also re-records the agents' cassettes

**Goal:** `make record-llm` records only the template's own cassettes; the agents' cassettes are recorded only by `make record-agents`.

**Approach.** `mk/fastapi.mk` is template-owned, so the fix is project-owned: in `backend/tests/agents/conftest.py`, a `pytest_collection_modifyitems` hook deselects the tests under `tests/agents/` during a recording run (`--record-mode` other than `none`) unless `RECORD_AGENTS=1` (which `make record-agents` sets). Deselected tests show in pytest's summary, so nothing is skipped quietly; replay in `make check` is untouched. Also fix the stale line in `backend/src/app/prompts/README.md` that says to re-record prompt cassettes with `make record-llm` (the agents' prompts are recorded by `make record-agents`).

**Acceptance criteria and tests** (all by collecting only, so no model call):
- A recording run without `RECORD_AGENTS` collects none of `tests/agents`: `backend/tests/agents/test_recording_scope.py::test_record_llm_deselects_the_agents_tests` (runs `pytest tests/agents --collect-only -q --record-mode=rewrite` in a subprocess with `RECORD_AGENTS` unset and checks every test is deselected).
- `make record-agents`'s run still collects them: `test_recording_scope.py::test_record_agents_still_collects_them` (same, with `RECORD_AGENTS=1`).
- Replay (`make check`, no record mode) still collects and runs them: `test_recording_scope.py::test_replay_collects_the_agents_tests`.
- Edge: other folders are untouched by the hook during a recording run: `test_recording_scope.py::test_only_the_agents_folder_is_deselected`.

**Size:** S. **Depends on:** none. **Owner-only?** No (no change to `mk/fastapi.mk`, settings or hooks). **Model calls or money?** None.

**Agent's call:** fix it in the project (default), and label the issue `template-candidate` in the PR so the template can later let a project scope `record-llm`; I won't open a template PR in this batch.

**Noticed, not changed:** the template's own MAF tests (`backend/tests/cassettes/test_llm_maf_cassettes/*[anthropic].yaml`) call Anthropic, but `record-llm`'s key check asks only for the pinned OpenAI models' key. That is the template's concern; I'll open a `noticed` issue.

---

## Agent's calls (defaults)

1. **#236:** follow `INTENT-09` as accepted in `docs/evaluations/cases.md`: a "what is there to do with children in X" question searches; it doesn't start a trip plan. Default: prompt change only, no copy or contract change.
2. **#236:** reproduce with a cassette test before changing the prompt, and record the cause (which intent Haiku picked) in the PR and the issue.
3. **#235 P3-5:** log the reason only for the three agent error classes whose messages are fixed in code; nothing new goes on the wire.
4. **#179:** project-owned deselect hook, not a template change.
5. **Not in this batch:** making "no search was made" say what the traveller got instead (the fixed reply it saw) would have shown #236's cause straight away. I'll open it as a `noticed` issue rather than widen #236.

## Is any issue already done or wrong for this batch?

None is done. All three fit; #235 should merge before #236 (shared report folder, and the wide rerun needs it).

---

## Decided (owner, 9 Dec 2026)

- **#235, how the runner checks the month before its trial.** Decided (owner, 9 Dec 2026): "Each trial trip alone (Recommended)".
- **#236, how wide the real-model rerun is.** Decided (owner, 9 Dec 2026): "All 16 cases (Recommended)", written to `build-2-cases.md` after #235 merges, about $3.30.
- **The month's spend for the runner (`spent=`).** Agent's call (the owner left it to the agent, 9 Dec 2026): $12.9081 by the gateway's count after the gate run, plus whatever this batch spends before the rerun. The builder reads the figure from the gateway's ledger on the day, says which figure it used in the PR, and uses nothing older. Re-recording the agents' cassettes costs under $0.01 a time.
- **Which scope.** Decided (owner, 9 Dec 2026): "A: step 2 leftovers (Recommended), B: widgets and contract (Recommended), C: map, D: template upstreams" (all four batches).
- **New `noticed` issues from this batch's planning:** #243 (template `record-llm` key check, from #179) and #244 ("no search was made" should name the reply the traveller saw, from #236). Both are in `docs/planning/backlog.md`.

## Build order and pairing

Inside this batch:

- **#235 and #179 may build together.** They share no file (#235: the runner, `chat/run.py` and their tests; #179: `backend/tests/agents/conftest.py`, a new test and `prompts/README.md`).
- **#236 waits for #235 to merge.** Its rerun needs the new trial check, and both write under `docs/evaluations/reports/`. #236 and #179 share no file (`make record-agents` already sets `RECORD_AGENTS=1` in `mk/agents.mk`, so #179's hook leaves #236's recording alone), so they may overlap; if #179 merges first, #236's builder rebases and runs the agents' tests again.
- **#236 merges before #184 (batch B)**, so the quick-answers change cannot move a score in the rerun.
- The rerun spends real money (about $3.30): it runs once, by the builder, after the prompt fix has passed its cassette tests. It never runs inside `make check`.

### Cross-batch build order (all four batches)

Two tickets at most build at once (decision 0021), and only when their files are different. Rounds are an order, not a timetable: a round starts when the tickets it depends on have merged. Heavy checks run one at a time and merges are one at a time.

| Round | Slot 1 | Slot 2 |
|---|---|---|
| 1 | B #89 (website widgets, L) | A #235 (runner estimate, `backend/src/app/evals`, `chat/run.py`) |
| 2 | B #108 (widget polish) | B #34 (currency source: tools, data, `sources/currency.py`) |
| 3 | B #182 (samples: text before widgets) | C C0a #239 (map contract fields) |
| 4 | B #114 (place widgets' contract fields) | A #236 (classifier prompt, cassettes, evaluation rerun) |
| 5 | B #64 (pounds-only money card) | C C0b #240 (airport and place positions data) |
| 6 | B #203 ("Try again"), alone | (none: it and #64 both change the money gallery screenshots) |
| 7 | B #184 (quick answers, `quick_answers`) | D1 base template PR |
| 8 | C C1 #93 (MapLibre base map) | D2 FastAPI template PR |
| 9 | C C2 #166 (map-first layout) | D3 Next.js template PR |
| 10 | C C3 #241 (map marks) | B #80 (holidays adapter) |
| 11 | C C4 #242 (fact rows) | A #179 (`record-llm` scope) |
| 12 | D4 Layover docs and chore group (#110, #109, #161, #76) | D5 #160 Layover part |
| 13 | D6 #72 (`third-party.md` check) | D7 #91 drift record |
| 14 | D8 copier update into Layover, alone, merged by the owner | (none) |

Why this order, and the file overlaps it avoids:

- **One serial lane for the website and the contract.** B's website tickets (#89, #108, #203, #114, #64, #184) and C's tickets C1 to C4 all edit widget components, `Widget.tsx`, `schema.d.ts` or the gallery and trip screenshots (`frontend/e2e/screenshots/`). They never run together. C1 to C4 come after #184 so that `MapWidget.tsx`, `Money.tsx`, `Daylight.tsx`, `ClimateChart.tsx`, `CostEstimate.tsx` and `AdviceCard.tsx` are not edited by two tickets in turn without a merge between.
- **Contract tickets never pair with each other.** #114, #64, #184, #80 and C0a all regenerate `schemas/**` and `schema.d.ts`, and edit `backend/tests/contract/test_widgets.py` or `test_samples.py`. C0a also edits the `comparison_table` samples that #89 edits, so it waits for #89. C0a pairs only with #182 (no contract files). #80 pairs only with a website-only ticket (C3). #203 runs alone, after #64: both change the money gallery screenshots (the money error state shows "Try again").
- **#34 before C0b.** Both edit `docs/references/data-sources.md`. #34 also has to merge before #114 (it needs the currency lookup).
- **#235 before #236, and both before #184 merges.** #236's rerun writes `docs/evaluations/reports/build-2-cases.md` and needs the runner fix. It runs before #184 so that the quick-answers change cannot move a score in the rerun.
- **#235 against B.** #235 edits `backend/src/app/chat/run.py`. #182 reads `reply_events` in that file but changes only tests, a docstring in `contract/chat.py` and samples, so they don't overlap. If #182's builder finds that `chat/run.py` must change, it waits for #235 to merge.
- **#72 against #93.** Both touch `docs/references/third-party.md` (C1 adds a MapLibre row), so #72 comes after C1.
- **D's Layover tickets** touch `AGENTS.md`, `.github/dependabot.yml`, `backend/pyproject.toml` (comments), `.claude/rules/fastapi.md`, `backend/tests/evals/conftest.py` (the same folder as #235's `test_runner.py`, a different file), `backend/src/app/limits.py`, `problems.py` and `tools/`. No other batch edits these files. #72's check may add a target in `mk/*.mk`: it must not edit `mk/agents.mk` if #235 changed it (they are in different rounds).
- **Template PRs (D1 to D3)** are in other repositories, so they share no Layover file. They sit in rounds 7 to 9 so that the owner can merge them (and their release PRs) while the other tickets build. The agent never merges there.
- **The copier update (D8)** touches template-owned files all over the repository, so it runs alone and last, after every other PR has merged and the owner has merged and released the template PRs. The owner merges it (it brings `.claude/hooks/` changes).
