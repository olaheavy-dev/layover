# Layover's own targets for its agents (not from a template).

.PHONY: record-agents

record-agents: ## Record the agents' missing model answers (tests/agents, cassettes in backend/tests/agents/cassettes) with ANTHROPIC_API_KEY set: make record-agents [budget=0.50] [mode=once|rewrite]
	env -u LLM_EVAL LANGSMITH_TRACING=false LANGSMITH_TEST_TRACKING=false RECORD_AGENTS=1 LLM_DAILY_BUDGET_USD=$(or $(budget),0.50) $(LIVE) pytest tests/agents -m vcr --record-mode=$(or $(mode),once) -p no:randomly
