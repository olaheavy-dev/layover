"""The exchange rate. Unavailable until #433 adds the Frankfurter source."""

from __future__ import annotations

from datetime import timedelta

from app.contract.common import SourceLabel
from app.contract.widgets.money import Money
from app.facts import OUTSIDE_LIMIT_S, FactContext, FactSource, no_params

SOURCE_NAME = "Frankfurter"


def _unavailable(ctx: FactContext) -> Money:
    return Money(
        kind="money",
        state="error",
        country=ctx.place.country,
        sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
    )


async def _fetch(ctx: FactContext) -> Money:
    return _unavailable(ctx)


SOURCE = FactSource(
    kind="money",
    needs_month=False,
    max_age=timedelta(days=1),
    timeout_s=OUTSIDE_LIMIT_S,
    params=no_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
