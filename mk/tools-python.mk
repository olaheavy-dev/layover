# Project setting (not a template layer). The base Makefile includes mk/*.mk.
# The Python that runs tools/: the version pinned in .python-version, through uv, never the
# machine's own python3, which may be older (3.11 on the agent sandbox, 3.12 in CI) (#173).
# --no-project: the tools use the standard library only, so no project environment is needed.
TOOLS_PYTHON = uv run --quiet --no-project --python $(shell cat .python-version) python3
