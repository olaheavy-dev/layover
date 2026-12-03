"""Layover's own MCP server (build plan 2, Task 17; decisions 0009 and 0013).

One server serves Layover's tools to any MCP client:

- `find_departure(place)`: the UK departure lookup (app/tools/airports.py), as data;
- `web_search(query)`: the checked web search (app/tools/query_check.py). The check runs inside
  it, against the trip the server bound with `bind_trip` before the run; a client can't name a
  trip (extra arguments are ignored), so a client with no bound trip is refused. `raw_search` is
  never served.

Keys come from settings only, through the `WebSearch` the server is built with; no tool takes a
key, a link or a trip. Clients connect in process (`mcp.Client(server)`, the MCP Python SDK 2.3
README: https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/README.md); a task the
client starts inside `bind_trip` sees the bound trip.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.contract.widgets.web_results import WebResults
from app.tools.airports import DepartureAnswer, departure_answer
from app.tools.query_check import SearchRefused, WebSearch

TOOLS = ("find_departure", "web_search")


def build_server(search: WebSearch) -> MCPServer:
    server = MCPServer(
        "layover",
        instructions="Layover's tools: UK departure airports and a checked web search.",
    )

    @server.tool(name="find_departure")
    def find_departure(place: str) -> DepartureAnswer:
        """Check whether the traveller's words name a UK airport, a UK city's airports, a place
        outside the UK, or nothing Layover knows. Returns the matching options from Layover's
        airport data."""
        return departure_answer(place)

    @server.tool(name="web_search")
    async def web_search(query: str) -> WebResults | SearchRefused:
        """Search the web for one travel question. The query must hold no part of the trip:
        no names, money, numbers, dates or months, stay length, who is going, UK airports or the
        trip name. A query that does is refused and nothing is searched."""
        return await search(query)

    return server
