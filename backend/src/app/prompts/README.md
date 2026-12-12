# Prompts

One Markdown file per prompt, loaded with `app.llm.maf.prompts.load_prompt("<file name without .md>")`.
The file's content hash is the prompt's version: it is stored with each call's cost and tagged on its
LangSmith trace. Change a prompt in a pull request like any other code, and re-record the cassettes of
the tests that send it. Which make target records which cassettes: `make record-agents` records the
agents' (`tests/agents/`, Anthropic key), and `make record-llm` records only the template's own
(`tests/cassettes/`, the models pinned in `tests/models.py`); `make record-llm` leaves the agents'
tests out of its run.
