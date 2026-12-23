"""Calls to Open-Meteo's free API: no key, non-commercial use only, credited with a link
(docs/references/data-sources.md). `app.sources.climate` and `app.sources.sea` use it.

Its limits are 600 calls a minute, 5,000 an hour, 10,000 a day and 300,000 a month, and a request
for more than 2 weeks at one place (or more than 10 variables) counts as several calls
(https://open-meteo.com/en/pricing and /terms, read 22 Dec 2026). Layover rounds each request up
to whole calls and stops at 90% of each limit, counting both APIs together, as Open-Meteo does
not say they are counted apart. At 9,000 a day a month cannot reach 300,000.

At most 5 requests are in the air at once, and the sea's go ahead of the weather's in the queue
(`Queue`): a place's weather is about 30 requests and its sea about 5, and the sea card has the
shorter time limit. At 3 seconds an answer, one place's sea is done in 6 seconds and its weather
in 24; two places at once, in 9 and 45. A card's time limit includes its wait, so those are the
weather card's 50 seconds, which stays inside the 60 the website's proxy gives the request.

A request carries a position, dates and the names of variables, nothing else. No failure message
holds the address, which has the position in it (the app also logs `httpx` at WARNING only).
"""

from __future__ import annotations

import asyncio
import heapq
import itertools
import json
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from typing import Any
from weakref import WeakKeyDictionary

import httpx

from app.contract.common import GeoPoint, SourceLabel
from app.explore.cache import Limits
from app.sources.coordinates import coordinate
from app.sources.errors import SourceFailed

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"
# The licence asks for this link next to the data (https://open-meteo.com/en/licence).
SOURCE_URL = "https://open-meteo.com/"
CACHE_SOURCE = "open_meteo"
LIMITS = Limits(per_minute=540, per_hour=4_500, per_day=9_000)  # 90% of the free limits
TIMEOUT_SECONDS = 10.0
MAX_AT_ONCE = 5
DAYS_PER_CALL = 14

Window = tuple[date, date]  # first and last day, both asked for


class Queue:
    """`size` places for requests in the air. A free place goes to the longest waiting of the
    `first` requests, then to the longest waiting of the rest. A cancelled wait takes no place:
    one already given to it is passed on."""

    def __init__(self, size: int) -> None:
        self._free = size
        self._order = itertools.count()
        self._waiting: list[tuple[bool, int, asyncio.Future[None]]] = []  # a heap

    @asynccontextmanager
    async def place(self, *, first: bool) -> AsyncIterator[None]:
        if self._free:
            self._free -= 1
        else:
            turn: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            heapq.heappush(self._waiting, (not first, next(self._order), turn))
            try:
                await turn
            except asyncio.CancelledError:
                if not turn.cancelled():
                    self._give_back()
                raise
        try:
            yield
        finally:
            self._give_back()

    def _give_back(self) -> None:
        while self._waiting:
            *_, turn = heapq.heappop(self._waiting)
            if not turn.done():  # a done one was cancelled while it waited
                turn.set_result(None)
                return
        self._free += 1


# One queue for each client, so for the app's one client.
_QUEUES: WeakKeyDictionary[httpx.AsyncClient, Queue] = WeakKeyDictionary()


def request_cost(days: int) -> int:
    """The calls one request of `days` days counts as, for up to 10 variables: days / 14,
    rounded up."""
    return -(-days // DAYS_PER_CALL)


def days_in(window: Window) -> int:
    first, last = window
    return (last - first).days + 1


def cost_of(windows: Sequence[Window]) -> int:
    return sum(request_cost(days_in(window)) for window in windows)


def query(position: GeoPoint, window: Window, variables: dict[str, str]) -> dict[str, str]:
    first, last = window
    return {
        "latitude": coordinate(position.lat),
        "longitude": coordinate(position.lon),
        "start_date": first.isoformat(),
        "end_date": last.isoformat(),
        **variables,
    }


def live_label(source: str, captured_at: Any) -> SourceLabel:
    return SourceLabel(status="live", source=source, source_url=SOURCE_URL, captured_at=captured_at)


async def series(
    url: str,
    params: dict[str, str],
    *,
    block: str,
    variables: Sequence[str],
    client: httpx.AsyncClient,
    first: bool = False,
) -> tuple[dict[str, list[Any]], dict[str, Any]]:
    """`block`'s `time` and `variables` lists from one request, and the whole answer, decimals as
    `Decimal`. `first`: ahead of the queue's other requests."""
    queue = _QUEUES.setdefault(client, Queue(MAX_AT_ONCE))
    try:
        async with queue.place(first=first):
            response = await client.get(url, params=params, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as error:
        raise SourceFailed(f"open-meteo {type(error).__name__}") from None
    if response.status_code != 200:
        raise SourceFailed(f"open-meteo HTTP {response.status_code}")
    try:
        answer = json.loads(response.text, parse_float=Decimal)
        lists = {name: answer[block][name] for name in ("time", *variables)}
    except (ValueError, KeyError, TypeError):
        raise SourceFailed("open-meteo unreadable answer") from None
    if not all(isinstance(values, list) for values in lists.values()) or (
        len({len(values) for values in lists.values()}) != 1
    ):
        raise SourceFailed("open-meteo lists of different lengths")
    return lists, answer


def number(value: Any) -> Decimal | None:
    """A value from `series`: a number, or None where the provider has none."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise SourceFailed("open-meteo value that is not a number")
    return Decimal(value)


async def every[T](
    windows: Sequence[Window], fetch: Callable[[Window], Coroutine[Any, Any, T]]
) -> list[T]:
    """`fetch` for each window, all of them or a failure: an average is never of some."""
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(fetch(window)) for window in windows]
    except* SourceFailed as failed:
        raise SourceFailed(str(failed.exceptions[0])) from None
    return [task.result() for task in tasks]
