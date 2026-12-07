"""The Tavily client (build plan 2, Task 15): one basic search, mapped to the `web_results` widget.

The merge check replays tests/recorded/tavily/*.json (captured by the `live` test at the end of this
file, never in `make check`). Expected values are read from the recording, never typed here.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import HttpUrl, SecretStr, TypeAdapter

from app.contract.widgets.web_results import WebResults
from app.settings import Settings
from app.tools.search_query import PlaceAsk, SearchQuery, build_query
from app.tools.web_search import (
    QUOTE_CHARS,
    SOURCE,
    TAVILY_SEARCH_URL,
    raw_search,
    search_body,
)
from tests.recorded_check import RECORDED_DIR, find_secrets, load_recording

pytestmark = pytest.mark.anyio

KEY = SecretStr("tvly-test-key-not-real")
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
RECORDING = "lisbon-public-transport"
# The replayed reply is the recorded one, and the recording's request is the one the `live` test
# sent: built from the lists, never typed (decision 0019, #212).
_BUILT = build_query([PlaceAsk(name="Lisbon", country="Portugal")], "public_transport")
assert isinstance(_BUILT, SearchQuery)
QUERY = _BUILT


def replay(
    response: dict[str, Any] | None = None,
    *,
    status: int = 200,
    seen: list[httpx.Request] | None = None,
) -> httpx.MockTransport:
    """A transport that answers with the recorded reply (or the given one), keeping each request."""
    body = response if response is not None else load_recording("tavily", RECORDING).response

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler)


async def search(transport: httpx.AsyncBaseTransport, query: SearchQuery = QUERY) -> WebResults:
    return await raw_search(query, api_key=KEY, transport=transport, now=lambda: NOW)


async def test_results_map_to_title_url_and_quote() -> None:
    # A snippet that is raw JSON (the first recorded result is) is left out.
    recorded = [
        r
        for r in load_recording("tavily", RECORDING).response["results"]
        if not r["content"].lstrip().startswith(("{", "["))
    ]
    assert recorded
    widget = await search(replay())
    assert widget.state == "filled"
    assert widget.question == QUERY.label == "Lisbon, Portugal · public transport"
    assert widget.retrieved_at == NOW
    assert len(widget.results) == len(recorded)
    for result, raw in zip(widget.results, recorded, strict=True):
        assert result.title == raw["title"]
        assert result.url == TypeAdapter(HttpUrl).validate_python(raw["url"])
        # A quote is the start of the page's snippet, never other words.
        snippet = " ".join(raw["content"].split())
        assert snippet.startswith(result.quote.removesuffix("…"))
        assert len(result.quote) <= QUOTE_CHARS + 1


async def test_the_label_is_web_search_never_live_or_cached() -> None:
    """WIDGET-15 and decision 0017."""
    widget = await search(replay())
    assert [s.status for s in widget.sources] == ["web_search"]
    assert widget.sources[0].source == SOURCE
    assert widget.sources[0].captured_at == NOW


async def test_one_basic_search_with_the_key_in_a_header_never_the_url() -> None:
    seen: list[httpx.Request] = []
    await search(replay(seen=seen))
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == TAVILY_SEARCH_URL
    assert request.headers["authorization"] == f"Bearer {KEY.get_secret_value()}"
    assert KEY.get_secret_value() not in str(request.url)
    sent = json.loads(request.content)
    assert sent == search_body(QUERY.text)
    assert sent["query"] == "Lisbon, Portugal public transport"
    assert sent["search_depth"] == "basic"
    assert KEY.get_secret_value() not in request.content.decode()


async def test_no_results_is_empty() -> None:
    widget = await search(replay({"query": QUERY.text, "results": [], "images": []}))
    assert widget.state == "empty"
    assert widget.results == []


async def test_results_with_no_usable_link_or_words_are_left_out() -> None:
    reply = {
        "results": [
            {"title": "A", "url": "javascript:alert(1)", "content": "words"},
            {"title": "", "url": "https://example.org/b", "content": "words"},
            {"title": "C", "url": "https://example.org/c", "content": "   "},
            {"title": "D", "url": "ftp://example.org/d", "content": "words"},
            {"title": "E", "url": "https://example.org/e", "content": '{"temp_c": 18}'},
            "not a result",
        ]
    }
    assert (await search(replay(reply))).state == "empty"


async def test_a_long_snippet_is_cut_at_a_word_with_an_ellipsis() -> None:
    long = " ".join(["word"] * 200)
    reply = {"results": [{"title": "T", "url": "https://example.org/t", "content": long}]}
    quote = (await search(replay(reply))).results[0].quote
    assert quote.endswith("…")
    assert len(quote) <= QUOTE_CHARS + 1
    assert long.startswith(quote.removesuffix("…"))
    assert not quote.removesuffix("…").endswith(" ")


async def test_a_timeout_is_error_labelled_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    widget = await search(httpx.MockTransport(handler))
    assert widget.state == "error"
    assert [s.status for s in widget.sources] == ["unavailable"]
    assert widget.results == []


@pytest.mark.parametrize("status", [400, 401, 429, 432, 500])
async def test_a_failed_reply_is_error(status: int) -> None:
    widget = await search(replay({"detail": {"error": "x"}}, status=status))
    assert widget.state == "error"
    assert [s.status for s in widget.sources] == ["unavailable"]


async def test_a_reply_that_is_not_json_is_error() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>"))
    assert (await search(transport)).state == "error"


async def test_without_a_key_nothing_is_sent() -> None:
    seen: list[httpx.Request] = []
    widget = await raw_search(QUERY, api_key=None, transport=replay(seen=seen), now=lambda: NOW)
    assert widget.state == "error"
    assert seen == []


async def test_failures_never_log_the_query_or_the_key(
    capsys: pytest.CaptureFixture[str],
) -> None:
    await search(replay({"detail": "x"}, status=401))
    out = capsys.readouterr()
    logged = out.out + out.err
    assert QUERY.text not in logged
    assert KEY.get_secret_value() not in logged


def test_the_recording_has_its_date_source_and_no_key() -> None:
    recording = load_recording("tavily", RECORDING)
    assert recording.captured_at <= date.today()
    # The whole body, and the query in it, is what the search sends for QUERY today (#212).
    assert recording.request["json"] == search_body(QUERY.text)
    path = RECORDED_DIR / "tavily" / f"{RECORDING}.json"
    assert find_secrets(json.loads(path.read_text(encoding="utf-8"))) == []
    assert "tvly-" not in path.read_text(encoding="utf-8")


@pytest.mark.live
async def test_live_search_records_the_reply() -> None:
    """Calls Tavily once (one basic search, 1 credit) and rewrites the recording. Run by hand with
    TAVILY_API_KEY set: `uv run pytest tests/tools/test_web_search.py -m live`."""
    key = Settings(_env_file=None).tavily_api_key
    if key is None:
        pytest.skip("TAVILY_API_KEY is not set")
    captured: dict[str, Any] = {}

    class Keep(httpx.AsyncBaseTransport):
        """Sends through an ordinary client (so the environment's proxy settings apply) and keeps
        the request body and the reply. Headers are not kept, so the key never reaches the file."""

        def __init__(self) -> None:
            self.inner = httpx.AsyncClient()

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            response = await self.inner.send(request)
            await response.aread()
            captured["request"] = {
                "method": request.method,
                "url": str(request.url),
                "json": json.loads(request.content),
            }
            captured["response"] = response.json()
            return httpx.Response(response.status_code, content=response.content)

    keep = Keep()
    try:
        widget = await raw_search(QUERY, api_key=key, transport=keep)
    finally:
        await keep.inner.aclose()
    assert widget.state in ("filled", "empty")
    recording = {
        "provider": "tavily",
        "captured_at": date.today().isoformat(),
        "source": "https://docs.tavily.com/documentation/api-reference/endpoint/search",
        "request": captured["request"],
        "response": captured["response"],
    }
    assert find_secrets(recording) == []
    path = Path(RECORDED_DIR) / "tavily" / f"{RECORDING}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(recording, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
