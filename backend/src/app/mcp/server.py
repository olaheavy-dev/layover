"""Layover's own MCP server (build plan 2, Task 17; decisions 0009 and 0013).

One server serves Layover's tools to any MCP client:

- `find_departure(place)`: the UK departure lookup (app/tools/airports.py), as data;
- `web_search(place, topic, country)`: the checked web search (app/tools/query_check.py). The
  query is built on the server from Layover's place and topic lists (`build_query`), so a client
  can't send free text. It runs only against the trip the server bound with `bind_trip` before the
  run; a client can't name a trip (extra arguments are ignored), so a client with no bound trip is
  refused. `raw_search` is never served.
- `place_fact(kind, month, amount)`: one of the trip panel's facts (app/facts/asking.py), for the
  place the server bound with `bind_place` before the run. A client names no place, at most four
  calls are answered for one question, and nothing is saved.
- `search_guides()`: searches the bound place's travel guide with the traveller's own question
  (app/facts/asking.py). It takes nothing from the client and gives back a status only, never the
  guide's text: anyone can edit a guide.

Keys come from settings only, through the search the server is built with; no tool takes a key,
a link or a trip. Layover's agents connect in process (`mcp.Client(server)`, the MCP Python SDK
2.3 README: https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/README.md), through
MAF's MCP tool (app/llm/maf/mcp.py); a task the client starts inside `bind_trip` sees the bound
trip. The same server is served over streamable HTTP at `/mcp/` for local and test runs
(`http_app`), stateless and with JSON replies, and closed in production (a 503 problem) like the
chat routes until step 7's limits. An HTTP client has no bound trip, so its searches are refused.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import Field, ValidationError
from starlette.types import ASGIApp, Receive, Scope, Send

from app.contract.facts import FactKind
from app.contract.widgets.web_results import WebResults
from app.facts import asking
from app.problems import problem_response
from app.tools.airports import DepartureAnswer, departure_answer
from app.tools.query_check import SearchRefused
from app.tools.search_query import NotSearchable, PlaceAsk, SearchQuery, build_query
from app.tools.search_topics import TOPICS, TopicId

WEB_SEARCH_DESCRIPTION = (
    "Search the web about one place and one topic. Only places on Layover's list and topics on "
    "its list are searched; nothing else is sent. place: the name of one city, town, island, "
    "region or country outside the UK. topic: one of " + ", ".join(TOPICS) + ". country: the "
    "place's country, when its name could mean places in more than one country."
)
PLACE_FACT_DESCRIPTION = (
    "Get one fact about the place this question is about; Layover has already chosen the place. "
    "kind: map, place_intro (what the place is), climate_chart (typical weather), "
    "sea_conditions (sea temperature), daylight (sunrise and sunset), time_difference, "
    "public_holidays or money (currency and exchange rate). month: 1 to 12, only for a month "
    "the question names; call once for each month. With no month, the trip's month is used, and "
    "time_difference uses today's date. amount: only for money, a sum in pounds exactly as the "
    'question writes it, such as "£500". Never add, multiply or convert it.'
)
SEARCH_GUIDES_DESCRIPTION = (
    "Search the travel guide to the place this question is about, with the traveller's own "
    "question; Layover has already chosen the place. It returns a status only: Layover picks and "
    "quotes the passages itself. Not for entry, health or safety questions."
)
TOOLS = ("find_departure", "web_search", "place_fact", "search_guides")
RETRY_AFTER = {"Retry-After": "300"}

SearchFn = Callable[[SearchQuery], Awaitable[WebResults | SearchRefused]]


def build_server(
    search: SearchFn,
    *,
    on_not_searchable: Callable[[NotSearchable, str], None] | None = None,
    facts: asking.FactAccess | None = None,
) -> MCPServer:
    """`on_not_searchable` (the baseline's) is told why a question could not be searched, and the
    topic it was about, so its reply can use the same fixed wording and guards as the team's.
    Without `facts`, `place_fact` and `search_guides` answer that there is no place."""
    server = MCPServer(
        "layover",
        instructions=(
            "Layover's tools: UK departure airports, a checked web search, facts about a place and "
            "its travel guide."
        ),
    )

    @server.tool(name="find_departure")
    def find_departure(place: str) -> DepartureAnswer:
        """Check whether the traveller's words name a UK airport, a UK city's airports, a place
        outside the UK, or nothing Layover knows. Returns the matching options from Layover's
        airport data."""
        return departure_answer(place)

    @server.tool(name="web_search", description=WEB_SEARCH_DESCRIPTION)
    async def web_search(
        place: str, topic: TopicId, country: str | None = None
    ) -> WebResults | SearchRefused | NotSearchable:
        try:
            ask = PlaceAsk(name=place, country=country)
        except ValidationError:
            refused = NotSearchable(reason="no_place")  # longer than any listed name
            if on_not_searchable is not None:
                on_not_searchable(refused, topic)
            return refused
        query = build_query([ask], topic)
        if isinstance(query, NotSearchable):
            if on_not_searchable is not None:
                on_not_searchable(query, topic)
            return query
        return await search(query)

    @server.tool(name="place_fact", description=PLACE_FACT_DESCRIPTION)
    async def place_fact(
        kind: FactKind,
        month: Annotated[int | None, Field(ge=1, le=12)] = None,
        amount: str | None = None,
    ) -> dict[str, Any]:
        return await asking.place_fact(facts, kind, month, amount)

    @server.tool(name="search_guides", description=SEARCH_GUIDES_DESCRIPTION)
    async def search_guides() -> dict[str, Any]:
        return await asking.search_guides(facts)

    return server


class ClosedInProduction:
    """Answers every HTTP request with a 503 problem while APP_ENV is production (read per request,
    as the chat routes do), and passes the rest to the MCP app."""

    def __init__(self, app: ASGIApp, is_production: Callable[[], bool]) -> None:
        self._app = app
        self._is_production = is_production

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "lifespan" and self._is_production():
            if scope["type"] != "http":
                return  # nothing else is served; the connection is never accepted
            response = problem_response(
                503, detail="Layover's tools are not open yet.", headers=RETRY_AFTER
            )
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)


def http_app(server: MCPServer, is_production: Callable[[], bool]) -> ASGIApp:
    """The server over streamable HTTP, at the mount's root. The SDK's DNS rebinding protection
    stays on (local host names only). Run `server.session_manager.run()` in the app's lifespan."""
    inner = server.streamable_http_app(
        streamable_http_path="/", stateless_http=True, json_response=True
    )
    return ClosedInProduction(inner, is_production)
