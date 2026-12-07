"""The checked web search (build plan 2, Task 16; design 6b.5; `INTENT-05`; #199, #202).

Tavily keeps every query under a "perpetual, and irrevocable" licence (data sources), so a query
must never hold any part of the trip or anything the traveller said about themselves. There is no
word list to keep up: `WebSearch` accepts only a `SearchQuery` (app/tools/search_query.py), which
holds one place from Layover's place list and one topic from its topic list. The text sent is made
from those two entries alone (`SearchQuery.text`), so no name, number, date, party word, airport,
contact detail or health detail can be in it. Words the traveller typed never reach `raw_search`.

`web_search` (a `WebSearch`) is the only search any agent, the supervisor or an MCP client can
call. It runs only for a trip bound on the server with `bind_trip` before the run starts, never a
trip a model names. No bound trip, or one not in the store, refuses the search. A value that is not
a `SearchQuery` (a string, say) raises `TypeError` before anything is sent.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import structlog
from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.widgets.web_results import WebResults
from app.tools.search_query import SearchQuery
from app.tools.web_search import raw_search, results_widget
from app.trips.store import load_trip

log = structlog.get_logger()


class SearchRefused(BaseModel):
    """The search was not run: no known trip was bound."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["search_refused"] = "search_refused"
    reason: Literal["no_trip"]


_bound: ContextVar[str | None] = ContextVar("layover_search_trip", default=None)


def bound_trip() -> str | None:
    """The trip the server bound for this run, or None."""
    return _bound.get()


@contextmanager
def bind_trip(trip_id: str) -> Iterator[None]:
    """Bind the run's trip on the server, before any tool runs. Tasks started inside the block
    (an in-process MCP server's, for one) see it; nothing a model sends can change it.

    An in-process MCP connection copies the binding when it opens: open it inside this block,
    once per run, and never share it between runs (`app.llm.maf.mcp.mcp_tools`)."""
    token = _bound.set(trip_id)
    try:
        yield
    finally:
        _bound.reset(token)


RawSearch = Callable[[SearchQuery], Awaitable[WebResults]]


@dataclass(frozen=True)
class WebSearch:
    """`web_search`: the checked search. Its only argument is a built `SearchQuery`."""

    sessions: async_sessionmaker[AsyncSession]
    raw: RawSearch

    @classmethod
    def with_tavily(
        cls, sessions: async_sessionmaker[AsyncSession], api_key: SecretStr | None
    ) -> WebSearch:
        async def tavily(query: SearchQuery) -> WebResults:
            return await raw_search(query, api_key=api_key)

        return cls(sessions, tavily)

    @classmethod
    def with_fixture(
        cls, sessions: async_sessionmaker[AsyncSession], recording_path: Path
    ) -> WebSearch:
        """A search for the scripted mode (CHAT_REPLIES=scripted): it answers from a recorded Tavily
        reply and calls no one. The widget is built as a real search's is, labelled Web search with
        the retrieval date of this run.

        The one recording stands in for every built query, because the evaluations ask about many
        places and topics and score the built query, not the result text. The widget's `question`
        is still the built query's own label, so nothing claims the results are about another
        place. For scripted mode and evaluations only: production refuses scripted mode
        (`Settings`), so no traveller is ever shown these results."""
        recording = json.loads(recording_path.read_text(encoding="utf-8"))

        async def recorded(query: SearchQuery) -> WebResults:
            return results_widget(query.label, recording["response"], datetime.now(UTC))

        return cls(sessions, recorded)

    async def __call__(self, query: SearchQuery) -> WebResults | SearchRefused:
        if not isinstance(query, SearchQuery):
            raise TypeError("web_search takes a SearchQuery built from the place and topic lists")
        trip_id = bound_trip()
        trip = None
        if trip_id is not None:
            async with self.sessions() as session:
                trip = await load_trip(session, trip_id)
        if trip is None:
            log.info("web_search_refused", reason="no_trip")
            return SearchRefused(reason="no_trip")
        return await self.raw(query)
