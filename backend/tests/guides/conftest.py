"""Real sessions on the test database, each on its own connection, so two requests can really run
at once. What a test stores is deleted after it."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.guides.models import Guide, GuideRetry


@pytest.fixture
async def sessions(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield maker
    finally:
        async with maker() as session, session.begin():
            await session.execute(delete(Guide))  # its passages go with it
            await session.execute(delete(GuideRetry))
        await engine.dispose()
