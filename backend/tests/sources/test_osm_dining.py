"""Tests for the OpenStreetMap dining adapter (app.sources.osm_dining), issue #304.

The merge check reads the recordings in tests/recorded/overpass/. The two `live` tests call the
real Overpass server (never in make check) and rewrite them, keeping only the fields the adapter
reads: no phone, email, address or operator tag is written.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
import pytest

from app.contract.widgets._parts import GeoPoint
from app.sources import osm_dining
from app.sources.errors import SourceFailed
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording

# A point near the centre of each city, chosen for the recordings (rounded to 4 places).
YORK = GeoPoint(lat=53.9591, lon=-1.0815)
LISBON = GeoPoint(lat=38.7139, lon=-9.1394)

KEPT_TAGS = (
    "name",
    "amenity",
    "cuisine",
    "diet:vegetarian",
    "diet:vegan",
    "diet:halal",
    "diet:gluten_free",
    "opening_hours",
    "check_date:opening_hours",
    "website",
    "fhrs:id",
)


def node(osm_id: int, lat: float, lon: float, **tags: str) -> dict[str, Any]:
    base = {"name": f"Venue {osm_id}", "amenity": "restaurant"}
    return {"type": "node", "id": osm_id, "lat": lat, "lon": lon, "tags": base | tags}


def client_for(
    payload: Any, *, status: int = 200, seen: list[httpx.Request] | None = None
) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def venues(elements: list[dict[str, Any]], at: GeoPoint = YORK) -> list[Any]:
    async with client_for({"elements": elements}) as client:
        return await osm_dining.venues_near(at, client=client)


def test_the_recordings_have_their_date_and_source() -> None:
    for name in ("dining-york", "dining-lisbon"):
        recording = load_recording("overpass", name)
        assert recording.captured_at <= date.today()
        assert str(recording.source) == osm_dining.OVERPASS_URL
        assert recording.response["elements"]


def test_the_recording_is_what_the_live_test_asks_for() -> None:
    """The recorded request is the one the live test sends, so running it refreshes the file."""
    for name, position in (("dining-york", YORK), ("dining-lisbon", LISBON)):
        recording = load_recording("overpass", name)
        assert recording.request == {
            "method": "POST",
            "url": osm_dining.OVERPASS_URL,
            "query": osm_dining.build_query(position),
            "user_agent": osm_dining.USER_AGENT,
        }
        # Only what the adapter reads: no phone, email, address or operator tag.
        for element in recording.response["elements"]:
            assert set(element["tags"]) <= set(KEPT_TAGS)


def test_the_query_asks_for_named_places_to_eat_within_800_metres() -> None:
    query = osm_dining.build_query(YORK)
    assert '["amenity"~"^(restaurant|cafe|pub)$"]["name"]' in query
    assert "(around:800,53.9591,-1.0815)" in query
    assert "[timeout:25]" in query
    assert query.endswith("out center tags;")


def slim_elements(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Only what the adapter reads. Phone, email, address and operator tags are never kept."""
    kept = []
    for element in payload["elements"]:
        slim: dict[str, Any] = {k: element[k] for k in ("type", "id", "lat", "lon") if k in element}
        if "center" in element:
            slim["center"] = {"lat": element["center"]["lat"], "lon": element["center"]["lon"]}
        slim["tags"] = {k: v for k, v in element.get("tags", {}).items() if k in KEPT_TAGS}
        kept.append(slim)
    return kept


def _live(name: str, position: GeoPoint) -> dict[str, Any]:
    query = osm_dining.build_query(position)
    answer = httpx.post(
        osm_dining.OVERPASS_URL,
        data={"data": query},
        headers={"User-Agent": osm_dining.USER_AGENT},
        timeout=osm_dining.TIMEOUT_SECONDS,
    )
    answer.raise_for_status()
    recording: dict[str, Any] = {
        "provider": "overpass",
        "captured_at": date.today().isoformat(),
        "source": osm_dining.OVERPASS_URL,
        "request": {
            "method": "POST",
            "url": osm_dining.OVERPASS_URL,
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


@pytest.mark.anyio
async def test_missing_tags_are_none() -> None:
    """A venue with no cuisine, opening hours, website or fhrs:id gives None for each.

    Working: the only tags are `name` and `amenity`, so every optional field is None (never "",
    "closed" or an empty list) and `diet` is empty (a missing diet tag is not "no").
    Source: https://wiki.openstreetmap.org/wiki/Key:opening_hours (an untagged place has no hours).
    """
    (only,) = await venues([node(1, 53.96, -1.08)])
    assert (only.cuisine, only.opening_hours, only.opening_hours_checked) == (None, None, None)
    assert (only.website, only.fhrs_id, only.diet) == (None, None, {})
    assert only.osm_id == "node/1"


@pytest.mark.anyio
async def test_tags_are_read_as_tagged() -> None:
    """Working: `cuisine=italian;pizza` splits on ";" into two; `diet:vegan=only` is kept as
    "only"; an unknown diet value is left out; `fhrs:id=123` is the number 123; a way gives its
    centre as the position; `check_date:opening_hours=2026-03-04` is a date.
    Source: https://wiki.openstreetmap.org/wiki/Key:cuisine (";" separates values).
    """
    way = {
        "type": "way",
        "id": 9,
        "center": {"lat": 53.96, "lon": -1.08},
        "tags": {
            "name": "Way Cafe",
            "amenity": "cafe",
            "cuisine": "italian; pizza;",
            "diet:vegan": "only",
            "diet:halal": "maybe",
            "diet:vegetarian": "yes",
            "opening_hours": "Mo-Fr 08:00-17:00",
            "check_date:opening_hours": "2026-03-04",
            "website": "https://example.com/cafe",
            "fhrs:id": "123",
        },
    }
    (found,) = await venues([way])
    assert found.osm_id == "way/9"
    assert (found.position.lat, found.position.lon) == (53.96, -1.08)
    assert found.cuisine == ["italian", "pizza"]
    assert found.diet == {"vegan": "only", "vegetarian": "yes"}
    assert found.opening_hours == "Mo-Fr 08:00-17:00"
    assert found.opening_hours_checked == date(2026, 3, 4)
    assert str(found.website) == "https://example.com/cafe"
    assert found.fhrs_id == 123


@pytest.mark.anyio
async def test_bad_tag_values_become_none() -> None:
    """Working: a bad date, a website that is not a URL and an `fhrs:id` that is not a number
    each give None, never a guess."""
    (found,) = await venues(
        [
            node(
                1,
                53.96,
                -1.08,
                **{"check_date:opening_hours": "soon", "website": "no", "fhrs:id": "x1"},
            )
        ]
    )
    assert (found.opening_hours_checked, found.website, found.fhrs_id) == (None, None, None)


@pytest.mark.anyio
async def test_elements_it_cannot_use_are_left_out() -> None:
    """Working: no name, another amenity, no position and 0,0 give no venue; the one good node
    stays."""
    good = node(1, 53.96, -1.08)
    no_name = {"type": "node", "id": 2, "lat": 53.9, "lon": -1.0, "tags": {"amenity": "pub"}}
    other = node(3, 53.9, -1.0, amenity="bank")
    no_position = {"type": "way", "id": 4, "tags": {"name": "X", "amenity": "cafe"}}
    zero = node(5, 0, 0)
    junk: list[Any] = [good, no_name, other, no_position, zero, "text", None]
    found = await venues(junk)
    assert [v.osm_id for v in found] == ["node/1"]


@pytest.mark.anyio
async def test_keeps_the_nearest_venues_first() -> None:
    """Three venues at 0.001, 0.002 and 0.003 degrees north of the centre, sent in the order
    far, near, middle. Working: one degree of latitude is about 111 km, so they are about 111 m,
    222 m and 333 m away and the order is near, middle, far. The cap is 20: 25 venues at 0.001 to
    0.025 degrees give the 20 nearest, 0.001 to 0.020.
    Source: haversine on a sphere of radius 6,371 km (1 degree of latitude = 111.19 km).
    """
    centre = GeoPoint(lat=50.0, lon=10.0)
    far, near, middle = (
        node(1, 50.003, 10.0),
        node(2, 50.001, 10.0),
        node(3, 50.002, 10.0),
    )
    assert [v.osm_id for v in await venues([far, near, middle], centre)] == [
        "node/2",
        "node/3",
        "node/1",
    ]
    assert round(osm_dining.distance_metres(centre, GeoPoint(lat=50.001, lon=10.0))) == 111
    many = [node(100 + i, 50.0 + i * 0.001, 10.0) for i in range(25, 0, -1)]
    kept = await venues(many, centre)
    assert len(kept) == osm_dining.MAX_VENUES == 20
    assert [v.osm_id for v in kept] == [f"node/{100 + i}" for i in range(1, 21)]


@pytest.mark.anyio
async def test_a_refusal_or_timeout_is_a_failure() -> None:
    for status in (429, 406, 502):
        async with client_for({"elements": []}, status=status) as client:
            with pytest.raises(SourceFailed):
                await osm_dining.venues_near(YORK, client=client)

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def garbled(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>busy</html>")

    for handler in (slow, garbled):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(SourceFailed):
                await osm_dining.venues_near(YORK, client=client)
    payloads: list[Any] = [[], {"elements": "x"}, {"elements": [], "remark": "runtime error"}]
    for payload in payloads:
        async with client_for(payload) as client:
            with pytest.raises(SourceFailed):
                await osm_dining.venues_near(YORK, client=client)


@pytest.mark.anyio
async def test_the_request_sends_a_user_agent_once() -> None:
    seen: list[httpx.Request] = []
    async with client_for({"elements": []}, status=429, seen=seen) as client:
        with pytest.raises(SourceFailed):
            await osm_dining.venues_near(YORK, client=client)
    assert len(seen) == 1  # no retry after 429
    assert seen[0].headers["user-agent"] == osm_dining.USER_AGENT
    assert seen[0].method == "POST"
    # The host's terms ask for the project name and a contact: the repository URL, no email.
    assert "layover" in osm_dining.USER_AGENT
    assert "https://github.com/olaheavy-dev/layover" in osm_dining.USER_AGENT
    assert "@" not in osm_dining.USER_AGENT


@pytest.mark.live
def test_live_overpass_rewrites_the_recording() -> None:
    """Calls the real Overpass server twice (York, then Lisbon) and rewrites both recordings.

    Run by hand, once: `uv run pytest tests/sources -m live -k overpass`.
    """
    _live("dining-york", YORK)
    _live("dining-lisbon", LISBON)
