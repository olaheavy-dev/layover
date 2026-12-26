"""Settings from the environment (and backend/.env locally), read once per process.

Names are the upper-case field names with no prefix (APP_ENV, LOG_LEVEL, DATABASE_URL, ...).
Secrets are SecretStr so they never print in logs or tracebacks; .env.example lists every setting
with a safe value.
"""

from __future__ import annotations

import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The local development values (backend/compose/); production must set its own.
LOCAL_DATABASE_URL = "postgresql+psycopg://app:app@localhost:5432/app"
# The repository's shared sample files, found from this file and not from the working directory.
# Only a source checkout has them: the API image holds the installed package alone, so a
# deployment that serves samples must set SAMPLES_DIR.
DEFAULT_SAMPLES_DIR = Path(__file__).resolve().parents[3] / "schemas" / "samples"
# Where `make guide-model` puts the model in a source checkout; the image sets GUIDE_MODEL_DIR.
DEFAULT_GUIDE_MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "bge-small-en-v1.5"


# The kinds /privacy says are replaced before a message leaves (frontend/src/app/privacy/page.tsx,
# claim 7): the default, and the least production accepts.
_NAMED_ON_PRIVACY = "EMAIL,PHONE,NINO,IBAN,SORT_CODE,ACCOUNT,CARD,NHS,DOB"


class Settings(BaseSettings):
    # ENV_FILE="" turns the file off: the tests set it before any app code loads, so a
    # developer's backend/.env (real keys included) never reaches them.
    # hide_input_in_errors: a validation error must never echo the raw input, which may hold a key.
    model_config = SettingsConfigDict(
        env_file=os.environ.get("ENV_FILE", ".env") or None,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    app_env: Literal["local", "test", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # JSON logs in production; readable console logs everywhere else.
    log_json: bool = False
    # Largest request body the API reads, in bytes; larger ones get a 413.
    # Large files should not come through the API.
    max_request_bytes: int = Field(default=1_048_576, gt=0)
    # Interactive API docs at /docs. Unset means on everywhere except production.
    docs_enabled: bool | None = None

    # Where the sample widget and trip files are (schemas/samples in the repository).
    samples_dir: Path = DEFAULT_SAMPLES_DIR

    # Search stored guides by meaning as well as by text, with a model that runs in this process
    # (app/guides/vectors.py, issue #437). Off by default: it costs memory on the server.
    guide_vectors: bool = False
    # The model's files. Nothing is downloaded while the app runs.
    guide_model_dir: Path = DEFAULT_GUIDE_MODEL_DIR

    # SQLAlchemy URL with the psycopg 3 driver. The default matches the local db in
    # backend/compose/db/compose.yaml.
    database_url: SecretStr = SecretStr(LOCAL_DATABASE_URL)
    # Connections per process: keep pool_size + max_overflow times the worker count under
    # Postgres's max_connections.
    db_pool_size: int = 5
    db_max_overflow: int = 10
    # Server-side limits on every connection: a runaway query, or a transaction left open while
    # the request waits on something else, is cut off instead of holding a connection (and its
    # locks) indefinitely. Milliseconds.
    db_statement_timeout_ms: int = Field(default=30_000, gt=0)
    db_idle_in_transaction_timeout_ms: int = Field(default=60_000, gt=0)

    # Browser origins allowed to call the API (CORS), e.g. ["https://app.example.com"]. Empty
    # means none: same-origin and server-to-server calls only.
    cors_origins: list[str] = []
    # Host headers the API answers to, e.g. ["api.example.com"]; ["*"] accepts any.
    allowed_hosts: list[str] = ["*"]

    # Commission (partner links and the earnings dashboard) stays off until the owner switches it
    # on; see the "Commission is built but switched off" row in docs/decisions/README.md#register.
    commission_enabled: bool = False

    # The model the gateway calls, "provider:model id", with its prices in app/llm/prices.py. The
    # template has no default (models and prices change) and the gateway refuses to start without
    # one; Layover sets defaults so the app, compose, the app host and the e2e server start.
    # Layover's choice (build plan 2): the gateway's model and the default of the two agent models
    # below. LLM_MODEL still overrides it.
    llm_model: str | None = "anthropic:claude-haiku-5-5"
    # The embedding model gateway.embeddings() calls, "openai:model id", priced in
    # app/llm/prices.py EMBEDDING_PRICES. OpenAI only (Anthropic has no embeddings), so it needs
    # OPENAI_API_KEY whichever provider LLM_MODEL names. 1,536 dimensions, as the models use.
    # Layover sends it no text (guide search makes its own vectors, `guide_vectors`); the gateway
    # still needs a priced name to start, and gives embeddings a 503 without OPENAI_API_KEY.
    embedding_model: str | None = "openai:text-embedding-3-small"
    # Read by the gateway only; the provider's own variable names, so the usual secret works.
    anthropic_api_key: SecretStr | None = None
    # Layover's agents (build plan 2). Bare Anthropic model IDs, never literals in agent code; each
    # must be priced in app/llm/prices.py under "anthropic:<id>".
    classifier_model: str = "claude-haiku-5-5"
    brief_model: str = "claude-haiku-5-5"
    research_model: str = "claude-haiku-5-5"
    # The evaluations run every case on this model too, for the side-by-side report (owner, 29 Nov
    # 2026). Never used by the website.
    comparison_model: str = "claude-sonnet-5-5"
    # Layover's own monthly limit on model spending for development and evaluation runs, summed
    # over the gateway's daily totals for the UTC month (owner, 29 Nov 2026: "$20 a month"). The
    # gateway's daily budget (LLM_DAILY_BUDGET_USD) still applies inside it. A call that would
    # start past it is refused before it is sent (app/agents/models.py).
    llm_monthly_budget_usd: Decimal = Field(default=Decimal("20"), gt=0)
    # Where the chat's replies come from: "agents" (the supervisor and its model calls) or
    # "scripted" (the same agents on a scripted model, from app/llm/maf/scripted_replies.json, for
    # the website's end-to-end tests, which must never spend money on model calls). Unset: the
    # agents in production, scripted everywhere else, so a developer opts in to paid calls with
    # CHAT_REPLIES=agents. Production refuses "scripted".
    chat_replies: Literal["agents", "scripted"] | None = None
    # Which design answers a chat message: "team" (the supervisor and its agents) or "baseline" (one
    # agent with the same tools, app/agents/baseline.py), which only the evaluations set so the two
    # can be compared (decision 0012). Production refuses "baseline"; so does CHAT_REPLIES=scripted.
    agent_design: Literal["team", "baseline"] = "team"
    # The web-search step's key (Tavily); without it the step is unavailable.
    tavily_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    # Most output tokens per call; the budget reserves for this many.
    llm_max_tokens: int = Field(default=1024, gt=0)
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    # The provider SDK's retries (rate limits, overload, connection errors): the only retry layer.
    llm_max_retries: int = Field(default=2, ge=0)
    # Model spend allowed per UTC day across every process; calls past it get a 503.
    llm_daily_budget_usd: Decimal = Field(default=Decimal("5"), gt=0)
    # Each user's share of a day, for calls tagged with their id (Gateway.call_config). Unset
    # means no per-user cap; set it whenever users can trigger model calls, so one caller can't
    # spend the whole day's budget.
    llm_user_daily_budget_usd: Decimal | None = Field(default=None, gt=0)
    # Most model calls an agent may make in one run. The last one is made without tools, so the
    # model writes a final answer (app/llm/core/steps.py). The old AGENT_MAX_STEPS counted
    # LangGraph steps: its default of 25 allowed 13 calls.
    agent_max_model_calls: int = Field(default=13, gt=0)

    # LangSmith tracing of model calls over OpenTelemetry (app/llm/maf/tracing.py): MAF's spans
    # and the gateway's llm.call span, never message text. Never on in tests.
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str | None = None
    # The OpenTelemetry endpoint, without /v1/traces; the US region's by default.
    langsmith_endpoint: str | None = None
    # Share of traces sent, 0 to 1: production rarely needs every call.
    langsmith_tracing_sampling_rate: float = Field(default=1.0, ge=0, le=1)
    # MAF's switch for putting prompts, answers and tool arguments in spans. It must stay off
    # while redaction is on (the app refuses to start otherwise): spans would hold the text
    # redaction keeps from the provider.
    enable_sensitive_data: bool = False
    # Personal-data redaction (#78, docs/decisions/0006): before a request goes to the model
    # provider, contact, bank and ID numbers in common formats and the values the app names
    # (`redaction_scope`) are replaced by placeholders, and put back in the answer. Not complete,
    # and not anonymisation. "off" sends text as it is and records no count. With it on, the text
    # sent for embeddings is cleaned one way.
    llm_redaction: Literal["on", "off"] = "on"
    # The detector kinds to run, from app/llm/redaction_rules.py (comma separated). A name no
    # detector has stops the app starting.
    llm_redact_kinds: str = _NAMED_ON_PRIVACY

    @model_validator(mode="before")
    @classmethod
    def no_removed_agent_max_steps(cls, data: Any) -> Any:
        """Refuse to start while the old AGENT_MAX_STEPS is set (environment or backend/.env):
        keeping its number would silently change what it limits (steps became model calls)."""
        # Environment names are matched as Settings matches them: without regard to case (this
        # class sets no env_prefix and is not case_sensitive), so agent_max_steps=5 counts too.
        if "agent_max_steps" in {name.casefold() for name in os.environ} or (
            isinstance(data, dict) and "agent_max_steps" in {str(k).casefold() for k in data}
        ):
            raise ValueError(
                "AGENT_MAX_STEPS was replaced by AGENT_MAX_MODEL_CALLS. Delete AGENT_MAX_STEPS "
                "from backend/.env and from every environment the app runs in. The old value V "
                "allowed ceil(V / 2) model calls (25 allowed 13); the new setting counts model "
                "calls and defaults to 13, so set it only to change that."
            )
        return data

    @model_validator(mode="after")
    def no_langsmith_uploads(self) -> Settings:
        """Refuse to start with LangSmith tracing on: decision 0016 keeps uploads off, and only a
        later decision lifts it (tests and make targets already force it off)."""
        if self.langsmith_tracing:
            raise ValueError(
                "LANGSMITH_TRACING is on: decision 0016 keeps LangSmith uploads off until a later "
                "decision lifts it. Set LANGSMITH_TRACING=false."
            )
        return self

    @model_validator(mode="after")
    def no_sensitive_spans_with_redaction(self) -> Settings:
        """Refuse to start with MAF's sensitive data capture on while redaction is on (the
        founder's decision on #35): spans would record the prompts, answers and tool arguments
        that redaction keeps from the provider, in the clear."""
        if self.enable_sensitive_data and self.llm_redaction == "on":
            raise ValueError(
                "ENABLE_SENSITIVE_DATA is on while LLM_REDACTION is on: spans would record the "
                "text redaction keeps from the provider. Turn ENABLE_SENSITIVE_DATA off (or, only "
                "where no personal data is sent, turn LLM_REDACTION off)."
            )
        return self

    @model_validator(mode="after")
    def no_local_defaults_in_production(self) -> Settings:
        """Refuse to start in production on the local development credentials: a missing secret
        would otherwise boot the app against localhost, or leave a known key live."""
        if self.app_env != "production":
            return self
        problems = []
        if self.database_url.get_secret_value() == LOCAL_DATABASE_URL:
            problems.append("DATABASE_URL is the local default")
        if self.chat_replies == "scripted":
            problems.append("CHAT_REPLIES=scripted answers from a script, never real replies")
        if self.agent_design == "baseline":
            problems.append("AGENT_DESIGN=baseline is for the evaluations only")
        if self.llm_redaction == "off":
            problems.append("LLM_REDACTION=off sends personal details to the model provider")
        given = {name.strip() for name in self.llm_redact_kinds.split(",")}
        if missing := [kind for kind in _NAMED_ON_PRIVACY.split(",") if kind not in given]:
            problems.append(
                f"LLM_REDACT_KINDS leaves out {', '.join(missing)}, which /privacy says are "
                "replaced"
            )
        if problems:
            raise ValueError("production settings: " + "; ".join(problems))
        return self

    @model_validator(mode="after")
    def baseline_needs_real_replies(self) -> Settings:
        """The scripted replies hold no entry for the baseline's agent, so every message would
        fail. Refuse the pair at start-up instead."""
        if self.agent_design == "baseline" and self.chat_mode == "scripted":
            raise ValueError(
                "AGENT_DESIGN=baseline needs CHAT_REPLIES=agents: the scripted replies have no "
                "entries for the baseline. Set CHAT_REPLIES=agents (it makes paid model calls)."
            )
        return self

    @property
    def chat_mode(self) -> Literal["agents", "scripted"]:
        """Where the chat's replies come from (see `chat_replies`)."""
        if self.chat_replies is not None:
            return self.chat_replies
        return "agents" if self.app_env == "production" else "scripted"

    @property
    def docs_on(self) -> bool:
        return self.app_env != "production" if self.docs_enabled is None else self.docs_enabled


@lru_cache
def get_settings() -> Settings:
    return Settings()
