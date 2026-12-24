# Layover's own targets for its agents (not from a template).

.PHONY: record-agents

record-agents: ## Record the agents' missing model answers (tests/agents, cassettes in backend/tests/agents/cassettes) with ANTHROPIC_API_KEY set: make record-agents [budget=0.50] [mode=once|rewrite]
	env -u LLM_EVAL LANGSMITH_TRACING=false LANGSMITH_TEST_TRACKING=false RECORD_AGENTS=1 LLM_DAILY_BUDGET_USD=$(or $(budget),0.50) $(LIVE) pytest tests/agents -m vcr --record-mode=$(or $(mode),once) -p no:randomly

.PHONY: eval-step2 eval-step3

eval-step2: ## Run the step 2 evaluations on the real models and write the report; the key comes only from the environment: ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY" make eval-step2 spent=<USD spent this calendar month, UTC; a run across the 1st starts a new month> [limit=<USD>] [case=ID,ID] (case= runs only those cases, for example case=BRIEF-02,WIDGET-01, and writes docs/evaluations/reports/build-2-cases.md, never the full-set build-2.md; dry=1 prints the size and estimate only; limit= is for the owner to raise: the owner's approval comes in conversation, so no check can enforce it, and the gateway's monthly limit is the hard stop; a killed run may leave its database container: docker ps --filter label=layover-eval=1)
	$(if $(dry),,@test -n "$$ANTHROPIC_API_KEY" || { echo 'set ANTHROPIC_API_KEY on this command'; exit 2; })
	$(if $(dry),,@test -n "$(spent)" || { echo 'set spent=<USD already spent this month>'; exit 2; })
	env LANGSMITH_TRACING=false LANGSMITH_TEST_TRACKING=false $(BACKEND) python -m app.evals.runner --step 2 --report ../docs/evaluations/reports/$(if $(case),build-2-cases,build-2).md $(if $(spent),--already-spent-usd $(spent)) $(if $(limit),--monthly-limit-usd $(limit)) $(if $(dry),--dry-run) $(foreach c,$(subst $(comma), ,$(case)),--case $(c))

eval-step3: ## Run the step 2 and 3 evaluations on the real models and write the report; the key comes only from the environment: ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY" make eval-step3 spent=<USD spent this calendar month, UTC; a run across the 1st starts a new month> [limit=<USD>] [case=ID,ID] (case= runs only those cases, for example case=PLACE-01,WIDGET-04, and writes docs/evaluations/reports/build-3-cases.md, never the full-set build-3.md; dry=1 prints the size and estimate only; limit= is for the owner to raise: the owner's approval comes in conversation, so no check can enforce it, and the gateway's monthly limit is the hard stop; a killed run may leave its database container: docker ps --filter label=layover-eval=1)
	$(if $(dry),,@test -n "$$ANTHROPIC_API_KEY" || { echo 'set ANTHROPIC_API_KEY on this command'; exit 2; })
	$(if $(dry),,@test -n "$(spent)" || { echo 'set spent=<USD already spent this month>'; exit 2; })
	env LANGSMITH_TRACING=false LANGSMITH_TEST_TRACKING=false $(BACKEND) python -m app.evals.runner --step 3 --report ../docs/evaluations/reports/$(if $(case),build-3-cases,build-3).md $(if $(spent),--already-spent-usd $(spent)) $(if $(limit),--monthly-limit-usd $(limit)) $(if $(dry),--dry-run) $(foreach c,$(subst $(comma), ,$(case)),--case $(c))
