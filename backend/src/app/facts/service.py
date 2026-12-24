"""Which facts are due, and gathering them all at once, each as soon as it is ready.

Every card leaves here with `about` set to the place (the store and the event refuse a card
without it). A source that fails or is slow gives its Unavailable card and the others go on,
unless a good answer (a card, or "does not apply") is already saved for the same dates: that one
is sent and left as it is.
Logs name the kind of fact and the error's type only.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

import anyio
import structlog
from pydantic import BaseModel

from app.contract.common import SourceLabel
from app.contract.facts import FactKind, params_month
from app.contract.place import PlaceRef, PlaceWidget, TripPlace
from app.contract.widgets import Widget
from app.facts import FactContext, FactSource
from app.sources.time_difference import is_uk
from app.trips.store import StoredFact

log = structlog.get_logger()

# A place in the UK has neither card (design, 6b). The store cannot tell, so it is decided here.
NOT_FOR_THE_UK: frozenset[FactKind] = frozenset({"time_difference", "advice_card"})

Keep = Callable[[FactSource, Widget | None], Awaitable[None]]


def _left_out(place: TripPlace, kind: FactKind) -> bool:
    return kind in NOT_FOR_THE_UK and is_uk(place)


def _is_due(source: FactSource, fact: StoredFact | None, ctx: FactContext) -> bool:
    if fact is None or fact.params != source.params(ctx):
        return True
    if fact.widget is not None and fact.widget.state == "error":
        return True
    age = datetime.now(UTC) - fact.fetched_at
    # A None widget (it does not apply to the place) expires like a card.
    limits = [source.max_age]
    if fact.widget is not None and fact.widget.state == "not_known":
        limits.append(source.not_known_max_age)
    return any(limit is not None and age >= limit for limit in limits)


def due(
    sources: Sequence[FactSource],
    stored: Sequence[StoredFact],
    ctx: FactContext,
    retry: FactKind | None,
) -> list[FactSource]:
    """The sources to ask now: those missing, old, failed or fetched for other `params` (other
    dates, or for a clock fact other releases of the clock rules or zone map); with `retry`, that
    one alone and only if it is one of those. A dated fact waits for a travel month."""
    kept = {fact.kind: fact for fact in stored}
    return [
        source
        for source in sources
        if not (source.needs_month and ctx.when is None)
        and (retry is None or source.kind == retry)
        and _is_due(source, kept.get(source.kind), ctx)
    ]


def expected(ctx: FactContext, sources: Sequence[FactSource]) -> list[FactKind]:
    """The cards to show as loading: never the sea's (the place may be inland), nor one the place
    cannot have."""
    return [
        source.kind
        for source in sources
        if source.kind != "sea_conditions" and not _left_out(ctx.place, source.kind)
    ]


@dataclass
class _Job:
    source: FactSource
    before: StoredFact | None = None  # what was saved before this run
    keeping: bool = False  # being saved, so it is not cancelled


def _as_read_back(value: object, fetched_at: datetime) -> object:
    """`value` with every Live label in it turned to Cached, at any depth."""
    if isinstance(value, SourceLabel):
        if value.status != "live":
            return value
        captured = value.captured_at or fetched_at
        return value.model_copy(update={"status": "cached", "captured_at": captured})
    if isinstance(value, BaseModel):
        changed = {
            name: _as_read_back(getattr(value, name), fetched_at)
            for name in type(value).model_fields
        }
        return value.model_copy(update=changed)
    if isinstance(value, list):
        return [_as_read_back(item, fetched_at) for item in value]
    return value


def read_back(card: Widget, fetched_at: datetime) -> Widget:
    """A saved card sent again: what was Live when saved is Cached now (decision 0025). The whole
    card is walked, as the website's `readBack.ts` does, so a new nested label is not missed."""
    return cast("Widget", _as_read_back(card, fetched_at))


def _good(ctx: FactContext, source: FactSource, fact: StoredFact | None) -> StoredFact | None:
    """The saved answer a failure must not replace: for the same dates, and not an error. It is
    a card, or that the fact does not apply. A new release of the clock rules leaves it good
    until the new calculation succeeds."""
    if fact is None or params_month(fact.params) != params_month(source.params(ctx)):
        return None
    return None if fact.widget is not None and fact.widget.state == "error" else fact


async def _card(ctx: FactContext, source: FactSource) -> Widget | None:
    try:
        async with asyncio.timeout(source.timeout_s):
            card = await source.fetch(ctx)
        if card is not None and card.kind != source.kind:
            raise ValueError("a source answered with another kind of card")
    except Exception as error:
        log.warning("fact_source_failed", kind=source.kind, error=type(error).__name__)
        card = source.unavailable(ctx)
    if not isinstance(card, PlaceWidget):
        return card
    about = PlaceRef(id=ctx.place.id, country=ctx.place.country)
    return card.model_copy(update={"about": about})


async def _gather_one(
    ctx: FactContext, job: _Job, keep: Keep | None
) -> tuple[FactKind, Widget | None]:
    kind = job.source.kind
    if _left_out(ctx.place, kind):
        card = None
    else:
        card = await _card(ctx, job.source)
        if card is not None and card.state == "error":
            good = _good(ctx, job.source, job.before)
            if good is not None:
                # Nothing is saved, so it stays due.
                if good.widget is None:
                    return kind, None
                return kind, read_back(good.widget, good.fetched_at)
    if keep is not None:
        job.keeping = True
        try:
            await keep(job.source, card)
        except Exception as error:
            log.error("fact_not_saved", kind=job.source.kind, error=type(error).__name__)
    return job.source.kind, card


async def gather(
    ctx: FactContext,
    sources: Sequence[FactSource],
    *,
    stored: Sequence[StoredFact] = (),
    keep: Keep | None = None,
) -> AsyncGenerator[tuple[FactKind, Widget | None]]:
    """Ask every source at once and yield each answer as it arrives (None: it does not apply).

    `keep` is awaited for each answer before it is yielded, so a finished fact is saved even if
    nobody reads on. Closing early cancels the sources still being asked and lets the saves end.
    A source that fails over a good answer in `stored` yields that answer, and nothing is kept.
    """
    before = {fact.kind: fact for fact in stored}
    jobs = [_Job(source, before.get(source.kind)) for source in sources]
    tasks = {asyncio.create_task(_gather_one(ctx, job, keep)): job for job in jobs}
    try:
        for done in asyncio.as_completed(list(tasks)):
            yield await done
    finally:
        for task, job in tasks.items():
            if not job.keeping:
                task.cancel()
        with anyio.CancelScope(shield=True):
            await asyncio.gather(*tasks, return_exceptions=True)
