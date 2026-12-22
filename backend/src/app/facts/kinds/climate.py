"""Typical weather. Unavailable until #432 adds the Open-Meteo source."""

from __future__ import annotations

from app.contract.common import SourceLabel
from app.contract.widgets.climate_chart import ClimateChart
from app.facts import FactContext, FactSource, month_params, travel
from app.sources.facts_point import NO_POSITION, facts_point

SOURCE_NAME = "Open-Meteo Historical"


def _unavailable(ctx: FactContext) -> ClimateChart:
    return ClimateChart(
        kind="climate_chart",
        state="error",
        place=ctx.place.name,
        highlight_month=travel(ctx).month,
        measured_at=facts_point(ctx.place)[1],
        sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
    )


async def _fetch(ctx: FactContext) -> ClimateChart:
    if facts_point(ctx.place)[0] is None:
        return ClimateChart(
            kind="climate_chart",
            state="not_known",
            place=ctx.place.name,
            highlight_month=travel(ctx).month,
            missing=NO_POSITION,
            sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
        )
    return _unavailable(ctx)


SOURCE = FactSource(
    kind="climate_chart",
    needs_month=True,
    max_age=None,
    timeout_s=20.0,  # many requests for one place (design, section 5)
    params=month_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
