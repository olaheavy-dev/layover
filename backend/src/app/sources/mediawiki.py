"""The MediaWiki Action API calls Layover makes of Wikivoyage and Wikipedia
(https://www.mediawiki.org/wiki/API:Query): one `GET` for one page by its title, with the project's
User-Agent (https://foundation.wikimedia.org/wiki/Policy:User-Agent_policy) and no retry.

A stored guide takes up to three such calls: its title from Wikidata, asked again for another item
when the place is in the table of guide items (`app.sources.guide_items`), then the page.

A page is used only when its Wikidata item is the place's own, or the table's item for the place,
so a title that leads to another place gives nothing.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

import httpx

from app.sources.errors import SourceFailed
from app.sources.osm_dining import USER_AGENT


class PageTooLarge(SourceFailed):
    """The answer is over the caller's size limit, so it was not read to the end."""


async def query(
    api_url: str,
    params: dict[str, str],
    *,
    client: httpx.AsyncClient,
    limit_s: float,
    max_bytes: int | None = None,
) -> Any:
    """The answer's JSON. Raises `SourceFailed` on a status other than 200 (`PageTooLarge` past
    `max_bytes`), `httpx.HTTPError` on a failed call and `ValueError` on an answer that is not
    JSON."""
    body = bytearray()
    async with client.stream(
        "GET", api_url, params=params, headers={"User-Agent": USER_AGENT}, timeout=limit_s
    ) as answer:
        if answer.status_code != 200:
            raise SourceFailed(f"http {answer.status_code}")
        async for chunk in answer.aiter_bytes():
            body += chunk
            if max_bytes is not None and len(body) > max_bytes:
                raise PageTooLarge("too large")
    return json.loads(bytes(body))


def page_about(payload: Any, qid: str) -> dict[str, Any] | None:
    """The one page of a `formatversion=2` query when it is about `qid`, else None (no page, or
    another place's). Raises `SourceFailed` on an API error (`ratelimited` included) or a shape it
    cannot read."""
    if not isinstance(payload, dict) or isinstance(payload.get("error"), dict):
        raise SourceFailed("api error")
    found = payload.get("query")
    pages = found.get("pages") if isinstance(found, dict) else None
    if not isinstance(pages, list):
        raise SourceFailed("unexpected shape")
    if len(pages) != 1 or not isinstance(pages[0], dict) or pages[0].get("missing"):
        return None
    props = pages[0].get("pageprops")
    if not isinstance(props, dict) or props.get("wikibase_item") != qid:
        return None  # a page about another thing: never a guess
    if not isinstance(pages[0].get("title"), str):
        raise SourceFailed("unexpected shape")
    return pages[0]


def page_url(base: str, title: str) -> str:
    return base + quote(title.replace(" ", "_"), safe="_(),")
