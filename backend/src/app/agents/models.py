"""The model gateways Layover's agents call, one per model, and the monthly spending limit.

The template's gateway (app/llm/maf/gateway.py) calls one model, LLM_MODEL, and keeps a budget per
UTC day (LLM_DAILY_BUDGET_USD). Layover's agents name their models in settings (the classifier,
the brief agent, the research agent, and the evaluations' comparison model), so this module builds
one gateway per model, each priced in app/llm/prices.py, all recording into the same budget
tables.

The owner's limit is $20 a month (build plan 2, "Spending"), which a daily budget can't hold alone.
`AgentModels.gateway(role)` checks the month before it hands out a gateway: the spend of every
UTC day this month (reserved and settled, from `llm_spend_day`, the gateway's own ledger) must be
under LLM_MONTHLY_BUDGET_USD, or the call is refused with a 503 before anything is sent. It also
lowers the gateway's daily cap to what the month has left, so the gateway's own atomic reservation
refuses a call that would cross the monthly line. Anthropic's console limit, set by the owner, is
the backstop: only the console knows the true bill.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Literal

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth import User
from app.llm.core.budget import LlmSpendDay, utc_today
from app.llm.core.prices import MICRO_USD
from app.llm.maf import scripted
from app.llm.maf.gateway import Gateway
from app.problems import Problem
from app.settings import Settings

log = structlog.get_logger()

Role = Literal["classifier", "brief", "research", "comparison"]

# Layover has no accounts (register, 19 Nov 2026): every call is tagged with this one subject.
ANONYMOUS = User(id="anonymous")


class MonthlyBudgetExhausted(Problem):
    """Layover's monthly model budget is used up: no model call is sent until next month."""

    def __init__(self, today: date) -> None:
        first_of_next = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        midnight = datetime.combine(first_of_next, datetime.min.time(), UTC)
        seconds = max(1, int((midnight - datetime.now(UTC)).total_seconds()))
        super().__init__(
            503,
            detail="The monthly model budget is used up. Try again next month.",
            headers={"Retry-After": str(seconds)},
        )


async def month_spend(session: AsyncSession, today: date) -> tuple[int, int]:
    """The spend so far this UTC month and today, in micro-USD (reserved and settled).

    One statement, so both totals come from one snapshot: read apart, another chat's reservation
    could land between them and make today look larger than the month allows for (Codex round 1).
    """
    first = today.replace(day=1)
    row = (
        await session.execute(
            select(
                func.coalesce(func.sum(LlmSpendDay.committed_micro_usd), 0),
                func.coalesce(
                    func.sum(LlmSpendDay.committed_micro_usd).filter(LlmSpendDay.day == today), 0
                ),
            ).where(LlmSpendDay.day >= first, LlmSpendDay.day <= today)
        )
    ).one()
    return int(row[0]), int(row[1])


class AgentModels:
    """One gateway per model, built on first use, under the monthly limit."""

    def __init__(
        self,
        settings: Settings,
        sessionmaker: Callable[[], async_sessionmaker[AsyncSession]],
        *,
        today: Callable[[], date] = utc_today,
    ) -> None:
        self._settings = settings
        self._sessionmaker = sessionmaker
        self.today = today  # replaced in tests
        self.monthly_cap = int(settings.llm_monthly_budget_usd * MICRO_USD)
        self.daily_cap = int(settings.llm_daily_budget_usd * MICRO_USD)
        self._gateways: dict[str, Gateway] = {}
        if settings.chat_mode == "scripted":
            # Said once at start-up, so a developer never mistakes these for real replies.
            log.info("chat_replies_scripted")

    def model_of(self, role: Role) -> str:
        """The gateway model name, "anthropic:<id>", for a role."""
        bare = {
            "classifier": self._settings.classifier_model,
            "brief": self._settings.brief_model,
            "research": self._settings.research_model,
            "comparison": self._settings.comparison_model,
        }[role]
        return f"anthropic:{bare}"

    def _gateway_for(self, model: str) -> Gateway:
        gateway = self._gateways.get(model)
        if gateway is None:
            gateway = Gateway(
                self._settings.model_copy(update={"llm_model": model}), self._sessionmaker
            )
            gateway.meter.today = self.today
            if self._settings.chat_mode == "scripted":
                # The scripted client goes where the provider's would, inside the gateway's chain.
                scripted.install(gateway)
            self._gateways[model] = gateway
        return gateway

    async def gateway(self, role: Role) -> Gateway:
        """The role's gateway, once the month has room. Raises MonthlyBudgetExhausted (503)."""
        gateway = self._gateway_for(self.model_of(role))
        today = self.today()
        async with self._sessionmaker()() as session:
            spent_month, spent_today = await month_spend(session, today)
        left = self.monthly_cap - spent_month
        if left <= 0:
            log.warning("llm_monthly_budget_exhausted", spent_micro_usd=spent_month)
            raise MonthlyBudgetExhausted(today)
        # Today may add at most what the month has left: the gateway's reservation is atomic, so
        # a call whose reservation would cross the month's line is refused before it is sent.
        gateway.meter.cap = min(self.daily_cap, spent_today + left)
        return gateway

    async def aclose(self) -> None:
        for gateway in self._gateways.values():
            await gateway.aclose()
        self._gateways.clear()
