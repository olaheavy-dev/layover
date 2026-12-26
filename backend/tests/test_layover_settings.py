"""Layover's own model settings (build plan 2, task 1): the agent model IDs, the keys, and that a
default model has a price. The template's LLM_* settings are tested in test_llm_settings.py."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from app.llm import prices
from app.settings import Settings


def test_model_ids_default_to_haiku(monkeypatch: pytest.MonkeyPatch) -> None:
    # Source: the build plan's "Models" constraint (owner, 29 Nov 2026): the classifier and the
    # brief agent run on claude-haiku-5-5. (The suite's fixture sets LLM_MODEL; unset it to see
    # the default.)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.classifier_model == "claude-haiku-5-5"
    assert settings.brief_model == "claude-haiku-5-5"
    assert settings.llm_model == "anthropic:claude-haiku-5-5"


def test_the_default_models_are_priced(monkeypatch: pytest.MonkeyPatch) -> None:
    # An unpriced model stops the gateway starting, so each default needs an entry.
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.llm_model in prices.PRICES
    assert f"anthropic:{settings.classifier_model}" in prices.PRICES
    assert f"anthropic:{settings.brief_model}" in prices.PRICES
    assert settings.embedding_model in prices.EMBEDDING_PRICES


def test_keys_are_secret() -> None:
    settings = Settings(
        _env_file=None,
        anthropic_api_key=SecretStr("sk-ant-visible-if-leaked"),
        tavily_api_key=SecretStr("tvly-visible-if-leaked"),
    )
    assert "visible-if-leaked" not in repr(settings)
    assert "visible-if-leaked" not in repr(settings.anthropic_api_key)
    assert "visible-if-leaked" not in repr(settings.tavily_api_key)
    assert settings.tavily_api_key is not None
    assert settings.tavily_api_key.get_secret_value() == "tvly-visible-if-leaked"


def test_keys_are_unset_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    settings = Settings(_env_file=None)
    assert settings.anthropic_api_key is None
    assert settings.tavily_api_key is None


def test_langsmith_tracing_is_refused() -> None:
    # Decision 0016: LangSmith uploads stay off until a later decision lifts it.
    with pytest.raises(ValueError, match="0016"):
        Settings(_env_file=None, langsmith_tracing=True)
    assert Settings(_env_file=None).langsmith_tracing is False


def test_unset_is_scripted_outside_production_and_agents_in_production() -> None:
    """Model calls cost money, so outside production the agents run only when asked for."""
    with_key = Settings(_env_file=None, anthropic_api_key=SecretStr("sk-ant-x"))
    assert with_key.chat_mode == "scripted"
    assert Settings(_env_file=None, chat_replies="agents").chat_mode == "agents"
    assert (
        Settings(
            _env_file=None,
            app_env="production",
            database_url=SecretStr("postgresql+psycopg://a:b@db.internal/app"),
        ).chat_mode
        == "agents"
    )


def test_production_refuses_scripted() -> None:
    with pytest.raises(ValueError, match="CHAT_REPLIES"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url=SecretStr("postgresql+psycopg://a:b@db.internal/app"),
            chat_replies="scripted",
        )


def test_samples_is_rejected() -> None:
    with pytest.raises(ValueError, match="chat_replies"):
        Settings(_env_file=None, chat_replies="samples")


def test_agent_design_is_the_team_unless_asked() -> None:
    assert Settings(_env_file=None).agent_design == "team"
    settings = Settings(_env_file=None, agent_design="baseline", chat_replies="agents")
    assert settings.agent_design == "baseline"


def test_baseline_with_scripted_replies_is_refused() -> None:
    """The scripted replies have no entries for the baseline: every message would fail."""
    with pytest.raises(ValueError, match="CHAT_REPLIES=agents"):
        Settings(_env_file=None, agent_design="baseline", chat_replies="scripted")
    with pytest.raises(ValueError, match="CHAT_REPLIES=agents"):  # unset means scripted here
        Settings(_env_file=None, agent_design="baseline", app_env="test")


def test_production_refuses_baseline() -> None:
    """Review Focus 2: the baseline is for the evaluations only, never for travellers."""
    with pytest.raises(ValueError, match="AGENT_DESIGN"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url=SecretStr("postgresql+psycopg://a:b@db.internal/app"),
            agent_design="baseline",
        )


def test_production_refuses_redaction_off() -> None:
    """/privacy says common contact, bank and ID details are replaced before a message goes to
    Anthropic (#381)."""
    with pytest.raises(ValueError, match="LLM_REDACTION"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url=SecretStr("postgresql+psycopg://a:b@db.internal/app"),
            llm_redaction="off",
        )
    assert Settings(_env_file=None, llm_redaction="off").llm_redaction == "off"


@pytest.mark.parametrize(
    "left_out",
    ["EMAIL", "PHONE", "NINO", "IBAN", "SORT_CODE", "ACCOUNT", "CARD", "NHS", "DOB"],
)
def test_production_refuses_a_redaction_kind_left_out(left_out: str) -> None:
    """/privacy names email addresses, phone numbers, bank and card numbers, National Insurance
    and NHS numbers and dates of birth as replaced (bank numbers: IBAN, sort code, account)."""
    kinds = ["EMAIL", "PHONE", "NINO", "IBAN", "SORT_CODE", "ACCOUNT", "CARD", "NHS", "DOB"]
    given = ",".join(kind for kind in kinds if kind != left_out)
    url = SecretStr("postgresql+psycopg://a:b@db.internal/app")
    with pytest.raises(ValueError, match=left_out):
        Settings(_env_file=None, app_env="production", database_url=url, llm_redact_kinds=given)
    assert Settings(_env_file=None, llm_redact_kinds=given).llm_redact_kinds == given
    every = " , ".join(reversed(kinds))
    Settings(_env_file=None, app_env="production", database_url=url, llm_redact_kinds=every)
