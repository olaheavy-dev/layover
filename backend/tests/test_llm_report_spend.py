"""The figures of the spend report (`app.llm.core.report.spend`), against PostgreSQL."""

from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.core.budget import LlmCall
from app.llm.core.report import SpendRow, spend

pytestmark = pytest.mark.anyio

# A day no other test writes, so only the rows below are counted.
DAY = date(2099, 1, 1)


def call(model: str, status: str, **figures: int) -> LlmCall:
    return LlmCall(
        id=uuid4(), day=DAY, model=model, status=status, reserved_micro_usd=2_000_000, **figures
    )


async def test_spend_adds_each_models_calls_cost_tokens_and_latency(
    db_session: AsyncSession,
) -> None:
    """Working: model "a" has two counted calls (the reserved one is left out), one of them
    failed. Cost 1,500,000 + 250,000 = 1,750,000 micro-USD = 1.75 USD; tokens in 100 + 50 = 150,
    out 40 + 0 = 40, reasoning 10 + 0 = 10. Latencies 100 and 300 ms, interpolated: p50 =
    100 + 0.5 x 200 = 200, p95 = 100 + 0.95 x 200 = 290. Model "b" has one call with no figures:
    its sums are 0 and it has no latency.
    Source: the rows written in this test; percentile_cont interpolates between the two nearest
    values (postgresql.org/docs/current/functions-aggregate.html).
    """
    db_session.add_all(
        [
            call(
                "a",
                "settled",
                cost_micro_usd=1_500_000,
                input_tokens=100,
                output_tokens=40,
                reasoning_tokens=10,
                latency_ms=100,
            ),
            call(
                "a",
                "failed",
                cost_micro_usd=250_000,
                input_tokens=50,
                output_tokens=0,
                reasoning_tokens=0,
                latency_ms=300,
            ),
            call("a", "reserved"),
            call("b", "failed"),
        ]
    )
    await db_session.flush()

    rows = await spend(db_session, since=DAY, by=["model"])

    assert rows == [
        SpendRow(("a",), 2, 1, 1.75, 150, 40, 10, 200, 290),
        SpendRow(("b",), 1, 1, 0.0, 0, 0, 0, None, None),
    ]
