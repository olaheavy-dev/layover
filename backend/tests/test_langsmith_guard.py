"""Decision 0016: no LangSmith upload or tracing in step 2, even with a key and LLM_EVAL=1."""

from __future__ import annotations

import os

from tests.langsmith_guard import lock_langsmith_off


def test_a_key_and_eval_mode_do_not_turn_uploads_on() -> None:
    environ = {
        "LLM_EVAL": "1",
        "LANGSMITH_API_KEY": "placeholder-key",
        "LANGSMITH_TRACING": "true",
        "LANGSMITH_TEST_TRACKING": "true",
    }
    lock_langsmith_off(environ)
    assert environ["LANGSMITH_TRACING"] == "false"
    assert environ["LANGSMITH_TEST_TRACKING"] == "false"


def test_the_test_process_has_both_switches_off() -> None:
    # tests/conftest.py applied the guard at import, before langsmith read the environment.
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert os.environ["LANGSMITH_TEST_TRACKING"] == "false"
