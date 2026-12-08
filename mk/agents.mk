# Layover's own targets for its agents (not from a template).

.PHONY: record-agents

record-agents: ## Record the agents' missing model answers (tests/agents, cassettes in backend/tests/agents/cassettes) with ANTHROPIC_API_KEY set: make record-agents [budget=0.50] [mode=once|rewrite]
	env -u LLM_EVAL LANGSMITH_TRACING=false LANGSMITH_TEST_TRACKING=false RECORD_AGENTS=1 LLM_DAILY_BUDGET_USD=$(or $(budget),0.50) $(LIVE) pytest tests/agents -m vcr --record-mode=$(or $(mode),once) -p no:randomly

.PHONY: eval-step2

eval-step2: ## Run the step 2 evaluations on the real models and write the report; the key comes only from the environment: ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY" make eval-step2 [spent=0] (add dry=1 to print the size and estimate only)
	$(if $(dry),,@test -n "$$ANTHROPIC_API_KEY" || { echo 'set ANTHROPIC_API_KEY on this command'; exit 2; })
	env LANGSMITH_TRACING=false LANGSMITH_TEST_TRACKING=false $(BACKEND) python -m app.evals.runner --step 2 --report ../docs/evaluations/reports/build-2.md --already-spent-usd $(or $(spent),0) $(if $(dry),--dry-run)
