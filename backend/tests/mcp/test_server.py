"""Layover's own MCP server (build plan 2, Task 17; decision 0009): the tools any MCP client sees.

Clients connect in process (`mcp.Client(server)`), as the agents will; nothing here calls Tavily.
"""

from __future__ import annotations

import inspect
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.common import SourceLabel
from app.contract.widgets.web_results import WebResult, WebResults
from app.mcp.server import TOOLS, build_server
from app.tools.airports import departure_answer
from app.tools.query_check import WebSearch, bind_trip
from app.tools.search_query import PlaceAsk, SearchQuery, build_query
from app.tools.search_topics import TOPICS
from app.trips.store import append_message, create_trip
from mcp import Client
from tests.app_start import app_started

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)


class Raw:
    """Stands in for Tavily and counts its calls."""

    def __init__(self) -> None:
        self.questions: list[str] = []

    async def __call__(self, query: SearchQuery) -> WebResults:
        self.questions.append(query.text)
        return WebResults(
            kind="web_results",
            state="filled",
            question=query.label,
            retrieved_at=NOW,
            results=[WebResult(title="T", url="https://example.org/t", quote="Q")],
            sources=[SourceLabel(status="web_search", source="Tavily web search", captured_at=NOW)],
        )


@pytest.fixture
def sessions(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


async def call(server: Any, name: str, arguments: dict[str, Any]) -> Any:
    async with Client(server) as client:
        result = await client.call_tool(name, arguments)
    assert not result.is_error
    return result.structured_content


async def test_the_server_lists_its_four_tools_only(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """The checked web_search is served; raw_search never is."""
    async with Client(build_server(WebSearch(sessions, Raw()))) as client:
        tools = (await client.list_tools()).tools
    names = ["find_departure", "place_fact", "search_guides", "web_search"]
    assert sorted(t.name for t in tools) == names
    assert TOOLS == ("find_departure", "web_search", "place_fact", "search_guides")
    # No place and no words: the server binds the place and takes the traveller's own question.
    guides = next(t for t in tools if t.name == "search_guides")
    assert guides.input_schema["properties"] == {}
    web = next(t for t in tools if t.name == "web_search")
    # A place, a topic and a country: no free query, trip, key or URL can be passed in.
    assert list(web.input_schema["properties"]) == ["place", "topic", "country"]
    departure = next(t for t in tools if t.name == "find_departure")
    assert list(departure.input_schema["properties"]) == ["place"]


@pytest.mark.parametrize("place", ["Bristol", "London", "Paris", "Atlantis", "MAN"])
async def test_find_departure_through_mcp_is_the_function(
    place: str, sessions: async_sessionmaker[AsyncSession]
) -> None:
    server = build_server(WebSearch(sessions, Raw()))
    assert await call(server, "find_departure", {"place": place}) == departure_answer(
        place
    ).model_dump(mode="json")


async def test_web_search_through_mcp_is_the_function(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "Lisbon please", [], "m-0")
    await db_session.commit()
    raw = Raw()
    search = WebSearch(sessions, raw)
    query = build_query([PlaceAsk(name="Lisbon", country="Portugal")], "public_transport")
    assert isinstance(query, SearchQuery)
    with bind_trip(trip_id):
        through_mcp = await call(
            build_server(search),
            "web_search",
            {"place": "Lisbon", "topic": "public_transport", "country": "Portugal"},
        )
        direct = await search(query)
    assert through_mcp == {"result": direct.model_dump(mode="json")}
    assert raw.questions == ["Lisbon, Portugal public transport"] * 2


async def test_mcp_web_search_schema_has_no_free_query(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with Client(build_server(WebSearch(sessions, Raw()))) as client:
        tools = (await client.list_tools()).tools
    web = next(t for t in tools if t.name == "web_search")
    assert sorted(web.input_schema["properties"]) == ["country", "place", "topic"]
    assert "query" not in web.input_schema["properties"]
    assert web.input_schema["required"] == ["place", "topic"]


async def test_mcp_search_builds_from_lists(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The query comes from the place and topic lists, never from what a client types: extra words
    in `place` are not a listed place, so nothing is searched."""
    trip_id = await create_trip(db_session)
    await append_message(db_session, trip_id, "traveller", "I'm Sarah, Lisbon in May?", [], "m-0")
    await db_session.commit()
    raw = Raw()
    server = build_server(WebSearch(sessions, raw))
    with bind_trip(trip_id):
        found = await call(
            server, "web_search", {"place": "Lisbon", "topic": "taxis", "country": "Portugal"}
        )
        sneaky = await call(
            server,
            "web_search",
            {"place": "Lisbon for Sarah in May", "topic": "taxis", "country": "Portugal"},
        )
    assert found["result"]["question"] == "Lisbon, Portugal · taxis and ride apps"
    assert raw.questions == ["Lisbon, Portugal taxis and ride apps"]
    assert sneaky["result"] == {"kind": "not_searchable", "reason": "no_place", "name": None}


async def test_mcp_unknown_topic_not_searched(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The topic is an enum in the input schema: anything else is refused by the SDK before the
    tool runs, and nothing is searched."""
    trip_id = await create_trip(db_session)
    await db_session.commit()
    raw = Raw()
    server = build_server(WebSearch(sessions, raw))
    with bind_trip(trip_id):
        async with Client(server) as client:
            answer = await client.call_tool(
                "web_search",
                {"place": "Lisbon", "topic": "is it safe at night", "country": "Portugal"},
            )
    assert answer.is_error
    assert raw.questions == []


async def test_mcp_topic_is_an_enum_of_the_listed_topics(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with Client(build_server(WebSearch(sessions, Raw()))) as client:
        tools = (await client.list_tools()).tools
    web = next(t for t in tools if t.name == "web_search")
    topic = web.input_schema["properties"]["topic"]
    assert sorted(topic["enum"]) == sorted(TOPICS)


async def test_mcp_place_over_100_characters_is_not_searched(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    trip_id = await create_trip(db_session)
    await db_session.commit()
    raw = Raw()
    server = build_server(WebSearch(sessions, raw))
    with bind_trip(trip_id):
        answer = await call(
            server, "web_search", {"place": "L" * 101, "topic": "taxis", "country": "Portugal"}
        )
    assert answer["result"] == {"kind": "not_searchable", "reason": "no_place", "name": None}
    assert raw.questions == []


async def test_mcp_search_refuses_without_bound_trip(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """The trip is bound on the server: a trip ID passed as an argument is ignored."""
    raw = Raw()
    server = build_server(WebSearch(sessions, raw))
    unbound = await call(
        server,
        "web_search",
        {"place": "Lisbon", "topic": "taxis", "country": "Portugal", "trip_id": "x" * 22},
    )
    assert unbound["result"] == {"kind": "search_refused", "reason": "no_trip"}
    assert raw.questions == []


async def test_keys_come_from_settings_never_from_tool_arguments(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    """Decision 0009: no tool takes a key, a link or a trip as an argument, and the server's code
    names no key: Tavily's comes from settings, inside the `WebSearch` it is built with."""
    import app.mcp.server as module

    async with Client(build_server(WebSearch(sessions, Raw()))) as client:
        tools = (await client.list_tools()).tools
    arguments = {name for t in tools for name in t.input_schema["properties"]}
    assert arguments == {"place", "topic", "country", "kind", "month", "amount"}
    source = inspect.getsource(module)
    for word in ("api_key", "tavily_api_key", "SecretStr", "get_settings", "environ"):
        assert word not in source, word


# Served over streamable HTTP at /mcp (local and test runs), closed in production.

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": "2025-06-18",
}


async def test_the_server_is_served_over_http_at_mcp(app: FastAPI) -> None:
    async with app_started(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as http:
            response = await http.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                headers=MCP_HEADERS,
            )
    assert response.status_code == 200, response.text
    names = sorted(t["name"] for t in response.json()["result"]["tools"])
    assert names == ["find_departure", "place_fact", "search_guides", "web_search"]


async def test_the_http_server_is_closed_in_production(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    """Like the chat routes until step 7's limits: a 503 problem when APP_ENV=production."""
    app.state.settings = app.state.settings.model_copy(update={"app_env": "production"})
    response = await client.post(
        "/mcp/",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        headers={**MCP_HEADERS, "Host": "127.0.0.1:8000"},
    )
    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["retry-after"]
    assert "find_departure" not in response.text


async def test_an_http_client_can_never_search(app: FastAPI) -> None:
    """Over HTTP there is no bound trip, so web_search is refused and Tavily is never called, even
    when the client names a trip."""
    raw = Raw()
    async with app_started(app) as manager:
        app.state.web_search = WebSearch(app.state.sessionmaker, raw)
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as http:
            response = await http.post(
                "/mcp/",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "web_search",
                        "arguments": {
                            "place": "Lisbon",
                            "topic": "taxis",
                            "country": "Portugal",
                            "trip_id": "x" * 22,
                        },
                    },
                },
                headers=MCP_HEADERS,
            )
    assert response.status_code == 200, response.text
    assert response.json()["result"]["structuredContent"]["result"]["reason"] == "no_trip"
    assert raw.questions == []


@pytest.mark.parametrize(
    ("headers", "status"),
    [({"Host": "evil.example"}, 421), ({"Origin": "https://evil.example"}, 403)],
)
async def test_dns_rebinding_protection_is_on(
    app: FastAPI, headers: dict[str, str], status: int
) -> None:
    """The SDK's default: only local host names and origins (the streamable HTTP server is for
    local and test runs)."""
    async with app_started(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as http:
            response = await http.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                headers={**MCP_HEADERS, **headers},
            )
    assert response.status_code == status


async def test_a_connection_sees_the_trip_bound_when_it_opened(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """Each run opens its own connection inside `bind_trip`: with no trip bound a search is
    refused, and with one bound it runs."""
    trip_a = await create_trip(db_session)
    await append_message(db_session, trip_a, "traveller", "Trams in Lisbon?", [], "m-0")
    await db_session.commit()
    raw = Raw()
    server = build_server(WebSearch(sessions, raw))
    arguments = {"place": "Lisbon", "topic": "taxis", "country": "Portugal"}
    refused = await call(server, "web_search", arguments)
    assert refused["result"]["reason"] == "no_trip"
    with bind_trip(trip_a):
        await call(server, "web_search", arguments)
    assert raw.questions == ["Lisbon, Portugal taxis and ride apps"]
