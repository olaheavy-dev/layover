"""Tests for the OpenStreetMap sights adapter (app.sources.osm_sights), issue #326 (P6a).

Expected failure before the adapter exists: `app.sources.osm_sights` cannot be imported.

The merge check reads the recordings in tests/recorded/overpass/ (`sights-lisbon.json`,
`sights-york.json`). The two `live` tests call the real Overpass server (never in make check),
rewrite them, and keep only the tags the adapter reads: no phone, email, address or operator.
Their names hold "overpass", so the owner's `make record-overpass` (`-k overpass`) runs them with
the Overpass.ch key. Until that has been run, the tests that read the recordings are skipped.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.contract.widgets._parts import GeoPoint
from app.sources import osm_dining, osm_sights
from app.sources.errors import SourceFailed
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording
from tests.sources.test_osm_dining import (
    LISBON,
    OVERPASS_CH_URL,
    YORK,
    clean_website,
    client_for,
    overpass_ch_key,
)

KEPT_TAGS = ("name", "tourism", "historic", "opening_hours", "website", "wikidata")
RECORDINGS = (("sights-york", YORK), ("sights-lisbon", LISBON))
NEEDS_RECORDINGS = "waiting for the owner to run `make record-overpass` (#326)"


def need_recordings() -> None:
    """Skip while the owner has not recorded the sights yet. In CI (the `CI` variable is set) a
    missing recording is a failure: the merge check must never pass without reading them."""
    if all((RECORDED_DIR / "overpass" / f"{name}.json").is_file() for name, _ in RECORDINGS):
        return
    if os.environ.get("CI"):
        pytest.fail(NEEDS_RECORDINGS)
    pytest.skip(NEEDS_RECORDINGS)


def node(osm_id: int, lat: float, lon: float, **tags: str) -> dict[str, Any]:
    base = {"name": f"Sight {osm_id}", "tourism": "attraction"}
    return {"type": "node", "id": osm_id, "lat": lat, "lon": lon, "tags": base | tags}


async def sights(elements: list[dict[str, Any]], at: GeoPoint = YORK) -> list[Any]:
    async with client_for({"elements": elements}) as client:
        return await osm_sights.sights_near(at, client=client)


def test_the_query_asks_for_named_sights_within_1500_metres() -> None:
    query = osm_sights.build_query(YORK)
    assert 'nwr["tourism"~"^(attraction|museum|gallery|viewpoint)$"]["name"]' in query
    assert 'nwr["historic"~"^(castle|monument)$"]["name"]' in query
    assert query.count("(around:1500,53.9591,-1.0815)") == 2
    assert "[timeout:25]" in query
    assert query.endswith("out center tags;")


@pytest.mark.anyio
async def test_missing_tags_are_none() -> None:
    """A sight with only a name and a tourism tag has no hours, website or Wikidata ID.

    Working: the only tags are `name` and `tourism`, so `opening_hours`, `website` and `wikidata`
    are None (never "", "closed" or "unknown").
    Source: https://wiki.openstreetmap.org/wiki/Key:opening_hours (an untagged place has no hours).
    """
    (only,) = await sights([node(1, 53.96, -1.08)])
    assert (only.opening_hours, only.website, only.wikidata) == (None, None, None)
    assert (only.osm_id, only.kind) == ("node/1", "attraction")


@pytest.mark.anyio
async def test_tags_are_read_as_tagged() -> None:
    """Working: `tourism=museum` is the kind "museum"; `historic=castle` with no tourism tag is
    "castle"; a way gives its centre; `wikidata=Q123` is kept; opening hours stay verbatim.
    A thing tagged both takes its tourism tag. Source:
    https://wiki.openstreetmap.org/wiki/Key:tourism and Key:historic."""
    way = {
        "type": "way",
        "id": 9,
        "center": {"lat": 53.96, "lon": -1.08},
        "tags": {
            "name": "Way Museum",
            "tourism": "museum",
            "opening_hours": "Tu-Su 10:00-17:00",
            "website": "https://example.com/museum",
            "wikidata": "Q123",
        },
    }
    castle = node(2, 53.95, -1.08, historic="castle")
    del castle["tags"]["tourism"]
    both = node(3, 53.94, -1.08, tourism="viewpoint", historic="monument")
    found = {s.osm_id: s for s in await sights([way, castle, both])}
    assert found["way/9"].kind == "museum"
    assert found["way/9"].opening_hours == "Tu-Su 10:00-17:00"
    assert found["way/9"].wikidata == "Q123"
    assert str(found["way/9"].website) == "https://example.com/museum"
    assert (found["way/9"].position.lat, found["way/9"].position.lon) == (53.96, -1.08)
    assert found["node/2"].kind == "castle"
    assert found["node/3"].kind == "viewpoint"


@pytest.mark.anyio
async def test_bad_tag_values_become_none() -> None:
    """Working: a Wikidata ID that is not "Q" and digits and a website that is not a URL are None;
    never a guess."""
    (found,) = await sights([node(1, 53.96, -1.08, wikidata="Lisbon", website="no")])
    assert (found.wikidata, found.website) == (None, None)


@pytest.mark.anyio
async def test_elements_it_cannot_use_are_left_out() -> None:
    """Working: no name, an unlisted kind, no position and 0,0 give no sight; the good node
    stays."""
    good = node(1, 53.96, -1.08)
    no_name = {"type": "node", "id": 2, "lat": 53.9, "lon": -1.0, "tags": {"tourism": "museum"}}
    other = node(3, 53.9, -1.0, tourism="hotel")
    no_position = {"type": "way", "id": 4, "tags": {"name": "X", "tourism": "museum"}}
    zero = node(5, 0, 0)
    junk: list[Any] = [good, no_name, other, no_position, zero, "text", None]
    assert [s.osm_id for s in await sights(junk)] == ["node/1"]


@pytest.mark.anyio
async def test_keeps_the_nearest_sights_first() -> None:
    """Sights 0.001, 0.002 and 0.003 degrees north of the centre, sent far, near, middle, are
    about 111 m, 222 m and 333 m away (one degree of latitude is 111.19 km), so the order is
    near, middle, far. The cap is 20: 25 sights at 0.001 to 0.025 degrees give 0.001 to 0.020.
    Source: haversine on a sphere of radius 6,371 km, as the dining adapter orders venues."""
    centre = GeoPoint(lat=50.0, lon=10.0)
    far, near, middle = node(1, 50.003, 10.0), node(2, 50.001, 10.0), node(3, 50.002, 10.0)
    assert [s.osm_id for s in await sights([far, near, middle], centre)] == [
        "node/2",
        "node/3",
        "node/1",
    ]
    many = [node(100 + i, 50.0 + i * 0.001, 10.0) for i in range(25, 0, -1)]
    kept = await sights(many, centre)
    assert len(kept) == osm_sights.MAX_SIGHTS == 20
    assert [s.osm_id for s in kept] == [f"node/{100 + i}" for i in range(1, 21)]


@pytest.mark.anyio
async def test_a_refusal_timeout_or_unreadable_answer_is_a_failure() -> None:
    for status in (429, 406, 502):
        async with client_for({"elements": []}, status=status) as client:
            with pytest.raises(SourceFailed):
                await osm_sights.sights_near(YORK, client=client)

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def garbled(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>busy</html>")

    for handler in (slow, garbled):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(SourceFailed):
                await osm_sights.sights_near(YORK, client=client)
    payloads: list[Any] = [[], {"elements": "x"}, {"elements": [], "remark": "runtime error"}]
    for payload in payloads:
        async with client_for(payload) as client:
            with pytest.raises(SourceFailed):
                await osm_sights.sights_near(YORK, client=client)


@pytest.mark.anyio
async def test_the_request_is_one_post_with_a_user_agent() -> None:
    seen: list[httpx.Request] = []
    async with client_for({"elements": []}, status=429, seen=seen) as client:
        with pytest.raises(SourceFailed):
            await osm_sights.sights_near(YORK, client=client)
    assert len(seen) == 1  # no retry after 429
    assert seen[0].headers["user-agent"] == osm_dining.USER_AGENT
    assert seen[0].method == "POST"
    assert str(seen[0].url) == osm_dining.OVERPASS_URL


@pytest.mark.anyio
async def test_overpass_calls_never_overlap_in_one_process() -> None:
    """Two requests at once (dining and sights, or two visitors) make their Overpass calls one at
    a time: the host asks for no parallel calls. Working: each fake answer waits 20 ms and records
    how many calls are in flight; with the process-wide slot the most ever in flight is 1, and
    all four calls still finish (nothing is dropped)."""
    import asyncio

    in_flight = 0
    most = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, most
        in_flight += 1
        most = max(most, in_flight)
        await asyncio.sleep(0.02)
        in_flight -= 1
        return httpx.Response(200, json={"elements": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        done = await asyncio.gather(
            osm_sights.sights_near(YORK, client=client),
            osm_dining.venues_near(YORK, client=client),
            osm_sights.sights_near(LISBON, client=client),
            osm_dining.venues_near(LISBON, client=client),
        )
    assert [list(each) for each in done] == [[], [], [], []]
    assert most == 1


def test_the_recordings_have_their_date_and_source() -> None:
    need_recordings()
    for name, _ in RECORDINGS:
        recording = load_recording("overpass", name)
        assert recording.captured_at <= date.today()
        assert str(recording.source) in (osm_dining.OVERPASS_URL, OVERPASS_CH_URL)
        assert str(recording.request["url"]) == str(recording.source)
        assert recording.response["elements"]


def test_the_recording_is_what_the_live_test_asks_for() -> None:
    """The recorded request is the one the live test sends, so running it refreshes the file."""
    need_recordings()
    for name, position in RECORDINGS:
        recording = load_recording("overpass", name)
        request = dict(recording.request)
        assert request.pop("url") in (osm_dining.OVERPASS_URL, OVERPASS_CH_URL)
        assert request == {
            "method": "POST",
            "query": osm_sights.build_query(position),
            "user_agent": osm_dining.USER_AGENT,
        }
        assert find_secrets(recording.model_dump(mode="json")) == []
        for element in recording.response["elements"]:  # no phone, email, address or operator
            assert set(element["tags"]) <= set(KEPT_TAGS)


@pytest.mark.anyio
async def test_reads_sights_from_the_recording() -> None:
    """The recorded York and Lisbon answers, read through the adapter.

    Working: each recording holds named sights; the adapter keeps the 20 nearest, every one with
    a name, a kind from the list and a position that is not 0, 0, and orders them nearest first.
    The count of elements in each recording is read from the file, not typed here.
    Source: the recordings in tests/recorded/overpass/, captured with the owner's key.
    """
    need_recordings()
    for name, centre in RECORDINGS:
        elements = load_recording("overpass", name).response["elements"]
        found = await sights(elements, centre)
        assert 0 < len(found) <= osm_sights.MAX_SIGHTS
        assert all(s.name and s.kind for s in found)
        distances = [osm_dining.distance_metres(centre, s.position) for s in found]
        assert distances == sorted(distances)
        assert all(s.wikidata is None or s.wikidata.startswith("Q") for s in found)


def slim_elements(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Only what the adapter reads. Phone, email, address and operator tags are never kept."""
    kept = []
    for element in payload["elements"]:
        slim: dict[str, Any] = {k: element[k] for k in ("type", "id", "lat", "lon") if k in element}
        if "center" in element:
            slim["center"] = {"lat": element["center"]["lat"], "lon": element["center"]["lon"]}
        tags = {k: v for k, v in element.get("tags", {}).items() if k in KEPT_TAGS}
        if "website" in tags and (site := clean_website(tags["website"])) is not None:
            tags["website"] = site
        else:
            tags.pop("website", None)
        slim["tags"] = tags
        kept.append(slim)
    return kept


def _live(name: str, position: GeoPoint) -> dict[str, Any]:
    """Send the adapter's own query, as the dining recording does: with OVERPASS_CH_KEY in the
    environment (`make record-overpass` sets it) to Overpass.ch with the key in `X-API-Key`,
    never in the URL; without it, to the adapter's host. The recording names its host and never
    holds the key or a header."""
    key = overpass_ch_key()
    url = OVERPASS_CH_URL if key else osm_dining.OVERPASS_URL
    query = osm_sights.build_query(position)
    headers = {"User-Agent": osm_dining.USER_AGENT}
    if key:
        headers["X-API-Key"] = key
    answer = httpx.post(
        url, data={"data": query}, headers=headers, timeout=osm_dining.TIMEOUT_SECONDS
    )
    answer.raise_for_status()
    recording: dict[str, Any] = {
        "provider": "overpass",
        "captured_at": date.today().isoformat(),
        "source": url,
        "request": {
            "method": "POST",
            "url": url,
            "query": query,
            "user_agent": osm_dining.USER_AGENT,
        },
        "response": {"elements": slim_elements(answer.json())},
    }
    assert find_secrets(recording) == []
    Recording.model_validate(recording)
    assert recording["response"]["elements"]
    path = RECORDED_DIR / "overpass" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return recording


@pytest.mark.live
@pytest.mark.parametrize(
    ("name", "position"), [("sights-york", YORK), ("sights-lisbon", LISBON)], ids=["york", "lisbon"]
)
def test_live_overpass_rewrites_the_sights_recording(name: str, position: GeoPoint) -> None:
    """Calls the real Overpass server for one city and rewrites its sights recording.

    `make record-overpass` runs it (with the owner's Overpass.ch key) next to the dining ones.
    By hand, once per city: `uv run pytest tests/sources -m live -k "overpass and sights and
    york"`.
    """
    _live(name, position)


def test_missing_recordings_fail_in_ci_and_skip_otherwise(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Working: with no recordings, `CI` set fails with the waiting message and `CI` unset skips."""
    monkeypatch.setattr(sys.modules[__name__], "RECORDED_DIR", tmp_path)
    monkeypatch.setenv("CI", "true")
    with pytest.raises(pytest.fail.Exception, match="make record-overpass"):
        need_recordings()
    monkeypatch.delenv("CI")
    with pytest.raises(pytest.skip.Exception, match="make record-overpass"):
        need_recordings()
