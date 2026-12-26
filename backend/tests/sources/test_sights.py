"""Tests for the sights adapter (app.sources.sights): OpenStreetMap sights plus Wikivoyage text,
issue #326 (P6a). Expected failure before it exists: the import fails.

Decision 0011: every value is labelled; a failed source is the error state or an Unavailable
label, never an empty list; a Wikivoyage text joins a sight only by Wikidata ID, never by name.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.contract.widgets._parts import GeoPoint
from app.sources import guide_items, sights

POINT = GeoPoint(lat=38.708, lon=-9.139)


def element(osm_id: int, name: str, wikidata: str | None = None) -> dict[str, Any]:
    tags = {"name": name, "tourism": "museum"} | ({"wikidata": wikidata} if wikidata else {})
    return {"type": "node", "id": osm_id, "lat": 38.71, "lon": -9.13, "tags": tags}


def guide_payload(wikitext: str, qid: str = "Q597") -> dict[str, Any]:
    return {
        "query": {
            "pages": [
                {
                    "title": "Lisbon",
                    "pageprops": {"wikibase_item": qid},
                    "revisions": [{"slots": {"main": {"content": wikitext}}}],
                }
            ]
        }
    }


def router(overpass: Any, wikivoyage: Any, seen: list[str] | None = None) -> httpx.AsyncClient:
    """One client for both hosts. An Exception value is raised as a timeout; an int is a status."""

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if seen is not None:
            seen.append(host)
        answer = overpass if host == "overpass.private.coffee" else wikivoyage
        if isinstance(answer, Exception):
            raise httpx.ReadTimeout("slow", request=request)
        if isinstance(answer, int):
            return httpx.Response(answer, json={})
        return httpx.Response(200, json=answer)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


SEE = (
    "{{see | name=The Museum | wikidata=Q1000001 | content=About the museum.}}"
    "{{see | name=Other Museum | wikidata=Q1000009 | content=Text for another place.}}"
)


async def run(client: httpx.AsyncClient) -> Any:
    return await sights.sights_for("Lisbon", POINT, "Q597", "Lisbon", client=client)


@pytest.mark.anyio
async def test_summary_only_by_wikidata_id() -> None:
    """A hand-made listing with the same name as a sight but a different Wikidata ID gives that
    sight no summary; the sight whose ID matches gets its text.

    Working: sight 1 is "The Museum" with Q1000001 (the listing's ID): it gets "About the
    museum." Sight 2 is also called "Other Museum" but tagged Q2, and the listing named "Other
    Museum" has Q1000009: the names agree, the IDs do not, so sight 2 gets no summary. Sight 3 has
    no Wikidata tag: no summary.
    """
    elements = [
        element(1, "The Museum", "Q1000001"),
        element(2, "Other Museum", "Q2"),
        element(3, "Untagged Museum"),
    ]
    async with router({"elements": elements}, guide_payload(SEE)) as client:
        result = await run(client)
    by_id = {s.osm_id: s for s in result.sights}
    assert by_id["node/1"].summary == "About the museum."
    assert by_id["node/1"].summary_source is not None
    assert by_id["node/1"].summary_source.source == "Wikivoyage"
    url = by_id["node/1"].summary_source.source_url
    assert str(url) == "https://en.wikivoyage.org/wiki/Lisbon"
    assert by_id["node/2"].summary is None
    assert by_id["node/2"].summary_source is None
    assert by_id["node/3"].summary is None
    assert [s.source for s in result.sources] == ["OpenStreetMap", "Wikivoyage"]


@pytest.mark.anyio
async def test_a_listing_with_no_text_gives_no_summary() -> None:
    wikitext = "{{see | name=The Museum | wikidata=Q1000001 | content=}}"
    async with router(
        {"elements": [element(1, "The Museum", "Q1000001")]}, guide_payload(wikitext)
    ) as c:
        result = await run(c)
    assert result.sights[0].summary is None
    assert [s.source for s in result.sources] == ["OpenStreetMap"]  # nothing joined: no label


@pytest.mark.anyio
async def test_the_label_is_added_only_when_a_summary_joined() -> None:
    """The guide matches the place but none of its listings has the sight's Wikidata ID: SEE
    lists Q1000001 and Q1000009, and the sight is tagged Q7."""
    async with router({"elements": [element(1, "The Museum", "Q7")]}, guide_payload(SEE)) as c:
        result = await run(c)
    assert result.sights[0].summary is None
    assert [s.source for s in result.sources] == ["OpenStreetMap"]


@pytest.mark.anyio
async def test_sights_are_labelled_openstreetmap_live() -> None:
    async with router({"elements": [element(1, "A Museum")]}, 500) as client:
        result = await run(client)
    assert result.state == "filled"
    osm = result.sources[0]
    assert (osm.source, osm.status) == ("OpenStreetMap", "live")
    assert osm.captured_at is not None
    assert str(osm.source_url) == "https://www.openstreetmap.org/copyright"


@pytest.mark.anyio
async def test_no_wikidata_tags_means_no_wikivoyage_call() -> None:
    seen: list[str] = []
    async with router({"elements": [element(1, "A Museum")]}, guide_payload(SEE), seen) as client:
        result = await run(client)
    assert seen == ["overpass.private.coffee"]
    assert [s.source for s in result.sources] == ["OpenStreetMap"]


@pytest.mark.anyio
async def test_wikivoyage_failing_keeps_the_sights_and_says_so() -> None:
    for wikivoyage in (httpx.ReadTimeout("slow"), 503):  # a timeout, then a refusal
        async with router({"elements": [element(1, "The Museum", "Q1000001")]}, wikivoyage) as c:
            result = await run(c)
        assert result.state == "filled"
        assert result.sights[0].summary is None
        labels = {(s.source, s.status) for s in result.sources}
        assert labels == {("OpenStreetMap", "live"), ("Wikivoyage", "unavailable")}


@pytest.mark.anyio
async def test_a_guide_for_another_place_adds_no_label() -> None:
    async with router(
        {"elements": [element(1, "The Museum", "Q1000001")]}, guide_payload(SEE, qid="Q1")
    ) as client:
        result = await run(client)
    assert result.sights[0].summary is None
    assert [s.source for s in result.sources] == ["OpenStreetMap"]


@pytest.mark.anyio
async def test_overpass_failing_is_the_error_state_not_an_empty_list() -> None:
    for down in (429, httpx.ReadTimeout("slow")):
        async with router(down, guide_payload(SEE)) as client:
            result = await run(client)
        assert result.state == "error"
        assert result.sights == []
        assert [(s.source, s.status) for s in result.sources] == [("OpenStreetMap", "unavailable")]


@pytest.mark.anyio
async def test_no_sights_is_empty_not_error() -> None:
    async with router({"elements": []}, guide_payload(SEE)) as client:
        result = await run(client)
    assert result.state == "empty"
    assert result.sights == []
    assert [(s.source, s.status) for s in result.sources] == [("OpenStreetMap", "live")]


KRISTIANSAND = "Q26772254"  # its guide's item is Q2415 (app/data/guide_items.json)


@pytest.mark.anyio
@pytest.mark.parametrize("item", [KRISTIANSAND, "Q2415"], ids=["its own", "the table's"])
async def test_sights_join_the_guide_of_the_places_item_or_the_tables(item: str) -> None:
    elements = [element(1, "The Museum", "Q1000001")]
    async with router({"elements": elements}, guide_payload(SEE, qid=item)) as client:
        result = await sights.sights_for(
            "Kristiansand", POINT, KRISTIANSAND, "Kristiansand", client=client
        )
    assert result.sights[0].summary == "About the museum."


@pytest.mark.anyio
async def test_sights_ask_for_the_tables_title_and_check_its_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Working: a made-up row with another title; then a page about a third item joins nothing."""
    row = {KRISTIANSAND: guide_items.GuideItem("Q2415", "Kristiansand region")}
    monkeypatch.setattr(guide_items, "guide_items", lambda: row)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "overpass.private.coffee":
            return httpx.Response(200, json={"elements": [element(1, "The Museum", "Q1000001")]})
        seen.append(request.url.params["titles"])
        return httpx.Response(200, json=guide_payload(SEE, qid="Q1"))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await sights.sights_for(
            "Kristiansand", POINT, KRISTIANSAND, "Kristiansand", client=client
        )
    assert seen == ["Kristiansand region"]
    assert result.sights[0].summary is None
