"""One gateway per model, and Layover's monthly limit on model spending (build plan 2, Task 9
step 2: "$20 a month", owner, 29 Nov 2026)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from mcp.server.mcpserver import MCPServer
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.models import AgentModels, MonthlyBudgetExhausted, month_spend
from app.llm.core.budget import LlmSpendDay
from app.settings import Settings

pytestmark = pytest.mark.anyio

TODAY = date(2026, 1, 8)


async def spent(db_session: AsyncSession, **days: int) -> None:
    for day, micro_usd in days.items():
        db_session.add(LlmSpendDay(day=date.fromisoformat(day), committed_micro_usd=micro_usd))
    await db_session.flush()


async def test_month_spend_counts_this_month_only(db_session: AsyncSession) -> None:
    """Working: 2026-01-02 (3,000,000) + 2026-01-08 (500,000) = 3,500,000 micro-USD this month;
    2025-12-31 is last month and 2026-01-09 is after today. Source: the rows this test writes."""
    await spent(
        db_session,
        **{"2025-12-31": 9_000_000, "2026-01-02": 3_000_000, "2026-01-08": 500_000},
        **{"2026-01-09": 7_000_000},
    )
    assert await month_spend(db_session, TODAY) == (3_500_000, 500_000)


async def test_classifier_and_brief_share_the_haiku_gateway(models: AgentModels) -> None:
    classifier = await models.gateway("classifier")
    brief = await models.gateway("brief")
    comparison = await models.gateway("comparison")
    assert classifier is brief
    assert comparison is not classifier
    assert classifier.name == "anthropic:claude-haiku-5-5"
    assert comparison.name == "anthropic:claude-sonnet-5-5"


async def test_a_used_up_month_refuses_before_any_call(
    models: AgentModels, db_session: AsyncSession
) -> None:
    """Working: the limit is $20 = 20,000,000 micro-USD (LLM_MONTHLY_BUDGET_USD's default); this
    month already holds 15,000,000 + 5,000,000 = 20,000,000, so nothing is left.
    Source: the owner's "$20 a month" (build plan 2, Spending)."""
    await spent(db_session, **{"2026-01-01": 15_000_000, "2026-01-08": 5_000_000})
    with pytest.raises(MonthlyBudgetExhausted) as refused:
        await models.gateway("classifier")
    assert refused.value.status == 503
    assert "monthly" in (refused.value.detail or "")


async def test_today_may_spend_only_what_the_month_has_left(
    models: AgentModels, db_session: AsyncSession
) -> None:
    """Working: limit 20,000,000; month so far 19,000,000 (18,600,000 on 2 Jan + 400,000 today),
    so 1,000,000 is left, and today's cap is 400,000 + 1,000,000 = 1,400,000 micro-USD, below the
    daily budget of $5 = 5,000,000. Source: the settings' defaults and the rows written here."""
    await spent(db_session, **{"2026-01-02": 18_600_000, "2026-01-08": 400_000})
    gateway = await models.gateway("brief")
    assert gateway.meter.cap == 1_400_000


async def test_the_daily_budget_still_applies_when_the_month_has_room(
    models: AgentModels,
) -> None:
    """Working: nothing spent, so the month allows 20,000,000, more than the day's 5,000,000; the
    cap stays the day's. Source: LLM_DAILY_BUDGET_USD's default ($5)."""
    gateway = await models.gateway("classifier")
    assert gateway.meter.cap == 5_000_000


def test_the_monthly_limit_defaults_to_twenty_dollars() -> None:
    assert Settings(_env_file=None).llm_monthly_budget_usd == 20


@pytest.mark.block_network
async def test_the_classifier_checks_the_month_before_its_call(
    models: AgentModels, db_session: AsyncSession
) -> None:
    """Working: 20,000,000 micro-USD spent this month = the $20 limit, so nothing is sent (the
    network is blocked: a call would fail differently). Source: build plan 2, Spending."""
    from app.agents.classifier import classify

    await spent(db_session, **{"2026-01-08": 20_000_000})
    with pytest.raises(MonthlyBudgetExhausted):
        await classify("A week in Lisbon", [], models=models)


@pytest.mark.block_network
async def test_the_brief_agent_checks_the_month_before_its_call(
    models: AgentModels, db_session: AsyncSession, server: MCPServer
) -> None:
    """Working: as above, 20,000,000 of 20,000,000 micro-USD used. Source: build plan 2."""
    from app.agents.brief import extract
    from app.brief.state import BriefState

    await spent(db_session, **{"2026-01-08": 20_000_000})
    with pytest.raises(MonthlyBudgetExhausted):
        await extract("From Manchester", BriefState(), None, models=models, server=server)


async def test_the_month_and_the_day_come_from_one_snapshot(
    models: AgentModels, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Codex round 1 (comment 4754754048): a reservation made by another chat between reading the
    month's total and today's must not loosen today's cap.

    Working: limit 20,000,000 micro-USD; before the check, the month holds 19,000,000 (all on 2 Jan)
    and today 0, so 1,000,000 is left and today's cap is 0 + 1,000,000 = 1,000,000. A concurrent
    1,000,000 reservation today, landing after the first read: two separate reads see a month of
    19,000,000 but a day of 1,000,000, so the cap would be 1,000,000 + 1,000,000 = 2,000,000 and
    the month could reach 21,000,000. One snapshot gives (19,000,000, 0) and the cap 1,000,000.
    Source: the owner's "$20 a month" (build plan 2, Spending); the rows written here.
    """
    from sqlalchemy import update

    await spent(db_session, **{"2026-01-02": 19_000_000, "2026-01-08": 0})
    originals: dict[str, Any] = {"scalar": AsyncSession.scalar, "execute": AsyncSession.execute}
    state = {"reads": 0, "writing": False}

    def interleaved(name: str):  # type: ignore[no-untyped-def]
        async def call(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            result = await originals[name](self, *args, **kwargs)
            if not state["writing"] and state["reads"] == 0:
                state["reads"] += 1
                state["writing"] = True
                await originals["execute"](
                    db_session,
                    update(LlmSpendDay)
                    .where(LlmSpendDay.day == date(2026, 1, 8))
                    .values(committed_micro_usd=LlmSpendDay.committed_micro_usd + 1_000_000),
                )
                state["writing"] = False
            return result

        return call

    monkeypatch.setattr(AsyncSession, "scalar", interleaved("scalar"))
    monkeypatch.setattr(AsyncSession, "execute", interleaved("execute"))
    gateway = await models.gateway("classifier")
    assert gateway.meter.cap == 1_000_000
