"""The average sea temperature since late 2022 (`app.sources.sea`); no card inland."""

from __future__ import annotations

from app.contract.common import SourceLabel
from app.contract.widgets.sea_conditions import SeaConditions
from app.explore.cache import NoSeaHere
from app.facts import FactContext, FactSource, month_params, travel
from app.sources import climate, sea
from app.sources.facts_point import facts_point


def _unavailable(ctx: FactContext) -> SeaConditions:
    return SeaConditions(
        kind="sea_conditions",
        state="error",
        place=ctx.place.name,
        month=travel(ctx).month,
        measured_at=facts_point(ctx.place)[1],
        sources=[SourceLabel(status="unavailable", source=sea.SOURCE)],
    )


async def _fetch(ctx: FactContext) -> SeaConditions | None:
    found = await sea.sea_card(
        ctx.place, travel(ctx).month, ctx.today, client=ctx.client, cache=ctx.cache
    )
    if isinstance(found, NoSeaHere):
        return None
    return found or _unavailable(ctx)  # over Open-Meteo's limit, never "no sea here"


SOURCE = FactSource(
    kind="sea_conditions",
    needs_month=True,
    max_age=sea.KEPT_FOR,
    not_known_max_age=climate.GAP_KEPT,
    timeout_s=15.0,
    params=month_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
