"""Layover's guard: no LangSmith upload or trace export while decision 0016 is open.

Decision 0016 says step 2 sends nothing to LangSmith, and that its region, retention and terms are
checked before the first send. The template would upload `make eval` results whenever a
LANGSMITH_API_KEY is set (in the shell or the backend's dotenv file), so this forces both switches
off. The guard lifts only by a later decision that records 0016's check; then remove it, and the
`LANGSMITH_*` words in the `eval` and `record-llm` targets of mk/fastapi.mk.
"""

from __future__ import annotations

from collections.abc import MutableMapping


def lock_langsmith_off(environ: MutableMapping[str, str]) -> None:
    environ["LANGSMITH_TRACING"] = "false"
    environ["LANGSMITH_TEST_TRACKING"] = "false"
