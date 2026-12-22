"""Typical sea temperature. Unavailable until #432 adds the Open-Meteo Marine source."""

from __future__ import annotations

from datetime import timedelta

from app.contract.common import SourceLabel
from app.contract.widgets.sea_conditions import SeaConditions
from app.facts import FactContext, FactSource, month_params, travel
from app.sources.facts_point import NO_POSITION, facts_point

SOURCE_NAME = "Open-Meteo Marine"


def _unavailable(ctx: FactContext) -> SeaConditions:
    return SeaConditions(
        kind="sea_conditions",
        state="error",
        place=ctx.place.name,
        month=travel(ctx).month,
        measured_at=facts_point(ctx.place)[1],
        sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
    )


async def _fetch(ctx: FactContext) -> SeaConditions:
    if facts_point(ctx.place)[0] is None:
        return SeaConditions(
            kind="sea_conditions",
            state="not_known",
            place=ctx.place.name,
            month=travel(ctx).month,
            missing=NO_POSITION,
            sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
        )
    return _unavailable(ctx)


SOURCE = FactSource(
    kind="sea_conditions",
    needs_month=True,
    max_age=timedelta(days=90),
    timeout_s=15.0,
    params=month_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
