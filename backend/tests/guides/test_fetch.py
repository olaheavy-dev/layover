"""Tests for finding and reading a place's guide (app.guides.fetch), issue #436.

Expected failure before the module exists: `app.guides.fetch` cannot be imported.

A guide is found by the place's Wikidata item: its `enwikivoyage` sitelink
(https://www.wikidata.org/wiki/Special:ApiHelp/wbgetentities), then that page's current revision
(https://www.mediawiki.org/wiki/API:Revisions). The recordings are Lisbon's guide, cut to three
parts with phone, email and fax values emptied, and Andkhoy (Q1054127), which has no guide. The
`live` test rewrites them.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
import structlog

from app.guides import fetch
from app.guides.fetch import fetch_guide
from app.sources.errors import SourceFailed
from app.sources.wikivoyage_see import API_URL
from tests.guides.wiki import Page, Wiki, recorded, recorded_client, sitelinks
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets

# The generic client name recordings are made with: no project name or address in the call.
RECORDER = "data-refresh/1.0"
KEPT_SECTIONS = ("Get around", "Eat")
_EMPTIED = re.compile(r"(\|\s*(?:phone|tollfree|fax|email)\s*=)[^|}\n]*")
_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]+\.[\w.-]+")


def trimmed(wikitext: str) -> str:
    """The opening text and the kept sections, with no phone, fax or email."""
    parts = re.split(r"(?m)^(?===[^=])", wikitext)
    kept = [parts[0]] + [p for p in parts[1:] if p.split("\n")[0].strip("= ") in KEPT_SECTIONS]
    return _EMAIL.sub("", _EMPTIED.sub(r"\1", "".join(kept)))


@pytest.mark.anyio
async def test_fetch_guide_reads_the_page_the_place_item_links_to() -> None:
    client, seen = recorded_client()
    async with client:
        guide = await fetch_guide("Q597", client=client)
    assert guide is not None
    revision = recorded("wikivoyage", "guide-lisbon")["query"]["pages"][0]["revisions"][0]
    assert (guide.title, guide.revision) == ("Lisbon", revision["revid"])
    assert guide.revised_on == date.fromisoformat(revision["timestamp"][:10])
    assert guide.wikitext == revision["slots"]["main"]["content"]
    assert [dict(r.url.params) for r in seen] == [
        {
            "action": "wbgetentities",
            "format": "json",
            "ids": "Q597",
            "props": "sitelinks",
            "sitefilter": "enwikivoyage",
        },
        fetch.page_params("Lisbon"),
    ]


@pytest.mark.anyio
async def test_fetch_guide_gives_nothing_for_a_place_with_no_guide() -> None:
    client, seen = recorded_client()
    async with client:
        assert await fetch_guide("Q1054127", client=client) is None
    assert len(seen) == 1  # Wikivoyage is not asked


@pytest.mark.anyio
@pytest.mark.parametrize(
    "page",
    [
        Page("Victoria", "Text.", item="Q999"),  # the page is about another Victoria
        Page("Victoria", "Text.", disambiguation=True),
    ],
)
async def test_fetch_guide_never_takes_another_places_page(page: Page) -> None:
    async with Wiki({"Q2132": page}).client() as client:
        assert await fetch_guide("Q2132", client=client) is None


@pytest.mark.anyio
async def test_fetch_guide_asks_nothing_for_an_id_that_is_not_a_wikidata_item() -> None:
    wiki = Wiki()
    async with wiki.client() as client:
        assert await fetch_guide("Lisbon|Porto", client=client) is None
    assert wiki.seen == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(429),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"error": {"code": "ratelimited"}}),
        httpx.Response(200, json={"entities": []}),
        httpx.ReadTimeout("slow"),
    ],
)
async def test_fetch_guide_raises_when_it_cannot_be_read(
    failure: httpx.Response | Exception,
) -> None:
    async with Wiki(failure=failure).client() as client:
        with structlog.testing.capture_logs() as logs, pytest.raises(SourceFailed):
            await fetch_guide("Q597", client=client)
    assert [(e["event"], e["source"]) for e in logs] == [("guide_failed", "Wikivoyage")]


def test_the_lisbon_recording_holds_no_phone_or_email() -> None:
    text = recorded("wikivoyage", "guide-lisbon")["query"]["pages"][0]["revisions"][0]["slots"]
    assert trimmed(text["main"]["content"]) == text["main"]["content"]


def recording(provider: str, params: dict[str, str], answered: dict[str, Any]) -> str:
    source = fetch.WIKIDATA_URL if provider == "wikidata" else API_URL
    data = Recording(
        provider=provider,
        captured_at=datetime.now(UTC).date(),
        source=source,  # pydantic reads the string as a URL
        request={"method": "GET", "params": params, "user_agent": RECORDER},
        response=answered,
    ).model_dump(mode="json")
    assert find_secrets(data) == []
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def record(client: httpx.Client) -> None:
    for provider, name, url, params in (
        ("wikidata", "sitelink-lisbon", fetch.WIKIDATA_URL, fetch.sitelink_params("Q597")),
        ("wikidata", "sitelink-andkhoy", fetch.WIKIDATA_URL, fetch.sitelink_params("Q1054127")),
        ("wikivoyage", "guide-lisbon", API_URL, fetch.page_params("Lisbon")),
    ):
        answered = client.get(url, params=params).raise_for_status().json()
        if provider == "wikivoyage":
            slot = answered["query"]["pages"][0]["revisions"][0]["slots"]["main"]
            slot["content"] = trimmed(slot["content"])
        (RECORDED_DIR / provider / f"{name}.json").write_text(
            recording(provider, params, answered), encoding="utf-8"
        )


@pytest.mark.live
def test_live_guide_rewrites_the_recordings() -> None:
    """Calls the real APIs, one request at a time, and rewrites the three recordings.

    Working: none; it records what the services answer.
    Source: https://www.mediawiki.org/wiki/API:Revisions
    """
    with httpx.Client(headers={"User-Agent": RECORDER}, timeout=30) as client:
        record(client)


@pytest.mark.anyio
async def test_fetch_guide_follows_a_redirected_title() -> None:
    client, seen = recorded_client()
    async with client:
        await fetch_guide("Q597", client=client)
    assert seen[1].url.params["redirects"] == "1"


@pytest.mark.anyio
async def test_fetch_guide_reads_no_answer_over_5_mb() -> None:
    """Working: a page of 5,000,000 letters makes an answer over 5,000,000 bytes."""
    async with Wiki({"Q597": Page("Lisbon", "x" * 5_000_000)}).client() as client:
        with pytest.raises(SourceFailed):
            await fetch_guide("Q597", client=client)


# Places with no guide on their own item, and the item of their guide (app/data/guide_items.json).
ON_ANOTHER_ITEM = [
    ("Q42328401", "Q26087", "Tromsø"),
    ("Q42900680", "Q62266", "Ålesund"),
    ("Q277408", "Q725883", "Tulum"),
    ("Q4951156", "Q1460", "Sicily"),
]


@pytest.mark.anyio
@pytest.mark.parametrize(("place", "item", "title"), ON_ANOTHER_ITEM)
async def test_fetch_guide_reads_the_guide_of_the_tables_item(
    place: str, item: str, title: str
) -> None:
    wiki = Wiki({item: Page(title, "Text.")})
    async with wiki.client() as client:
        guide = await fetch_guide(place, client=client)
    assert guide is not None
    assert guide.title == title
    assert [r.url.params.get("ids") for r in wiki.seen[:2]] == [place, item]


@pytest.mark.anyio
async def test_fetch_guide_never_reads_the_table_for_a_place_with_its_own_guide() -> None:
    wiki = Wiki({"Q42328401": Page("Own", "Own."), "Q26087": Page("Tromsø", "Other.")})
    async with wiki.client() as client:
        guide = await fetch_guide("Q42328401", client=client)
    assert guide is not None
    assert guide.title == "Own"
    assert [r.url.params.get("ids") for r in wiki.seen] == ["Q42328401", None]


@pytest.mark.anyio
@pytest.mark.parametrize("namesake", ["Q2530831", "Q938384"], ids=["Argentina", "Colombia"])
async def test_fetch_guide_gives_a_namesake_elsewhere_no_guide(namesake: str) -> None:
    """Working: Puerto Rico in Argentina and in Colombia share their name with the island (Q2076337,
    whose guide's item is Q1183) and are not in the table, so only their own item is asked about.
    Source: app/data/places.json."""
    wiki = Wiki({"Q1183": Page("Puerto Rico", "Text.")})
    async with wiki.client() as client:
        assert await fetch_guide(namesake, client=client) is None
    assert len(wiki.seen) == 1


@pytest.mark.anyio
async def test_fetch_guide_checks_that_the_page_names_the_tables_item() -> None:
    wiki = Wiki({"Q26087": Page("Tromsø", "Text.", item="Q999")})
    async with wiki.client() as client:
        assert await fetch_guide("Q42328401", client=client) is None


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure", [httpx.ReadTimeout("slow"), httpx.Response(429)], ids=["timeout", "429"]
)
async def test_fetch_guide_raises_when_the_tables_item_cannot_be_read(
    failure: httpx.Response | Exception,
) -> None:
    """Working: the place's own item answers with no guide, then the call for the table's item
    fails: that is not "no guide"."""
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.params["ids"])
        if len(seen) == 1:
            return httpx.Response(200, json=sitelinks("Q42328401", None))
        if isinstance(failure, Exception):
            raise failure
        return failure

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(SourceFailed):
            await fetch_guide("Q42328401", client=client)
    assert seen == ["Q42328401", "Q26087"]
