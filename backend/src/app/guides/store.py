"""Keeping one copy of each guide in PostgreSQL (issue #436).

A guide is fetched when first needed and again after MAX_AGE. The new copy replaces the old one in
one transaction; when a refresh gives no usable guide, the old copy stays, with its own date. No
database session is held while Wikivoyage is asked.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.place import TripPlace
from app.guides.fetch import FetchedGuide, fetch_guide
from app.guides.models import Guide, GuidePassageRow
from app.guides.split import split
from app.sources.errors import SourceFailed

MAX_AGE = timedelta(days=30)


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


async def ensure_guide(
    place: TripPlace, *, client: httpx.AsyncClient, sessions: async_sessionmaker[AsyncSession]
) -> bool:
    """Store the place's guide if it is missing or old. False when there is no guide; raises
    `SourceFailed` when there is no stored copy and it cannot be read."""
    async with sessions() as session:
        held = await session.get(Guide, place.id)
    if held is not None and _fresh(held):
        return True
    try:
        fetched = await fetch_guide(place.id, client=client)
    except SourceFailed:
        if held is not None:
            return True
        raise
    # Splitting a long page takes a moment: off the event loop.
    passages = [] if fetched is None else await asyncio.to_thread(split, fetched.wikitext)
    if fetched is None or not passages:
        return held is not None
    await _replace(place.id, fetched, passages, sessions)
    return True
