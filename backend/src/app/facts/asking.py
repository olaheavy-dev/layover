"""The research agent's `place_fact` tool (build step 3, spec 6c): the same fact sources as the
trip's panel, for a place tested code has already matched. Nothing here calls a model, and
nothing is saved: a side question never changes the trip.

The place is bound by the server for one run (`bind_place`), so a model or an MCP client can't
name one. A task the MCP client starts inside the block sees the binding.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import httpx

from app.brief.budget import Pounds, parse_budget
from app.brief.travel_time import MONTHS, TravelTime, travel_time
from app.contract.facts import DATED_KINDS, FactKind
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.money import Money
from app.explore.cache import SourceCache
from app.facts import FactContext, FactSource
from app.facts.service import due, gather, read_back
from app.sources.exchange_rate import conversion_of
from app.trips.store import StoredFact

# At most this many tool calls for one question (spec 6c), counted here and not in the prompt.
MOST_CALLS = 4
# These cards are about one point: a country or a region has none (spec 6a).
NEEDS_TOWN: frozenset[FactKind] = frozenset(
    {"climate_chart", "sea_conditions", "daylight", "time_difference"}
)
# Longer than any amount a traveller would write; anything longer is not read.
_MOST_AMOUNT = 30
# A conversion above £1,000,000,000 is not a holiday budget.
_MOST_PENCE = 100_000_000_000
# What the card holds that the model does not need: where it came from, and quoted text, which is
# never retold (spec 6c.3).
_NOT_SHOWN = {"sources", "currency_source", "about", "paragraphs"}


@dataclass(frozen=True)
class FactAccess:
    """What the server needs to reach the sources, looked up at each call."""

    sources: Callable[[], Sequence[FactSource]]
    client: Callable[[], httpx.AsyncClient]
    cache: Callable[[], SourceCache]


@dataclass
class PlaceBinding:
    """One question's place, and what its tool calls found."""

    place: TripPlace | None  # None: not chosen yet (the baseline chooses it during its run)
    when: TravelTime | None  # the trip's travel time
    today: date
    saved: Sequence[StoredFact] = ()  # the trip's saved facts, only when `place` is its place
    question: str = ""
    cards: dict[FactKind, Widget] = field(default_factory=dict)
    asked: list[FactKind] = field(default_factory=list)  # each call that reached the sources
    calls: int = 0
    needs_month: bool = False
    needs_town: bool = False


_BOUND: ContextVar[PlaceBinding | None] = ContextVar("layover_place", default=None)


@contextmanager
def bind_place(binding: PlaceBinding) -> Iterator[PlaceBinding]:
    token = _BOUND.set(binding)
    try:
        yield binding
    finally:
        _BOUND.reset(token)


def bound_place() -> PlaceBinding | None:
    return _BOUND.get()


def _when(binding: PlaceBinding, month: int | None) -> TravelTime | None:
    """The month the question names, else the one asked for, else the trip's. The trip's own
    dates are kept when the month is theirs."""
    trip = binding.when
    asked = travel_time(binding.question, binding.today)
    if asked is None and month is not None:
        name = next(name for name, number in MONTHS.items() if number == month)
        asked = travel_time(f"in {name}", binding.today)
    if asked is None:
        return trip
    same = trip is not None and (trip.year, trip.month) == (asked.year, asked.month)
    return trip if same and not asked.dates_set else asked


def _converted(card: Money, amount: str) -> Money | None:
    """The card for `amount` pounds, or None when the amount or the card can't be read so."""
    if len(amount) > _MOST_AMOUNT or card.rate is None or card.to_currency in (None, "GBP"):
        return None
    pounds = parse_budget(amount)
    if not isinstance(pounds, Pounds) or pounds.value.amount_minor > _MOST_PENCE:
        return None
    conversion = conversion_of(card.rate, card.to_currency, pounds.value)
    return None if conversion is None else card.model_copy(update={"conversion": conversion})


async def _card(
    access: FactAccess,
    binding: PlaceBinding,
    place: TripPlace,
    source: FactSource,
    when: TravelTime | None,
) -> Widget | None:
    """The saved card when it is still good, else a fresh one. Nothing is saved."""
    ctx = FactContext(
        place=place,
        when=when,
        client=access.client(),
        cache=access.cache(),
        today=binding.today,
    )
    saved = next((fact for fact in binding.saved if fact.kind == source.kind), None)
    if not due([source], binding.saved, ctx, retry=None):
        if saved is None or saved.widget is None:
            return None
        return read_back(saved.widget, saved.fetched_at)
    answers = gather(ctx, [source], stored=binding.saved)
    try:
        async for _, card in answers:
            return card
    finally:
        await answers.aclose()
    return None


async def place_fact(
    access: FactAccess | None, kind: FactKind, month: int | None, amount: str | None
) -> dict[str, Any]:
    """The tool's answer: a status, and the card when there is one."""
    binding = bound_place()
    if binding is None or binding.place is None or access is None:
        return {"status": "no_place"}
    place = binding.place
    # Counted before anything is awaited, so calls made at once can't pass the limit.
    binding.calls += 1
    if binding.calls > MOST_CALLS:
        return {"status": "limit"}
    source = next((s for s in access.sources() if s.kind == kind), None)
    if source is None:
        return {"status": "not_available"}
    if kind in NEEDS_TOWN and place.kind in ("country", "region"):
        binding.needs_town = True
        return {"status": "needs_town"}
    when = _when(binding, month) if kind in DATED_KINDS else binding.when
    if kind in DATED_KINDS and when is None:
        binding.needs_month = True
        return {"status": "needs_month"}
    binding.asked.append(kind)
    card = await _card(access, binding, place, source, when)
    if card is None:
        return {"status": "not_available"}
    answer: dict[str, Any] = {"status": "shown"}
    if amount is not None and isinstance(card, Money):
        converted = _converted(card, amount)
        if converted is None:
            answer["amount"] = "not_converted"
        else:
            card = converted
    binding.cards[kind] = card
    answer["card"] = card.model_dump(mode="json", exclude=_NOT_SHOWN, exclude_none=True)
    return answer
