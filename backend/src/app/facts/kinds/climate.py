"""Typical weather for 1991 to 2020 (`app.sources.climate`)."""

from __future__ import annotations

from app.contract.common import SourceLabel
from app.contract.widgets.climate_chart import ClimateChart
from app.facts import FactContext, FactSource, month_params, travel
from app.sources import climate
from app.sources.facts_point import facts_point


def _unavailable(ctx: FactContext) -> ClimateChart:
    return ClimateChart(
        kind="climate_chart",
        state="error",
        place=ctx.place.name,
        highlight_month=travel(ctx).month,
        measured_at=facts_point(ctx.place)[1],
        sources=[SourceLabel(status="unavailable", source=climate.SOURCE)],
    )


async def _fetch(ctx: FactContext) -> ClimateChart:
    card = await climate.climate_card(
        ctx.place, travel(ctx).month, client=ctx.client, cache=ctx.cache
    )
    return card or _unavailable(ctx)  # over Open-Meteo's limit


SOURCE = FactSource(
    kind="climate_chart",
    needs_month=True,
    max_age=None,
    not_known_max_age=climate.GAP_KEPT,
    # Many requests for one place, and the wait behind the sea's and another trip's
    # (`app.sources.open_meteo`): two places at once take 45 s at 3 s an answer.
    timeout_s=50.0,
    params=month_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
