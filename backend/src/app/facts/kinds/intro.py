"""The introduction to the place. Unavailable until #433 adds the Wikivoyage source."""

from __future__ import annotations

from datetime import timedelta

from app.contract.common import SourceLabel
from app.contract.widgets.place_intro import PlaceIntro
from app.facts import OUTSIDE_LIMIT_S, FactContext, FactSource, no_params

SOURCE_NAME = "Wikivoyage"


def _unavailable(ctx: FactContext) -> PlaceIntro:
    return PlaceIntro(
        kind="place_intro",
        state="error",
        place=ctx.place.name,
        sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
    )


async def _fetch(ctx: FactContext) -> PlaceIntro:
    return _unavailable(ctx)


SOURCE = FactSource(
    kind="place_intro",
    needs_month=False,
    max_age=timedelta(days=30),
    timeout_s=OUTSIDE_LIMIT_S,
    params=no_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
