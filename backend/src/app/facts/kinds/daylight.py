"""Sunrise, sunset and day length, calculated (`app.sources.daylight`)."""

from __future__ import annotations

from app.contract.common import SourceLabel
from app.contract.widgets.daylight import Daylight
from app.facts import CALCULATION_LIMIT_S, FactContext, FactSource, clock_params, travel
from app.sources import daylight
from app.sources.facts_point import facts_point


def _unavailable(ctx: FactContext) -> Daylight:
    when = travel(ctx)
    return Daylight(
        kind="daylight",
        state="error",
        place=ctx.place.name,
        day=when.day,
        dates_set=when.dates_set,
        measured_at=facts_point(ctx.place)[1],
        sources=[SourceLabel(status="unavailable", source=daylight.SOURCE)],
    )


async def _fetch(ctx: FactContext) -> Daylight:
    return daylight.daylight(ctx.place, travel(ctx))


SOURCE = FactSource(
    kind="daylight",
    needs_month=True,
    max_age=None,
    timeout_s=CALCULATION_LIMIT_S,
    params=clock_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
