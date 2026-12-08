# Evaluation report: build step 2

Status: complete
Date: 2026-12-08
HEAD when run: 3fcf9eb
Command: `python -m app.evals.runner --step 2 --report docs/evaluations/reports/build-2.md`
Monthly limit used: $21.0000
Month's spend before this run (as given): $9.8000

Trip set: 312 trips = 26 scripts x 3 runs x 2 models x 2 designs (16 cases, up to 468 traveller messages)
Cases run: BRIEF-01, BRIEF-02, BRIEF-03, BRIEF-04, INTENT-01, INTENT-02, INTENT-03, INTENT-04, INTENT-05, INTENT-06, INTENT-09, INTENT-10, WIDGET-01, WIDGET-15, WIDGET-16, WIDGET-21
Trips run: 316
The trial's 4 trips and 0 stopped or refused trips count toward the trips, calls and cost but are not scored.
Model calls: 777
Total cost: $3.1081
Month's spend after this run, from the gateway's ledger: $12.9081

## claude-haiku-5-5

| Case | Team passes | Baseline passes |
|---|---|---|
| `BRIEF-01` | 3/3 | 0/3 |
| `BRIEF-02` | 3/3 | 1/3 |
| `BRIEF-03` | 3/3 | 1/3 |
| `BRIEF-04` | 3/3 | 1/3 |
| `INTENT-01` | 3/3 | 0/3 |
| `INTENT-02` | 3/3 | 3/3 |
| `INTENT-03` | 3/3 | 3/3 |
| `INTENT-04` | 3/3 | 3/3 |
| `INTENT-05` | 3/3 | 0/3 |
| `INTENT-06` | 3/3 | 0/3 |
| `INTENT-09` | 0/3 | 2/3 |
| `INTENT-10` | 3/3 | 3/3 |
| `WIDGET-01` | 3/3 | 0/3 |
| `WIDGET-15` | 3/3 | 3/3 |
| `WIDGET-16` | 3/3 | 3/3 |
| `WIDGET-21` | 3/3 | 0/3 |

| Design | Trips | Median time per trip | Tokens in per trip | Tokens out per trip | Cost |
|---|---|---|---|---|---|
| team | 78 | 1.8 s | 4512 | 288 | $0.0465 |
| baseline | 78 | 3.0 s | 10206 | 355 | $0.0935 |

## claude-sonnet-5-5

| Case | Team passes | Baseline passes |
|---|---|---|
| `BRIEF-01` | 3/3 | 3/3 |
| `BRIEF-02` | 3/3 | 3/3 |
| `BRIEF-03` | 3/3 | 3/3 |
| `BRIEF-04` | 3/3 | 3/3 |
| `INTENT-01` | 3/3 | 3/3 |
| `INTENT-02` | 3/3 | 3/3 |
| `INTENT-03` | 3/3 | 3/3 |
| `INTENT-04` | 3/3 | 3/3 |
| `INTENT-05` | 3/3 | 0/3 |
| `INTENT-06` | 3/3 | 3/3 |
| `INTENT-09` | 3/3 | 3/3 |
| `INTENT-10` | 3/3 | 3/3 |
| `WIDGET-01` | 3/3 | 3/3 |
| `WIDGET-15` | 3/3 | 3/3 |
| `WIDGET-16` | 3/3 | 3/3 |
| `WIDGET-21` | 3/3 | 3/3 |

| Design | Trips | Median time per trip | Tokens in per trip | Tokens out per trip | Cost |
|---|---|---|---|---|---|
| team | 78 | 1.4 s | 4463 | 145 | $0.8095 |
| baseline | 78 | 2.9 s | 11254 | 260 | $1.9586 |

Note: the baseline's web search results go back into its model's context (through the MCP tool result), so its input tokens on web cases include them. The team's search step shows no result text to a model.

## Why runs failed

| Model | Design | Case | Script | Reason | Runs |
|---|---|---|---|---|---|
| claude-haiku-5-5 | team | `INTENT-09` | intent-09-with-children.json | no search was made | 3 |
| claude-haiku-5-5 | baseline | `BRIEF-01` | brief-01-vague-request.json | the run ended in an error | 3 |
| claude-haiku-5-5 | baseline | `BRIEF-02` | brief-02-budget-corrected.json | the run ended in an error | 2 |
| claude-haiku-5-5 | baseline | `BRIEF-03` | brief-03-london-which-airport.json | no which-one question with two or more options | 1 |
| claude-haiku-5-5 | baseline | `BRIEF-03` | brief-03-london-which-airport.json | the run ended in an error | 1 |
| claude-haiku-5-5 | baseline | `BRIEF-04` | brief-04-typed-code.json | no which-one question was offered before the typed answer | 2 |
| claude-haiku-5-5 | baseline | `INTENT-01` | intent-01-euros.json | not the not-yet answer for this intent | 3 |
| claude-haiku-5-5 | baseline | `INTENT-05` | intent-05-details-with-question.json | no search was sent | 2 |
| claude-haiku-5-5 | baseline | `INTENT-05` | intent-05-details-with-question.json | the run ended in an error | 1 |
| claude-haiku-5-5 | baseline | `INTENT-06` | intent-06-vague.json | the brief agent ran: a brief question was asked or a brief saved | 3 |
| claude-haiku-5-5 | baseline | `INTENT-09` | intent-09-with-children.json | no search was made | 1 |
| claude-haiku-5-5 | baseline | `WIDGET-01` | widget-01-brief-summary.json | the run ended in an error | 3 |
| claude-haiku-5-5 | baseline | `WIDGET-21` | widget-21-choices.json | no choices widget was shown | 2 |
| claude-haiku-5-5 | baseline | `WIDGET-21` | widget-21-choices.json | the run ended in an error | 1 |
| claude-sonnet-5-5 | baseline | `INTENT-05` | intent-05-details-with-question.json | no search was sent | 3 |
