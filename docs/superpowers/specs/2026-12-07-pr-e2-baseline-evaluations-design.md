# Build step 2, PR E2: the single-agent baseline and the step 2 evaluations

Issue #220, split from #158 (owner, 7 Dec 2026: "Three PRs (Recommended)"). Tasks 19 and 20 of the [build step 2 plan](../plans/2026-11-29-build-step-2.md), updated for decision 0019, plus #213. Built after PR E1 merges, because the evaluations run the joined workflow.

## Why

Decision 0012 chose a team of agents under a supervisor, "measured against a single-agent baseline" on quality, speed and tokens, because the owner's aim is to "Show multi-agent skills" honestly. Nothing has measured either yet: the evaluation runner exists, but it has run no trip and no model call, and every case is still "planned". E2 builds the baseline and the checks, and writes the first report, so the step 2 gate has numbers to compare.

## Goals

- A single-agent baseline with the same tools and instructions as the team, run only by the evaluations.
- Sixteen cases scored by code: `INTENT-01` to `INTENT-06`, `BRIEF-01` to `BRIEF-04`, `WIDGET-01`, `WIDGET-15`, `WIDGET-16` and `WIDGET-21`, plus two new cases for #213, `INTENT-09` (`with_children`) and `INTENT-10` (`dress_code`).
- One report, `docs/evaluations/reports/build-2.md`, written by the runner. It covers Haiku and Sonnet, team and baseline, each case run 3 times, with quality (passes out of 3), speed and tokens, and it states the trip set's size and the cost.

## Non-goals

- Judge (model-scored) cases. Every step 2 case is scored by code (design §5).
- Cases for later build steps. `INTENT-07` and `INTENT-08` need step 3 and stay planned.
- LangSmith. It stays off until decision 0016's check.
- The full trace (E3, #221).

## Anti-goals

- A figure in the report typed by hand. The runner writes every number (AGENTS.md rule 1).
- An evaluation run that passes the $20 monthly limit. It states the estimate first and stops before the limit.
- A baseline that is set up to lose: it gets the same tools, the same model and the same instructions' substance.
- Any Tavily call during an evaluation.

## Owner decisions (7 Dec 2026, prompt windows)

- Runs per case: "3 runs each (Recommended)".
- How the evaluations drive Layover: "Call the workflow directly (Recommended)".
- Web search during evaluations: "Recorded results (Recommended)".
- Spending on the evaluation run: "Go ahead within the $20". The runner prints the estimate and runs without a stop when it fits the month.
- Earlier, 29 Nov 2026: "Can we start with haiku and measure against sonnet if it will improve" (models), and "$20 a month (Recommended)" (spending).

## Approaches considered

- **The driver.** Chosen: the runner calls `run_chat` directly, against a throwaway PostgreSQL, the same way the website's tests start one. *Through the HTTP routes:* slower, and the token and timing data would have to be read back from logs. E1's website tests already cover HTTP.
- **Search.** Chosen: recorded results through the scripted-mode fixture from E1 (`WebSearch.with_fixture`). The built query is still checked exactly. *Live Tavily:* about a dozen or more credits per web case per evaluation, and the results vary from run to run.
- **Runs per case.** Chosen: 3. *One:* a pass could be luck. *Five:* more likely to reach the $20 month on Sonnet.

## Design

### Agent's calls after the builder check

- Cases are scored by outcome, never by route: the baseline has no classifier, so INTENT-01 checks what the traveller gets (a decline and no trip, a brief question and a trip, results or "I can't help with that yet"), not which route ran.
- One recording (E1's fixture) stands in for every built query. Checks score the exact built query; the result text affects no score.
- Each model pass sets every role to that model, for team and baseline alike (all Haiku, then all Sonnet), so the comparison is like for like.
- The runner exits 0 whatever the scores. A case becomes "built" when its check exists. The step 2 gate judges the results (AGENTS.md, "Evaluations at each gate").
- The first estimate comes from a measured trial (one trip per model and design), whose cost counts toward the budget. The full set is then estimated from those measured tokens.
- If the whole set's estimate passes the month, nothing runs. If the gateway's monthly check refuses a call partway through, the report says "partial" and names what didn't run.

### The single-agent baseline

- One agent, `Baseline`, built through the gateway (`gateway.agent(...)`), with one prompt, `app/prompts/baseline.md`, covering all six intents.
- **Its tools** are the same tested code the team uses. *Agent's call:* the baseline must reach the same deterministic logic, so the comparison measures orchestration (one agent deciding what to do next) against the team's supervisor graph, not code against no code.
  - Through Layover's MCP server: `find_departure`, and `web_search` (place, country, topic; 0019).
  - As function tools: `update_brief`, a thin wrapper over the brief's `next_step` that takes the agent's extracted fields and returns the next action, and `parse_budget`.
- **It emits the same `ChatEvent`s** through `run_chat`: the same widgets (`choices`, `brief_summary`, `web_results`) and the same saved trip. A setting chooses it (`AGENT_DESIGN=team|baseline`), and the evaluations set that setting. The website and production never do: production refuses `baseline` at start-up.
- **Privacy:** the baseline can only search through the MCP `web_search` tool, which takes list entries only. A test pins that a baseline run with trip details in the message sends only a list-built query (`test_baseline_sends_only_list_built_queries`, replacing the plan's `test_baseline_query_with_trip_details_makes_no_tavily_request`).

### The runner

- `make eval-step2` (or `python -m app.evals.runner --step 2`) does the following:
  - starts a throwaway PostgreSQL, as `frontend/scripts/e2e-backend.sh` does;
  - for each model (Haiku, then Sonnet) and each design (team, baseline), runs every built case's trips 3 times through `run_chat`, with scripted-mode search (the recorded results) and the real model;
  - reads the event stream and the gateway's `llm_call` rows for tokens and cost, and times each run.
- **Before any call,** it prints the trip set's size (cases × trips × runs × models × designs) and an estimated cost, from the prices in `app/llm/prices.py` and an assumed prompt size (`PROMPT_TOKENS_ESTIMATE`). A measured trial (one trip per model and design) then replaces the assumption with the real cost per message before the full set runs; the cassettes are not used for the estimate. Before each trial trip it checks that trip alone: `month_spend`, read fresh, plus that trip's own worst case must fit the $20 limit, or that trip and the rest do not run (owner, 9 Dec 2026, #235: "Each trial trip alone (Recommended)"). The whole trial's worst case is printed for information only. After the trial, the measured estimate decides whether the full set runs, as before. The gateway's monthly check still refuses any call past the limit while it runs.
- `ReportInfo.model_calls` and `trips_run` become real counts.
- **The key** is `ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY"`, on that one command only.

### The cases

- Each case gets a check in `app/evals/checks/` that reads the run's events and saved trip, and its own traveller scripts (`app/evals/travellers/`).
- `Case.status` gains `built`, and a case is marked built only when its check exists. `docs/evaluations/cases.md` gains `built` in its legend.
- The new cases:
  - `INTENT-09`: a question about things to do with children in a listed place searches the `with_children` topic.
  - `INTENT-10`: a question about what to wear at a religious site searches `dress_code`.

  They get new, permanent IDs. Their rows go in `cases.md`, and their checks read the built query.

### The report

`docs/evaluations/reports/build-2.md`, written by `--report`, with:
- a table per model: each case with team and baseline passes out of 3;
- median time per trip;
- tokens in and out per trip, and the cost;
- a totals line: the trip set's size, the model calls, the total cost, the commit and the run date.

The step 2 gate compares it with build 1's report, which has no evaluation set ("no evaluation set yet").

## Tests

- **Baseline:**
  - recorded (cassettes) tests that the baseline handles a first trip message, a declined message and a web question;
  - `test_baseline_sends_only_list_built_queries`;
  - production refuses `AGENT_DESIGN=baseline`.
- **Runner:**
  - the trip-set size and estimate are printed before any call;
  - a run whose estimate passes the month's remaining budget stops with no call (a fake `month_spend`);
  - `model_calls` and `trips_run` count correctly;
  - the report is written from results, with no number typed.
- **Each check:** a passing and a failing recorded event stream (no model needed).
- **Cases:** `tools/check_eval_ids.py` passes; `INTENT-09` and `INTENT-10` are new IDs, never reused.

## Left to the builder

- The baseline prompt's wording, within the rules of the team's prompts (no people, dates, numbers, health or contact details in search fields; 0019).
- The traveller scripts for each case.
- The pre-trial estimate's method. It uses an assumed prompt size, labelled "assumed"; the measured trial decides.
