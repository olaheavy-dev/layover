"""The exchange rate, from pounds to the place's currency (`app.sources.exchange_rate`)."""

from __future__ import annotations

from datetime import timedelta

from app.contract.common import SourceLabel
from app.contract.widgets.money import Money
from app.facts import OUTSIDE_LIMIT_S, FactContext, FactSource, no_params
from app.sources.exchange_rate import FRANKFURTER, money_for


def _unavailable(ctx: FactContext) -> Money:
    return Money(
        kind="money",
        state="error",
        country=ctx.place.country,
        sources=[SourceLabel(status="unavailable", source=FRANKFURTER)],
    )


async def _fetch(ctx: FactContext) -> Money:
    return await money_for(ctx.place, client=ctx.client, today=ctx.today)


SOURCE = FactSource(
    kind="money",
    needs_month=False,
    max_age=timedelta(days=1),
    timeout_s=OUTSIDE_LIMIT_S,
    params=no_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
