"""National public holidays in every month the dates touch (`app.sources.holidays`)."""

from __future__ import annotations

from app.contract.common import SourceLabel
from app.contract.widgets.public_holidays import PublicHolidays
from app.facts import CALCULATION_LIMIT_S, FactContext, FactSource, month_params, travel
from app.sources import holidays


def _unavailable(ctx: FactContext) -> PublicHolidays:
    when = travel(ctx)
    last = when.last_day or when.day
    later = (last.year, last.month) > (when.year, when.month)
    return PublicHolidays(
        kind="public_holidays",
        state="error",
        place=ctx.place.name,
        country=ctx.place.country,
        year=when.year,
        month=when.month,
        end_year=last.year if later else None,
        end_month=last.month if later else None,
        sources=[SourceLabel(status="unavailable", source=holidays.SOURCE)],
    )


async def _fetch(ctx: FactContext) -> PublicHolidays:
    when = travel(ctx)
    last = when.last_day or when.day
    card = holidays.national_holidays(
        ctx.place.country_code or "",
        when.year,
        when.month,
        end_year=last.year,
        end_month=last.month,
        place=ctx.place.name,
    )
    # The list is found by the country's code; the card names the country, as the place does.
    return card.model_copy(update={"country": ctx.place.country})


SOURCE = FactSource(
    kind="public_holidays",
    needs_month=True,
    max_age=None,
    timeout_s=CALCULATION_LIMIT_S,
    params=month_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
