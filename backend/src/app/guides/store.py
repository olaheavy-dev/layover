"""Keeping one copy of each guide in PostgreSQL (issue #436).

A guide is fetched when first needed and again after MAX_AGE. The new copy replaces the old one in
one transaction; when a refresh gives no usable guide (the page has gone, is another item's or is
empty), or fails, or cannot be saved, the old copy stays, with its own date. A try that stored
nothing is not made again for a while: with no copy to show, a passing fault (a timeout, a lost
connection, the database briefly failing) waits RETRY_PASSING, so "Try again" soon works; any
other failure, a 429 included, and any failed refresh waits RETRY_FAILED; a place with no usable
guide waits RETRY_NO_GUIDE. No database session is held while Wikivoyage is asked.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.place import TripPlace
from app.guides.fetch import FetchedGuide, fetch_guide
from app.guides.models import Guide, GuidePassageRow, GuideRetry
from app.guides.split import PageUnusable, split
from app.sources.errors import SourceFailed
from app.sources.wikivoyage_see import WIKIVOYAGE

log = structlog.get_logger()

MAX_AGE = timedelta(days=30)
# How long before the next try: after a passing fault with no copy held, after any other failed
# try, and after finding no usable guide.
RETRY_PASSING = timedelta(minutes=5)
RETRY_FAILED = timedelta(hours=1)
RETRY_NO_GUIDE = timedelta(days=1)
# How long the calls for a guide (two, or three through the table) may take together. Ending here,
# not at the caller's limit, leaves time to use a stored copy and to note the wait.
FETCH_LIMIT_S = 8.0
# The database failing to answer or to hold a value. A mistake in a query is not among them.
DATABASE_ERRORS = (OperationalError, DataError, PoolTimeout)


def _fresh(guide: Guide) -> bool:
    return datetime.now(UTC) - guide.fetched_at < MAX_AGE


async def _replace(
    place_id: str,
    fetched: FetchedGuide,
    passages: list[tuple[str, str, str]],
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session, session.begin():
        # One writer for a place at a time, in every process: the second of two requests finds
        # the first one's copy and stores nothing.
        lock = func.pg_advisory_xact_lock(func.hashtext(f"guides:{place_id}"))
        await session.execute(select(lock))
        await session.execute(delete(GuideRetry).where(GuideRetry.place_id == place_id))
        held = await session.get(Guide, place_id)
        if held is not None:
            if _fresh(held):
                return
            session.expunge(held)
            await session.execute(delete(Guide).where(Guide.place_id == place_id))
        session.add(
            Guide(
                place_id=place_id,
                title=fetched.title,
                revision=fetched.revision,
                revised_on=fetched.revised_on,
                fetched_at=datetime.now(UTC),
            )
        )
        await session.flush()
        session.add_all(
            GuidePassageRow(
                place_id=place_id,
                position=position,
                # The opening text has no heading of its own: the page's title stands for it.
                section=section or fetched.title,
                heading=heading or fetched.title,
                text=text,
            )
            for position, (section, heading, text) in enumerate(passages)
        )


async def _note(
    place_id: str, failed: bool, wait: timedelta, sessions: async_sessionmaker[AsyncSession]
) -> None:
    values = {"not_before": datetime.now(UTC) + wait, "failed": failed}
    statement = insert(GuideRetry).values(place_id=place_id, **values)
    async with sessions() as session, session.begin():
        await session.execute(
            statement.on_conflict_do_update(index_elements=["place_id"], set_=values)
        )


def _not_stored(error: Exception) -> None:
    log.error("guide_not_stored", source=WIKIVOYAGE, error=type(error).__name__)


async def _wait(
    place_id: str, failed: bool, wait: timedelta, sessions: async_sessionmaker[AsyncSession]
) -> None:
    try:
        await _note(place_id, failed, wait, sessions)
    except DATABASE_ERRORS as error:
        _not_stored(error)


async def ensure_guide(
    place: TripPlace,
    *,
    client: httpx.AsyncClient,
    sessions: async_sessionmaker[AsyncSession],
    fetch_limit_s: float = FETCH_LIMIT_S,
) -> bool:
    """Store the place's guide if it is missing or old. False when there is no guide; raises
    `SourceFailed` when there is no stored copy and it cannot be read or saved."""
    try:
        async with sessions() as session:
            held = await session.get(Guide, place.id)
            retry = await session.get(GuideRetry, place.id)
    except DATABASE_ERRORS as error:
        _not_stored(error)
        raise SourceFailed(type(error).__name__) from error
    if held is not None and _fresh(held):
        return True
    if retry is not None and datetime.now(UTC) < retry.not_before:
        if held is None and retry.failed:
            raise SourceFailed("not tried again yet")
        return held is not None
    try:
        try:
            async with asyncio.timeout(fetch_limit_s):
                fetched = await fetch_guide(place.id, client=client)
        except TimeoutError as error:
            log.warning("guide_fetch_too_slow", source=WIKIVOYAGE)
            raise SourceFailed("too slow") from error
        # Splitting a long page takes a moment: off the event loop.
        passages = [] if fetched is None else await asyncio.to_thread(split, fetched.wikitext)
        if fetched is None or not passages:
            await _wait(place.id, False, RETRY_NO_GUIDE, sessions)
            return held is not None
        await _replace(place.id, fetched, passages, sessions)
    except SourceFailed as error:
        if isinstance(error, PageUnusable):  # the fetch logs its own failures
            log.error("guide_failed", source=WIKIVOYAGE, error=type(error).__name__)
        # A timeout or a lost connection, not an answer such as a 429.
        passing = held is None and isinstance(error.__cause__, httpx.TransportError | TimeoutError)
        await _wait(place.id, True, RETRY_PASSING if passing else RETRY_FAILED, sessions)
        if held is not None:
            return True
        raise
    except DATABASE_ERRORS as error:
        _not_stored(error)
        # A value the database cannot hold (DataError) would fail again.
        passing = held is None and not isinstance(error, DataError)
        await _wait(place.id, True, RETRY_PASSING if passing else RETRY_FAILED, sessions)
        if held is not None:
            return True
        raise SourceFailed(type(error).__name__) from error
    return True
