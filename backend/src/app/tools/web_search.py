"""The Tavily web search, as the `web_results` widget (build plan 2, Task 15; design 6b.5).

`raw_search` is private to `app.tools`. It takes a `SearchQuery` (a place and a topic from Layover's
lists) and sends only its `text`, never any words the traveller typed (`INTENT-05`). Agents, the
supervisor and the MCP server call the checked `web_search` in `app.tools.query_check`. An import
contract in `backend/pyproject.toml` keeps every other package away from this module.

One call is one basic search (1 Tavily credit), `POST https://api.tavily.com/search` with the key in
the `Authorization: Bearer` header, never in the URL
(https://docs.tavily.com/documentation/api-reference/endpoint/search, read 3 Dec 2026). Tavily's own
generated answer, raw page content and images are not asked for: Layover shows short quotes from
the pages' snippets with their links, labelled Web search with the retrieval date (decision 0017),
and takes no figure from them.

States: `filled` with at least one result that has a title, an http or https link and some words;
`empty` when none does; `error` (labelled Unavailable) when there is no key, the call times out or
fails, or the reply can't be read. Nothing here logs the question, the reply or the key.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog
from pydantic import HttpUrl, SecretStr, TypeAdapter, ValidationError

from app.contract.common import SourceLabel
from app.contract.widgets.web_results import WebResult, WebResults
from app.tools.search_query import SearchQuery

log = structlog.get_logger()

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
SOURCE = "Tavily web search"
# At most this many results are asked for and shown.
MAX_RESULTS = 5
# A quote is the start of the page's snippet, at most this many characters, cut at a word.
QUOTE_CHARS = 300
TIMEOUT = httpx.Timeout(10.0)

_URL: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)


def search_body(text: str) -> dict[str, Any]:
    """The request body: one basic search, with nothing extra asked for."""
    return {
        "query": text,
        "search_depth": "basic",
        "max_results": MAX_RESULTS,
        "include_answer": False,
        "include_raw_content": False,
        "include_images": False,
    }


def _quote(content: str) -> str:
    words = " ".join(content.split())
    if len(words) <= QUOTE_CHARS:
        return words
    cut = words[:QUOTE_CHARS].rsplit(" ", 1)[0].rstrip(" ,;:.-")
    return f"{cut}…"


def _result(raw: object) -> WebResult | None:
    """One usable result, or None: a title, an http or https link and some words are needed."""
    if not isinstance(raw, dict):
        return None
    title, url, content = raw.get("title"), raw.get("url"), raw.get("content")
    if not (isinstance(title, str) and isinstance(url, str) and isinstance(content, str)):
        return None
    title, quote = " ".join(title.split()), _quote(content)
    # A snippet that is raw data (a page's JSON) is not a quote a traveller can read.
    if not title or not quote or quote[0] in "{[":
        return None
    try:
        link = _URL.validate_python(url)
    except ValidationError:
        return None
    if link.scheme not in ("http", "https"):
        return None
    return WebResult(title=title, url=link, quote=quote)


def _error(question: str) -> WebResults:
    return WebResults(
        kind="web_results",
        state="error",
        question=question,
        sources=[SourceLabel(status="unavailable", source=SOURCE)],
    )


async def raw_search(
    query: SearchQuery,
    *,
    api_key: SecretStr | None,
    transport: httpx.AsyncBaseTransport | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> WebResults:
    """Search the web once for `query`. Never raises for a failed search: that is `error`."""
    question = query.label
    if api_key is None:
        log.warning("web_search_failed", reason="no_key")
        return _error(question)
    headers = {"Authorization": f"Bearer {api_key.get_secret_value()}"}
    try:
        async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
            response = await client.post(
                TAVILY_SEARCH_URL, json=search_body(query.text), headers=headers
            )
        if response.status_code != 200:
            log.warning("web_search_failed", reason="status", status=response.status_code)
            return _error(question)
        reply = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("web_search_failed", reason=type(exc).__name__)
        return _error(question)
    return results_widget(question, reply, now())


def results_widget(question: str, reply: object, retrieved: datetime) -> WebResults:
    """The widget for a Tavily reply (live, or the scripted mode's recorded one)."""
    raw_results = reply.get("results") if isinstance(reply, dict) else None
    results = [r for r in map(_result, raw_results or []) if r is not None][:MAX_RESULTS]
    label = SourceLabel(status="web_search", source=SOURCE, captured_at=retrieved)
    return WebResults(
        kind="web_results",
        state="filled" if results else "empty",
        question=question,
        results=results,
        retrieved_at=retrieved if results else None,
        sources=[label],
    )
