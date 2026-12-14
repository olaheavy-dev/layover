"""Explore's cache: each outside source's answer is kept 24 hours, labelled Cached (issue #326).

A repeat visit reads the stored answer instead of calling Overpass again, so the page shows
"Cached, 3 hours old" (decision 0011, rule 2) and the public server is used lightly. The label's
`captured_at` stays the time of the original fetch, so the age is true. An error, or an answer
with an Unavailable label, is never stored: the next visit asks again.

The daily cap counts uncached Overpass calls, failed ones included (a refused call used the
server too). Private.coffee's terms give "free and unlimited access" with no rate limits
(docs/references/data-sources.md, checked 14 Dec 2026), so the cap is Layover's own courtesy
limit and is far inside any figure the host states: over it, `through` returns None and the
caller shows the section as Unavailable, never as an empty list.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.explore.models import SourceCacheRow, SourceCallDay

TTL = timedelta(hours=24)
DAILY_CAP = 200  # uncached Overpass calls a day (UTC), dining and sights together


def _now() -> datetime:
    return datetime.now(UTC)


def cacheable(result: BaseModel) -> bool:
    """Kept only when the source answered in full: not an error, and no Unavailable label."""
    state = getattr(result, "state", None)
    sources = getattr(result, "sources", [])
    return state in ("filled", "empty") and not any(s.status == "unavailable" for s in sources)


def as_cached(value: Any) -> Any:
    """A stored answer with every Live label turned into Cached. `captured_at` is unchanged."""
    if isinstance(value, dict):
        out = {k: as_cached(v) for k, v in value.items()}
        if out.get("status") == "live" and "source" in out:
            out["status"] = "cached"
        return out
    if isinstance(value, list):
        return [as_cached(v) for v in value]
    return value


class SourceCache:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[Any],
        *,
        clock: Callable[[], datetime] = _now,
        daily_cap: int = DAILY_CAP,
        ttl: timedelta = TTL,
    ) -> None:
        self._sessions = sessionmaker
        self._clock = clock
        self._cap = daily_cap
        self._ttl = ttl

    async def _stored(self, source: str, key: str) -> dict[str, Any] | None:
        async with self._sessions() as session:
            row = await session.get(SourceCacheRow, (source, key))
            if row is None or self._clock() - row.fetched_at >= self._ttl:
                return None
            return dict(row.payload)

    async def _reserve(self, source: str) -> bool:
        """Count one uncached call today. False when today's cap is used up."""
        today = self._clock().date()
        count = insert(SourceCallDay).values(source=source, day=today, calls=1)
        statement = count.on_conflict_do_update(
            index_elements=["source", "day"],
            set_={"calls": SourceCallDay.calls + 1},
            where=SourceCallDay.calls < self._cap,
        ).returning(SourceCallDay.calls)
        async with self._sessions() as session:
            counted = (await session.execute(statement)).scalar_one_or_none()
            await session.commit()
        return counted is not None

    async def _keep(self, source: str, key: str, result: BaseModel) -> None:
        values = {
            "source": source,
            "key": key,
            "payload": result.model_dump(mode="json"),
            "fetched_at": self._clock(),
        }
        statement = insert(SourceCacheRow).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=["source", "key"],
            set_={
                "payload": statement.excluded.payload,
                "fetched_at": statement.excluded.fetched_at,
            },
        )
        async with self._sessions() as session:
            await session.execute(statement)
            await session.commit()

    async def through[T: BaseModel](
        self,
        source: str,
        key: str,
        model: type[T],
        fetch: Callable[[], Awaitable[T]],
        *,
        capped: bool,
    ) -> T | None:
        """The stored answer when fresh (labelled Cached), else a fresh fetch (kept when whole).

        `capped` counts the fetch against the day's cap; at the cap it returns None without
        calling `fetch`. No database session is held while `fetch` waits on the outside server.
        """
        stored = await self._stored(source, key)
        if stored is not None:
            try:
                return model.model_validate(as_cached(stored))
            except ValidationError:
                pass  # written under an older contract: a miss, fetched again and replaced
        if capped and not await self._reserve(source):
            return None
        result = await fetch()
        if cacheable(result):
            await self._keep(source, key, result)
        return result
