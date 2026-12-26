"""The research agent's tools, `place_fact` and `search_guides` (build step 3, spec 6c): the same
fact sources as the trip's panel, and the place's travel guide, for a place tested code has
already matched. Nothing here calls a model, and nothing about the trip is saved: a side question
never changes it.

The place is bound by the server for one run (`bind_place`), so a model or an MCP client can't
name one. A task the MCP client starts inside the block sees the binding.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import httpx

from app.brief.budget import Pounds, parse_budget
from app.brief.travel_time import (
    MonthPassed,
    TravelTime,
    YearNotClear,
    month_asked,
    month_key,
    months_named,
)
from app.contract.facts import DATED_KINDS, FactKind
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.money import Money
from app.contract.widgets.passages import Passages
from app.explore.cache import SourceCache
from app.facts import FactContext, FactSource
from app.facts.service import due, gather, read_back
from app.guides.asking import GuideSearch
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
# A sum of pounds as a traveller writes one: "£500", "£1.5k", "500 pounds".
_POUNDS_WRITTEN = re.compile(
    r"£\s?\d(?:[\d,]*\d)?(?:\.\d+)?(?:\s?k\b)?"
    r"|\b\d(?:[\d,]*\d)?(?:\.\d+)?\s?k?\s?(?:pounds|quid|gbp)\b",
    re.IGNORECASE,
)
# What the card holds that the model does not need: where it came from, and quoted text, which is
# never retold (spec 6c.3).
_NOT_SHOWN = {"sources", "currency_source", "about", "paragraphs"}


@dataclass(frozen=True)
class FactAccess:
    """What the server needs to reach the sources, looked up at each call."""

    sources: Callable[[], Sequence[FactSource]]
    client: Callable[[], httpx.AsyncClient]
    cache: Callable[[], SourceCache]
    guides: GuideSearch | None = None


@dataclass
class PlaceBinding:
    """One question's place, and what its tool calls found."""

    place: TripPlace | None  # None: not chosen yet (the baseline chooses it during its run)
    when: TravelTime | None  # the trip's travel time
    today: date
    saved: Sequence[StoredFact] = ()  # the trip's saved facts, only when `place` is its place
    question: str = ""
    # By kind and month, so a question about two months keeps a card for each; a converted sum
    # has its own money card, so two sums keep one each.
    cards: dict[tuple[FactKind, str], Widget] = field(default_factory=dict)
    # Each call that reached the sources, and whether it brought back the fact.
    asked: list[tuple[FactKind, bool]] = field(default_factory=list)
    missing: list[FactKind] = field(default_factory=list)  # a source had no card for the place
    calls: int = 0
    needs_month: bool = False
    needs_year: bool = False  # the question says a year, but not beside the month it asks about
    needs_town: bool = False
    month_passed: bool = False  # the question gives a month and year that are over
    # The guide search's card, with more passages than the chat quotes. Its text goes to the
    # picker (app/agents/guides.py) and never to a model that has tools.
    guides: Passages | None = None
    guide_asked: bool = False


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
    """The month the model asked for, when the question names it; else the question's first; else
    the trip's. A month the question doesn't name is the model's own and is never used. The
    trip's own dates and year are kept when the month is theirs. YearNotClear when the question
    says a year that is not beside the month: the trip's month is not used instead."""
    trip = binding.when
    asked = month_asked(binding.question, month, binding.today, trip)
    if asked is None:
        return trip
    same = trip is not None and (trip.year, trip.month) == (asked.year, asked.month)
    return trip if same and not asked.dates_set else asked


def _pounds_in(text: str) -> set[int]:
    """Each sum of pounds written in `text`, in pence, read by the brief's own parser."""
    found = (parse_budget(written) for written in _POUNDS_WRITTEN.findall(text))
    return {pounds.value.amount_minor for pounds in found if isinstance(pounds, Pounds)}


def _converted(card: Money, amount: str, question: str) -> Money | None:
    """The card for `amount` pounds, or None when the amount or the card can't be read so. Only
    a sum the traveller wrote in this question is converted: never one the model worked out."""
    if len(amount) > _MOST_AMOUNT or card.rate is None or card.to_currency in (None, "GBP"):
        return None
    pounds = parse_budget(amount)
    if not isinstance(pounds, Pounds) or pounds.value.amount_minor > _MOST_PENCE:
        return None
    if pounds.value.amount_minor not in _pounds_in(question):
        return None
    conversion = conversion_of(card.rate, card.to_currency, pounds.value)
    return None if conversion is None else card.model_copy(update={"conversion": conversion})


def _keep_money(binding: PlaceBinding, card: Money, converted: Money | None) -> None:
    """A card for each sum asked about; the bare rate only while there is no converted one."""
    bare: tuple[FactKind, str] = ("money", "")
    if converted is not None and converted.conversion is not None:
        binding.cards.pop(bare, None)
        binding.cards[("money", str(converted.conversion.amount.amount_minor))] = converted
    elif not any(kind == "money" and key for kind, key in binding.cards):
        binding.cards[bare] = card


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
    # Travel advice is quoted by code for an entry or safety question (`app.agents.advice`),
    # never picked by the model: the trip panel's card is not offered to it.
    source = next((s for s in access.sources() if s.kind == kind != "advice_card"), None)
    if source is None:
        return {"status": "not_available"}
    if kind in NEEDS_TOWN and place.kind in ("country", "region"):
        binding.needs_town = True
        return {"status": "needs_town"}
    if month is not None and month not in months_named(binding.question):
        month = None
    when = binding.when
    if kind in DATED_KINDS:
        try:
            when = _when(binding, month)
        except YearNotClear as unclear:
            if kind != "time_difference" or month is not None:
                if isinstance(unclear, MonthPassed):
                    binding.month_passed = True
                else:
                    binding.needs_year = True
                return {"status": "needs_month"}
            when = binding.when  # the year is about something else: "We went in May 2019"
    todays = kind == "time_difference" and when is None
    if todays:
        # With no month, today's date, and the sentence says so (register, 24 Dec 2026).
        today = binding.today
        when = TravelTime(today.year, today.month, today, None, dates_set=True)
    if kind in DATED_KINDS and when is None:
        binding.needs_month = True
        return {"status": "needs_month"}
    card = await _card(access, binding, place, source, when)
    binding.asked.append((kind, card is not None and card.state in ("filled", "empty")))
    if card is None:
        binding.missing.append(kind)
        return {"status": "not_available"}
    # A card that arrives answers what was needed before it, but today's time difference does not
    # give the month that another fact still needs.
    if kind in NEEDS_TOWN:
        binding.needs_town = False
    if kind in DATED_KINDS and not todays:
        binding.needs_month = False
    answer: dict[str, Any] = {"status": "shown"}
    converted = None
    if amount is not None and isinstance(card, Money):
        converted = _converted(card, amount, binding.question)
        if converted is None:
            answer["amount"] = "not_converted"
        else:
            card = converted
    if isinstance(card, Money):
        _keep_money(binding, card, converted)
    else:
        binding.cards[(kind, (month_key(when) or "") if kind in DATED_KINDS else "")] = card
    answer["card"] = card.model_dump(mode="json", exclude=_NOT_SHOWN, exclude_none=True)
    return answer


def _guide_status(card: Passages | None) -> str:
    if card is None:
        return "unavailable"
    return {"filled": "found", "empty": "nothing", "not_known": "no_guide"}.get(
        card.state, "unavailable"
    )


async def search_guides(access: FactAccess | None) -> dict[str, Any]:
    """The tool's answer: a status and no word of the guide. The search uses the traveller's own
    question, once: a model chooses neither the place nor the words."""
    binding = bound_place()
    if binding is None or binding.place is None or access is None:
        return {"status": "no_place"}
    if access.guides is None:
        return {"status": "not_available"}
    place = binding.place
    if not binding.guide_asked:
        binding.guide_asked = True
        card = await access.guides(place, binding.question)
        # The baseline may have chosen another place while the guide was read.
        if binding.place is not None and binding.place.id == place.id:
            binding.guides = card
    elif binding.guides is None:
        return {"status": "searching"}
    return {"status": _guide_status(binding.guides)}
