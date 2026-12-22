"""Every fact Layover gathers for a place, in `FactKind`'s order. Travel advice joins with #435."""

from __future__ import annotations

from app.facts import FactContext, FactSource, month_params, no_params
from app.facts.kinds import climate, daylight, holidays, intro, money, sea, time_difference
from app.facts.kinds import map as place_map

SOURCES: tuple[FactSource, ...] = (
    place_map.SOURCE,
    intro.SOURCE,
    climate.SOURCE,
    sea.SOURCE,
    daylight.SOURCE,
    time_difference.SOURCE,
    holidays.SOURCE,
    money.SOURCE,
)

__all__ = ["SOURCES", "FactContext", "FactSource", "month_params", "no_params"]
