# PR E2: the single-agent baseline and the step 2 evaluations: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the single-agent baseline, 16 code-scored step 2 cases and a runner that runs them 3 times on Haiku and Sonnet, team and baseline, inside the $20 month, then write `docs/evaluations/reports/build-2.md` from the results.

**Architecture:**
- The baseline is one gateway agent with the team's tools (MCP `find_departure` and `web_search`, plus function tools over the brief's `next_step` and `parse_budget`). `AGENT_DESIGN` selects it, and production refuses it.
- The runner drives `run_chat` in process against a throwaway PostgreSQL. It uses E1's recorded-results web search, reads events, `llm_call` rows and timings, and writes the report itself.

**Tech Stack:** Python, Microsoft Agent Framework (through the gateway), PostgreSQL in Docker, and pytest with recorded cassettes.

**Spec:** `docs/superpowers/specs/2026-12-07-pr-e2-baseline-evaluations-design.md`

**Starts after PR E1 (#158) merges.** E2 consumes E1's `Settings.chat_mode`, `ScriptedChatClient` and `WebSearch.with_fixture(sessions, recording_path)`. Merge `main` into this branch before Task 1.

## Global Constraints

- Runs per case: 3. Models: one pass with every role on `claude-haiku-5-5`, then one with every role on `claude-sonnet-5-5`, for team and baseline alike.
- Spending: the runner prints the trip set's size and its estimate before the full run, and runs without stopping if `month_spend` plus the estimate fits `llm_monthly_budget_usd` (default $20). If it doesn't fit, nothing runs.
  - The first estimate comes from a measured trial: one trip per model and design. The trial counts toward the budget.
  - A call refused partway through gives a report marked "partial", naming what didn't run.
- The key goes only on the command that needs it: `ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY"`. Tavily is never called: the evaluations use `WebSearch.with_fixture`.
- Cases are scored by code, by what the traveller gets, never by route. A case becomes `built` when its check exists. The runner exits 0 whatever the scores.
- New case IDs: `INTENT-09` (`with_children`) and `INTENT-10` (`dress_code`). An ID is never reused (`tools/check_eval_ids.py`).
- Every traveller message the runner sends gets a fresh `uuid.uuid4()` as its `client_message_id`. Since PR E1 (#224), a first message with a UUID ID that matches an earlier trip's first message (same text, within 15 minutes) rejoins that trip and replays its reply. Reused IDs would score stale answers. A test pins that two runs of the same case make two trips.
- No figure in the report is typed by hand (AGENTS.md rule 1). No new dependency. British English. No attribution lines.
- Never run `make check` in a subagent. Run `make check-fast` before each commit.

## Review Focus

1. **The baseline asks for a search with trip details in the message:** only a list-built query reaches the search. Test in Task 1.
2. **`AGENT_DESIGN=baseline` in production:** start-up is refused. Test in Task 1.
3. **A case whose traveller script names a place not on the place list:** the check fails with a clear reason; it doesn't crash the run. Test in Task 3.
4. **The month already part spent, so the full estimate doesn't fit:** no call is made, and the message names the shortfall. Test in Task 4.
5. **A run interrupted by the gateway's monthly refusal halfway through:** the report says "partial" and lists the missing runs. Test in Task 4.

---

### Task 1: The single-agent baseline

**Files:**
- Create: `backend/src/app/agents/baseline.py`, `backend/src/app/prompts/baseline.md`
- Modify: `backend/src/app/settings.py` (`agent_design: Literal["team", "baseline"] = "team"`; production refuses `baseline`), `backend/src/app/agents/supervisor.py` or `backend/src/app/chat/run.py` (`run_chat` takes a design and runs the baseline behind the same `ChatEvent`s), `backend/src/app/main.py`
- Test: `backend/tests/agents/test_baseline.py` (recorded cassettes), `backend/tests/test_settings.py`

**Interfaces:**
- Produces:
  - `Baseline.on(models: AgentModels, *, server: MCPServer, search: SearchFn | None) -> Baseline`;
  - `Baseline.run(turn: Turn) -> AsyncIterator[GraphEvent]`, with the same event shape the supervisor's graph gives, so `run_chat` handles both;
  - the function tools `update_brief(extracted: Extracted) -> BriefStep` and `parse_budget(text: str) -> BudgetParse`.
  - *As built (PR E2, Task 1):* `update_brief(extraction: BriefExtraction) -> BriefStepView` and `parse_budget(text: str) -> str`. A model can only fill JSON fields, so `update_brief` takes the brief agent's own `BriefExtraction` (words, not checked values) and checks it with the same code as the team (`checked`, `match_choice`, `is_confirmation`, then `next_step`); it returns a small view of the step, and the full `BriefStep` stays in the run for the reply. `parse_budget` returns the brief agent's "clear amount in pounds", "another currency" or "unclear", since a `BudgetParse` object is not model-readable. `test_production_refuses_baseline` lives in `backend/tests/test_layover_settings.py`, where the other settings tests are.

- [ ] **Step 1: Failing tests**
  - `test_baseline_starts_a_trip_and_asks_what_is_missing` (recorded)
  - `test_baseline_declines_not_travel_and_creates_no_trip` (recorded)
  - `test_baseline_web_question_shows_results` (recorded; fixture search)
  - `test_baseline_sends_only_list_built_queries` (Review Focus 1: a fake search records its argument, which must be a `SearchQuery`, with "Sarah" and the month absent from `.text`)
  - `test_production_refuses_baseline` (Review Focus 2)
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Record the cassettes with `ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY" make record-agents budget=0.50 mode=once`, and report the calls and tokens.
- [ ] **Step 4:** The tests pass on replay, and `make check-fast` passes.
- [ ] **Step 5:** Commit `feat: add the single-agent baseline`.

### Task 2: Cases, status `built`, and the two new IDs

**Files:** `docs/evaluations/cases.md` (`built` in the legend; rows for `INTENT-09` and `INTENT-10`; coverage tables), `backend/src/app/evals/cases.py` (`status: Literal["planned", "built", "withdrawn"]`), `tools/check_eval_ids.py` if it needs `built`
- Test: `backend/tests/evals/test_cases.py`

- [ ] **Step 1: Failing tests**
  - `test_built_is_a_status`
  - `test_intent_09_and_10_exist_with_their_topics`
  - `tools/check_eval_ids.py` passes
- [ ] **Step 2:** Implement, and commit `docs: add INTENT-09 and INTENT-10, and the built status (#213)`.

### Task 3: The checks and traveller scripts

**Files:**
- Create: `backend/src/app/evals/checks/intent.py`, `brief.py`, `widgets.py`, and traveller scripts in `evals/travellers/` (format in its README)
- Modify: `backend/src/app/evals/cases.py` (each of the 16 cases becomes `built` with its check)
- Test: `backend/tests/evals/test_checks.py`

**Interfaces:**
- Produces: `Check = Callable[[RunRecord], CheckResult]`, where `RunRecord` holds the run's `ChatEvent` list, the saved trip, the queries sent to the search, and the `llm_call` rows. `CheckResult(passed: bool, reason: str)`. `CHECKS: dict[str, Check]` holds 16 entries. `RunRecord` also holds `sent` (the traveller's messages) and `expect` (the intent a script expects, for `INTENT-01`); Task 4 fills both.

- [ ] **Step 1: Failing tests:** for each case, one passing and one failing hand-made `RunRecord`, with expected outcomes from `cases.md`'s "Passes when" column. Plus `test_unknown_place_fails_with_a_reason` (Review Focus 3).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the checks, and write the traveller scripts: at least one trip per case. The trip count is reported.
- [ ] **Step 4:** The tests pass, and `make check-fast` passes.
- [ ] **Step 5:** Commit `feat: checks for the step 2 cases`.

### Task 4: The runner

**Files:** `backend/src/app/evals/runner.py`, `backend/src/app/evals/trips.py` (drives `run_chat` against a throwaway database), `mk/` (a target such as `make eval-step2`, which needs the key on its command line), `backend/tests/evals/test_runner.py`

**Interfaces:**
- Consumes: `CHECKS` (Task 3), `Baseline` (Task 1), `WebSearch.with_fixture` (E1), `month_spend` (`app/agents/models.py`).
- Produces: `python -m app.evals.runner --step 2 [--report PATH] [--dry-run]`. `--dry-run` prints the size and the estimate and makes no call.

- [ ] **Step 1: Failing tests (no real model)** (including `test_each_run_uses_fresh_message_ids`: two runs of one case make two trips)
  - `test_size_and_estimate_are_printed_before_any_call`
  - `test_no_call_when_the_estimate_passes_the_month` (Review Focus 4: a fake `month_spend`)
  - `test_partial_report_names_the_missing_runs` (Review Focus 5)
  - `test_model_calls_and_trips_run_are_counted`
  - `test_report_numbers_come_from_results` (render from a fixed results list, and compare with a hand-written expected table)
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Each model pass sets every role's model setting to that model. Throwaway PostgreSQL as in `frontend/scripts/e2e-backend.sh`.
- [ ] **Step 4:** The tests pass, and `make check-fast` passes.
- [ ] **Step 5:** Commit `feat: the step 2 evaluation runner`.

### Task 5: The first run and the report

- [ ] **Step 1:** Run `--dry-run`, then the measured trial, then the full run, with the key on that command only (owner: "Go ahead within the $20"). If the estimate doesn't fit, stop and report the numbers. Run nothing more.
- [ ] **Step 2:** Write `docs/evaluations/reports/build-2.md` with `--report`, and commit it with the run's console summary in the commit body: the size, model calls, cost and commit.
- [ ] **Step 3:** Docs:
  - register lines for the owner's answers of 7 Dec 2026, quoted exactly ("3 runs each (Recommended)", "Call the workflow directly (Recommended)", "Recorded results (Recommended)" and "Go ahead within the $20"), and for the six agent's calls in the design;
  - `status.md` and `backlog.md` (#220 and #213).
- [ ] **Step 4:** Commit `feat: run the step 2 evaluations`.

## Criteria to tests

| Criterion | Test |
|---|---|
| The baseline has the same tools and the same privacy | `test_baseline_sends_only_list_built_queries`, `test_baseline_web_question_shows_results` |
| The baseline is used only by the evaluations | `test_production_refuses_baseline` |
| 16 cases scored by code, by outcome | `backend/tests/evals/test_checks.py` (a pass and a fail per case) |
| Budget respected; estimate first | `test_size_and_estimate_are_printed_before_any_call`, `test_no_call_when_the_estimate_passes_the_month` |
| The report has no typed figure | `test_report_numbers_come_from_results`, and the report written by `--report` |
| #213's topics measured | `INTENT-09` and `INTENT-10` checks, plus their rows in the report |
