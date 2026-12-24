"""The clock difference from the UK, calculated (`app.sources.time_difference`)."""

from __future__ import annotations

from app.contract.common import SourceLabel
from app.contract.widgets.time_difference import TimeDifference
from app.facts import CALCULATION_LIMIT_S, FactContext, FactSource, clock_params, travel
from app.sources import time_difference
from app.sources.facts_point import facts_point


def _unavailable(ctx: FactContext) -> TimeDifference:
    when = travel(ctx)
    return TimeDifference(
        kind="time_difference",
        state="error",
        place=ctx.place.name,
        on_date=when.day,
        dates_set=when.dates_set,
        measured_at=facts_point(ctx.place)[1],
        sources=[SourceLabel(status="unavailable", source=time_difference.installed_source())],
    )


async def _fetch(ctx: FactContext) -> TimeDifference | None:
    return time_difference.time_difference(ctx.place, travel(ctx))


SOURCE = FactSource(
    kind="time_difference",
    needs_month=True,
    max_age=None,
    timeout_s=CALCULATION_LIMIT_S,
    params=clock_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
