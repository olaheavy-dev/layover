"""The checked web search (build plan 2, Task 16; `INTENT-05`; #199, #202).

It accepts only a `SearchQuery` (one listed place and one listed topic), and only for a trip the
server bound. The traveller's words never reach `raw_search`: the query is built from the lists.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.common import SourceLabel
from app.contract.widgets.web_results import WebResults
from app.tools.query_check import SearchRefused, WebSearch, bind_trip, bound_trip
from app.tools.search_query import PlaceAsk, SearchQuery, build_query
from app.tools.web_search import raw_search
from app.trips.store import append_message, create_trip

pytestmark = pytest.mark.anyio


def lisbon_taxis() -> SearchQuery:
    query = build_query([PlaceAsk(name="Lisbon", country="Portugal")], "taxis")
    assert isinstance(query, SearchQuery)
    return query


class Raw:
    """Stands in for `raw_search` and keeps each query it is given."""

    def __init__(self) -> None:
        self.queries: list[SearchQuery] = []

    async def __call__(self, query: SearchQuery) -> WebResults:
        self.queries.append(query)
        now = datetime(2026, 12, 3, tzinfo=UTC)
        return WebResults(
            kind="web_results",
            state="empty",
            question=query.label,
            sources=[SourceLabel(status="web_search", source="Tavily web search", captured_at=now)],
        )


@pytest.fixture
def sessions(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


async def a_trip(db_session: AsyncSession, *messages: str) -> str:
    trip_id = await create_trip(db_session)
    for index, text in enumerate(messages):
        await append_message(db_session, trip_id, "traveller", text, [], f"m-{index}")
    await db_session.commit()
    return trip_id


async def test_a_bound_trip_is_searched_with_the_query_given(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """Whoever calls `web_search` (the supervisor or an MCP client), a bound, stored trip is
    searched with exactly the query it is given."""
    trip_id = await a_trip(db_session, "Lisbon please")
    raw = Raw()
    query = lisbon_taxis()
    with bind_trip(trip_id):
        answer = await WebSearch(sessions, raw)(query)
    assert isinstance(answer, WebResults)
    assert raw.queries == [query]


async def test_unknown_trip_id_refuses_search(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    raw = Raw()
    search = WebSearch(sessions, raw)
    no_bound_trip = await search(lisbon_taxis())
    with bind_trip("an-unknown-trip-id-xxxx"):
        unknown = await search(lisbon_taxis())
    for answer in (no_bound_trip, unknown):
        assert isinstance(answer, SearchRefused)
        assert answer.reason == "no_trip"
    assert raw.queries == []


async def test_web_search_rejects_a_string(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """Free text can't be passed in, even by a caller that ignores the types: it raises before
    anything is loaded or sent."""
    trip_id = await a_trip(db_session, "Lisbon please")
    raw = Raw()
    with bind_trip(trip_id), pytest.raises(TypeError):
        await WebSearch(sessions, raw)("Lisbon taxis")  # type: ignore[arg-type]
    assert raw.queries == []


async def test_web_search_sends_only_the_built_query(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """INTENT-05 on the real request: the trip holds a name, an airport city and an email, and the
    body that reaches Tavily holds the built query and none of them."""
    trip_id = await a_trip(
        db_session, "I'm Sarah, flying from Manchester, my email is a@b.com", "Lisbon taxis?"
    )
    bodies: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content.decode())
        return httpx.Response(200, json={"results": []})

    transport = httpx.MockTransport(handler)

    async def tavily(query: SearchQuery) -> WebResults:
        return await raw_search(query, api_key=SecretStr("tvly-test-key"), transport=transport)

    with bind_trip(trip_id):
        answer = await WebSearch(sessions, tavily)(lisbon_taxis())
    assert isinstance(answer, WebResults)
    [sent] = bodies
    # The query is the list words only: place, country, topic words (spec, "Building the query").
    assert json.loads(sent)["query"] == "Lisbon, Portugal taxis and ride apps"
    for detail in ("Sarah", "Manchester", "a@b.com"):
        assert detail not in sent


async def test_web_results_question_is_the_label(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The widget shows the traveller what was searched: the place and topic, not their words."""
    trip_id = await a_trip(db_session, "Lisbon please")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"results": []}))

    async def tavily(query: SearchQuery) -> WebResults:
        return await raw_search(query, api_key=SecretStr("tvly-test-key"), transport=transport)

    with bind_trip(trip_id):
        answer = await WebSearch(sessions, tavily)(lisbon_taxis())
    assert isinstance(answer, WebResults)
    assert answer.question == "Lisbon, Portugal · taxis and ride apps"


def test_a_bound_trip_ends_with_its_block() -> None:
    assert bound_trip() is None
    with bind_trip("trip-a"):
        assert bound_trip() == "trip-a"
    assert bound_trip() is None


def test_the_scripted_search_copy_matches_the_tavily_recording() -> None:
    """The app reads a copy under src/app/data/ (it never reads the tests folder); a refreshed
    recording must be copied over it."""
    from app.main import SCRIPTED_SEARCH
    from tests.recorded_check import RECORDED_DIR

    recording = RECORDED_DIR / "tavily" / "lisbon-public-transport.json"
    assert SCRIPTED_SEARCH.read_bytes() == recording.read_bytes()


async def test_the_fixture_search_answers_from_the_recording_and_calls_no_one(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    from app.main import SCRIPTED_SEARCH

    trip_id = await a_trip(db_session, "How do I get around Lisbon?")
    search = WebSearch.with_fixture(sessions, SCRIPTED_SEARCH)
    transit = build_query([PlaceAsk(name="Lisbon", country="Portugal")], "public_transport")
    assert isinstance(transit, SearchQuery)
    before = datetime.now(UTC)
    with bind_trip(trip_id):
        answer = await search(transit)
    assert isinstance(answer, WebResults)
    recorded = json.loads(SCRIPTED_SEARCH.read_text(encoding="utf-8"))["response"]["results"]
    assert answer.state == "filled"
    assert answer.results
    assert {str(r.url) for r in answer.results} <= {r["url"] for r in recorded}
    [label] = answer.sources
    assert label.status == "web_search"
    assert label.captured_at is not None
    assert label.captured_at >= before
    assert answer.retrieved_at == label.captured_at
    # One recording stands in for every built query (the evaluations ask about many places and
    # topics): a different query gets the recorded results, labelled with its own question.
    porto = build_query([PlaceAsk(name="Porto", country="Portugal")], "taxis")
    assert isinstance(porto, SearchQuery)
    with bind_trip(trip_id):
        other = await search(porto)
    assert isinstance(other, WebResults)
    assert other.state == "filled"
    assert [str(r.url) for r in other.results] == [str(r.url) for r in answer.results]
    assert other.question == porto.label != answer.question
    assert other.sources[0].status == "web_search"
    # The bound-trip check still applies.
    assert isinstance(await search(transit), SearchRefused)
