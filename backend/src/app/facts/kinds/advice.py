"""The official travel advice card: GOV.UK's link and update date (`app.sources.fcdo`)."""

from __future__ import annotations

from datetime import timedelta

from app.contract.widgets.advice_card import AdviceCard
from app.facts import OUTSIDE_LIMIT_S, FactContext, FactSource
from app.sources.fcdo import advice_for, reader, unread_card
from app.sources.fcdo_pages import advice_page


def _params(ctx: FactContext) -> str:
    """The page the place takes, so a card read from another page is asked for again."""
    page = advice_page(ctx.place)
    # "warnings": a card kept before cards said what FCDO advises against is read again.
    return "" if page is None else f"{page.slug} warnings"


def _unavailable(ctx: FactContext) -> AdviceCard:
    return unread_card(ctx.place, advice_page(ctx.place))


async def _fetch(ctx: FactContext) -> AdviceCard | None:
    return await advice_for(ctx.place, read=reader(lambda: ctx.client))


SOURCE = FactSource(
    kind="advice_card",
    needs_month=False,
    max_age=timedelta(days=1),
    timeout_s=OUTSIDE_LIMIT_S,
    params=_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
