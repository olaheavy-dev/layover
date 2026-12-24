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

Open-Meteo (#432) shares the cache with its own rules: a `ttl` of its own (see `KeptFor`)
and `limits`, a count of calls over the last minute, hour and day (`source_calls`). All of one
card's calls are counted before any is sent, so a card is fetched whole or not at all; calls of a
card that then fails or runs out of time are not given back.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.explore.models import SourceCacheRow, SourceCall, SourceCallDay

TTL = timedelta(hours=24)
DAILY_CAP = 200  # uncached Overpass calls a day (UTC), dining and sights together


# The fetches in flight in this process, by (source, cache key), shared by every request's own
# SourceCache. Entries are removed when the fetch ends, so nothing builds up.
_IN_FLIGHT: dict[tuple[str, str], asyncio.Future[Any]] = {}


@dataclass(frozen=True)
class Limits:
    """The most calls Layover spends on one source in the last minute, hour and day."""

    per_minute: int
    per_hour: int
    per_day: int


class NoSeaHere(BaseModel):
    """The answer for a place with no sea: stored like any answer, so an inland place asks once."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    nothing: Literal["no_sea_here"] = "no_sea_here"


class _Default(Enum):
    TTL = "the cache's own time to live"


# How long a stored answer is good for: a time, None for ever, or worked out from the answer.
KeptFor = timedelta | None | Callable[[dict[str, Any]], timedelta | None]


def in_flight() -> int:
    """How many fetches are running now (for tests)."""
    return len(_IN_FLIGHT)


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

    async def _stored(self, source: str, key: str, ttl: KeptFor) -> dict[str, Any] | None:
        async with self._sessions() as session:
            row = await session.get(SourceCacheRow, (source, key))
            if row is None:
                return None
            kept_for = ttl(row.payload) if callable(ttl) else ttl
            if kept_for is not None and self._clock() - row.fetched_at >= kept_for:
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

    async def _spend(self, source: str, cost: int, limits: Limits) -> bool:
        """Count `cost` calls now, or False when they would pass a limit. The lock makes the
        count and the insert one step for every process; it ends with the transaction."""
        windows = (
            (timedelta(minutes=1), limits.per_minute),
            (timedelta(hours=1), limits.per_hour),
            (timedelta(days=1), limits.per_day),
        )
        lock = func.pg_advisory_xact_lock(func.hashtext(f"source_calls:{source}"))
        async with self._sessions() as session:
            await session.execute(select(lock))
            now = self._clock()
            ours = SourceCall.source == source
            # Nothing older than the longest window is ever read again.
            await session.execute(
                delete(SourceCall).where(ours, SourceCall.at <= now - timedelta(days=1))
            )
            for window, limit in windows:
                total = select(func.coalesce(func.sum(SourceCall.cost), 0))
                used = await session.scalar(total.where(ours, SourceCall.at > now - window))
                if (used or 0) + cost > limit:
                    await session.commit()
                    return False
            session.add(SourceCall(source=source, at=now, cost=cost))
            await session.commit()
        return True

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
        capped: bool = False,
        cost: int = 1,
        ttl: KeptFor | _Default = _Default.TTL,
        limits: Limits | None = None,
    ) -> T | None:
        """The stored answer when fresh (labelled Cached), else a fresh fetch (kept when whole).

        `capped` counts the fetch against the day's cap, and `limits` counts `cost` calls against
        the source's limits; over either it returns None without calling `fetch`. A stored answer
        is good for `ttl` (see `KeptFor`). No database session is held while `fetch` waits on
        the outside server.
        """
        keep_for = self._ttl if isinstance(ttl, _Default) else ttl
        hit = await self._fresh(source, key, model, keep_for)
        if hit is not None:
            return hit
        slot = (source, key)
        waiting = _IN_FLIGHT.get(slot)
        if waiting is not None:
            # Another request is already fetching this place: share its answer, whether it
            # worked or failed (no retry, so a burst spends one unit of the allowance).
            # `shield`: if this waiter is cancelled (a timeout, a client leaving), only its own
            # wait ends; the shared future, and so the leader and the other waiters, is untouched.
            # https://docs.python.org/3/library/asyncio-task.html#shielding-from-cancellation
            shared: T | None = await asyncio.shield(waiting)
            return shared
        pending: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        _IN_FLIGHT[slot] = pending
        try:
            # A request that finished between our first look and now has stored its answer.
            hit = await self._fresh(source, key, model, keep_for)
            if hit is not None:
                answer: T | None = hit
            elif (capped and not await self._reserve(source)) or (
                limits is not None and not await self._spend(source, cost, limits)
            ):
                answer = None
            else:
                answer = await fetch()
                if answer is not None and cacheable(answer):
                    await self._keep(source, key, answer)
            if not pending.done():
                pending.set_result(answer)
            return answer
        except asyncio.CancelledError:
            # The leader was cancelled mid-fetch: its waiters get None (Unavailable, the same as
            # an over-the-cap place) at once, rather than waiting for ever or retrying. A Future
            # can be set once, so the guard keeps a second set from raising InvalidStateError
            # (https://docs.python.org/3/library/asyncio-future.html#asyncio.Future.set_result).
            if not pending.done():
                pending.set_result(None)
            raise
        except BaseException as error:
            if not pending.done():
                pending.set_exception(error)
                pending.exception()  # read it, so a burst with no waiter logs no warning
            raise
        finally:
            del _IN_FLIGHT[slot]

    async def _fresh[T: BaseModel](
        self, source: str, key: str, model: type[T], ttl: KeptFor
    ) -> T | None:
        """The stored answer when fresh and still valid (labelled Cached), else None."""
        stored = await self._stored(source, key, ttl)
        if stored is None:
            return None
        try:
            return model.model_validate(as_cached(stored))
        except ValidationError:
            return None  # written under an older contract: a miss, fetched again and replaced
