"""The introduction to the place, quoted from its guide (`app.sources.place_intro`)."""

from __future__ import annotations

from datetime import timedelta

from app.contract.common import SourceLabel
from app.contract.widgets.place_intro import PlaceIntro
from app.facts import OUTSIDE_LIMIT_S, FactContext, FactSource
from app.sources.guide_items import guide_items
from app.sources.place_intro import WIKIVOYAGE, intro_for


def _unavailable(ctx: FactContext) -> PlaceIntro:
    return PlaceIntro(
        kind="place_intro",
        state="error",
        place=ctx.place.name,
        sources=[SourceLabel(status="unavailable", source=WIKIVOYAGE.name)],
    )


def _params(ctx: FactContext) -> str:
    """The guide item of a place in the table (#487), so that its introduction is asked for again;
    "" for every other place. The space first leaves a saved card good while it is refetched
    (`params_month`)."""
    other = guide_items().get(ctx.place.id)
    return f" {other.item}" if other else ""


async def _fetch(ctx: FactContext) -> PlaceIntro:
    return await intro_for(ctx.place, client=ctx.client)


SOURCE = FactSource(
    kind="place_intro",
    needs_month=False,
    max_age=timedelta(days=30),
    timeout_s=OUTSIDE_LIMIT_S,
    params=_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
