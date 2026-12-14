# Project setting (not a template layer). The base Makefile includes mk/*.mk.
# The Python that runs tools/: the version pinned in .python-version, through uv, never the
# machine's own python3, which may be older (3.11 on the agent sandbox, 3.12 in CI) (#173).
# --no-project: the tools use the standard library only, so no project environment is needed.
# Run make from the repository root, as for every target: from backend/, uv would pick up its .venv.
# $(shell cat), not $(file <...): $(file) needs GNU Make 4, and macOS ships GNU Make 3.81 (#338).
PINNED_PYTHON := $(strip $(shell cat .python-version 2>/dev/null))
ifeq ($(PINNED_PYTHON),)
$(error .python-version is missing or empty: it pins the Python that runs tools/)
endif
TOOLS_PYTHON = uv run --quiet --no-project --python $(PINNED_PYTHON) python3
