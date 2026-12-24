"""The facts that fill a trip's panel (step 3 design, 6b): what each source is given and what it
promises. `kinds/` has one module for each fact, `registry` lists them and `service` runs them.
Nothing here calls a model.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta

import httpx

from app.brief.travel_time import TravelTime, month_key
from app.contract.facts import FactKind
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.explore.cache import SourceCache
from app.sources.time_difference import clock_releases

# How long a calculation and an outside service may take before the card says Unavailable.
CALCULATION_LIMIT_S = 5.0
OUTSIDE_LIMIT_S = 10.0


@dataclass(frozen=True)
class FactContext:
    place: TripPlace
    when: TravelTime | None
    client: httpx.AsyncClient
    cache: SourceCache
    today: date


@dataclass(frozen=True)
class FactSource:
    kind: FactKind
    needs_month: bool
    max_age: timedelta | None  # None: only a change of `params` makes it due
    timeout_s: float
    params: Callable[[FactContext], str]
    # None: the fact does not apply to this place. The service sets `about` on the card.
    fetch: Callable[[FactContext], Awaitable[Widget | None]]
    unavailable: Callable[[FactContext], Widget]
    # How old a saved Not known card gets before it is asked for again (None: never).
    not_known_max_age: timedelta | None = None


def month_params(ctx: FactContext) -> str:
    """A dated fact's params: the trip's month key (`store.facts_to_show` compares them)."""
    return month_key(ctx.when) or ""


def clock_params(ctx: FactContext) -> str:
    """A fact calculated in the place's own time: the month key, then the releases it uses."""
    return f"{month_params(ctx)} {clock_releases()}"


def no_params(ctx: FactContext) -> str:
    return ""


def travel(ctx: FactContext) -> TravelTime:
    """The travel time of a dated fact, which is never asked for without one."""
    if ctx.when is None:
        raise ValueError("a dated fact needs a travel month")
    return ctx.when
