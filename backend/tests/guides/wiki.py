"""A stand-in for Wikidata and Wikivoyage, answering in the MediaWiki Action API's shapes
(https://www.wikidata.org/w/api.php?action=help&modules=wbgetentities,
https://www.mediawiki.org/wiki/API:Revisions), and the recorded Lisbon answers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from tests.recorded_check import load_recording

WIKIDATA = "www.wikidata.org"
WIKIVOYAGE = "en.wikivoyage.org"


@dataclass
class Page:
    title: str
    wikitext: str
    revid: int = 100
    timestamp: str = "2026-11-02T23:30:00Z"
    item: str | None = None  # the page's own Wikidata item, when not the place asked about
    disambiguation: bool = False
    deleted: bool = False  # the item still links to it, and it is not there


def sitelinks(qid: str, title: str | None) -> dict[str, Any]:
    links = {} if title is None else {"enwikivoyage": {"site": "enwikivoyage", "title": title}}
    return {"entities": {qid: {"type": "item", "id": qid, "sitelinks": links}}, "success": 1}


def answer(qid: str, page: Page) -> dict[str, Any]:
    props: dict[str, str] = {"wikibase_item": page.item or qid}
    if page.disambiguation:
        props["disambiguation"] = ""
    revision = {
        "revid": page.revid,
        "timestamp": page.timestamp,
        "slots": {"main": {"content": page.wikitext}},
    }
    entry = {"title": page.title, "pageprops": props, "revisions": [revision]}
    return {"query": {"pages": [entry]}}


@dataclass
class Wiki:
    """Guides by place ID. `failure`, when set, answers every call."""

    pages: dict[str, Page] = field(default_factory=dict)
    failure: httpx.Response | Exception | None = None
    seen: list[httpx.Request] = field(default_factory=list)
    hold: asyncio.Barrier | None = None  # Wikivoyage answers once this many are waiting
    meanwhile: Callable[[], Awaitable[object]] | None = None  # runs before Wikivoyage answers

    async def handle(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        if isinstance(self.failure, Exception):
            raise self.failure
        if self.failure is not None:
            return self.failure
        if request.url.host == WIKIDATA:
            qid = request.url.params["ids"]
            page = self.pages.get(qid)
            return httpx.Response(200, json=sitelinks(qid, page.title if page else None))
        assert request.url.host == WIKIVOYAGE
        title = request.url.params["titles"]
        qid, page = next((q, p) for q, p in self.pages.items() if p.title == title)
        if self.meanwhile is not None:
            await self.meanwhile()
        if page.deleted:
            gone = {"title": title, "missing": True}
            return httpx.Response(200, json={"query": {"pages": [gone]}})
        if self.hold is not None:
            await asyncio.wait_for(self.hold.wait(), 5)
        return httpx.Response(200, json=answer(qid, page))

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle))


def recorded(provider: str, name: str) -> dict[str, Any]:
    return load_recording(provider, name).response


def recorded_client() -> tuple[httpx.AsyncClient, list[httpx.Request]]:
    """A client that answers with the recordings for Lisbon and for Andkhoy, which has no guide."""
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == WIKIVOYAGE:
            return httpx.Response(200, json=recorded("wikivoyage", "guide-lisbon"))
        name = {"Q597": "sitelink-lisbon", "Q1054127": "sitelink-andkhoy"}
        return httpx.Response(200, json=recorded("wikidata", name[request.url.params["ids"]]))

    return httpx.AsyncClient(transport=httpx.MockTransport(handle)), seen
