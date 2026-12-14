"""Tests for the OpenStreetMap dining adapter (app.sources.osm_dining), issue #304.

The merge check reads the recordings in tests/recorded/overpass/. The two `live` tests call the
real Overpass server (never in make check) and rewrite them, keeping only the fields the adapter
reads: no phone, email, address or operator tag is written.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from datetime import date
from typing import Any
from urllib.parse import urlsplit

import httpx
import pytest

from app.contract.widgets._parts import GeoPoint
from app.sources import osm_dining
from app.sources.errors import SourceFailed
from tests.recorded_check import (
    RECORDED_DIR,
    SECRET_VALUE,
    Recording,
    find_secrets,
    load_recording,
)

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
        # The host it was captured from: the adapter's own or Overpass.ch (development use).
        assert str(recording.source) in (osm_dining.OVERPASS_URL, OVERPASS_CH_URL)
        assert str(recording.request["url"]) == str(recording.source)
        assert recording.response["elements"]


def test_the_recording_is_what_the_live_test_asks_for() -> None:
    """The recorded request is the one the live test sends, so running it refreshes the file."""
    for name, position in (("dining-york", YORK), ("dining-lisbon", LISBON)):
        recording = load_recording("overpass", name)
        # The query (and method and User-Agent) must match; the host may differ, since the
        # recordings can come from Overpass.ch's free plan. No header or key is ever stored.
        request = dict(recording.request)
        assert request.pop("url") in (osm_dining.OVERPASS_URL, OVERPASS_CH_URL)
        assert request == {
            "method": "POST",
            "query": osm_dining.build_query(position),
            "user_agent": osm_dining.USER_AGENT,
        }
        assert find_secrets(recording.model_dump(mode="json")) == []
        # Only what the adapter reads: no phone, email, address or operator tag.
        for element in recording.response["elements"]:
            assert set(element["tags"]) <= set(KEPT_TAGS)


def test_the_query_asks_for_named_places_to_eat_within_800_metres() -> None:
    query = osm_dining.build_query(YORK)
    assert '["amenity"~"^(restaurant|cafe|pub)$"]["name"]' in query
    assert "(around:800,53.9591,-1.0815)" in query
    assert "[timeout:25]" in query
    assert query.endswith("out center tags;")


def clean_website(value: str) -> str | None:
    """A website kept as scheme://host/path only: no query, fragment or user info.

    The recording guard (`find_secrets`) refuses anything that looks like a secret or an email
    address, and a public `website` tag can hold an "@" (a social-media handle) or a query string
    with a token-like name. The guard is not weakened: the value is cut down to what the adapter
    needs (a link to the venue's site), and dropped (None) if it still looks like a secret.
    """
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc:
        return None
    cleaned = f"{parts.scheme}://{parts.netloc}{parts.path}"
    return None if SECRET_VALUE.search(cleaned) else cleaned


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


OVERPASS_CH_URL = "https://api.overpass.ch/v1/interpreter"


KEY_SHAPE = re.compile(r"^[A-Za-z0-9_-]+$")


def overpass_ch_key(environ: Mapping[str, str] | None = None) -> str | None:
    """The Overpass.ch key from the environment, or None. A key a header cannot carry (a CR or a
    space from a copy and paste) stops the run with a message that never shows the key."""
    key = (os.environ if environ is None else environ).get("OVERPASS_CH_KEY")
    if not key:
        return None
    if not KEY_SHAPE.fullmatch(key):
        pytest.fail("OVERPASS_CH_KEY has characters a header can't carry")
    return key


def _live(name: str, position: GeoPoint) -> dict[str, Any]:
    """Send the adapter's own query. With OVERPASS_CH_KEY in the environment (`make
    record-overpass` sets it), it goes to Overpass.ch's free plan (development use) with the key
    in the `X-API-Key` header, never in the URL. Without it, it goes to the adapter's host. The
    recording names the host it came from (`source`, `request.url`) and never holds the key or a
    header. The app's settings never hold this key."""
    key = overpass_ch_key()
    url = OVERPASS_CH_URL if key else osm_dining.OVERPASS_URL
    query = osm_dining.build_query(position)
    headers = {"User-Agent": osm_dining.USER_AGENT}
    if key:
        headers["X-API-Key"] = key
    answer = httpx.post(
        url,
        data={"data": query},
        headers=headers,
        timeout=osm_dining.TIMEOUT_SECONDS,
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


@pytest.mark.anyio
async def test_reads_venues_from_the_recorded_answer() -> None:
    """The recorded York answer (Overpass.ch, captured 14 Dec 2026), read through the adapter.

    Working (quoted from tests/recorded/overpass/dining-york.json): the answer holds 342 named
    places, 309 of them with an `fhrs:id` tag. Node 376042718 is tagged `name=Byron`,
    `amenity=restaurant`, `cuisine=burger`, `diet:vegan=yes`, `diet:vegetarian=yes`,
    `fhrs:id=245553`, `opening_hours=Su-Th 11:30-21:30; Fr,Sa 11:30-22:00` and
    `check_date:opening_hours=2026-10-31`, at lat 53.9581365 (53.95814 to 5 places). With that one
    element sent alone, the adapter gives one venue with exactly those values and a missing
    `website` as None. With the whole answer, it keeps the 20 nearest of the 342.
    Source: https://wiki.openstreetmap.org/wiki/Key:fhrs:id; the recording, read 14 Dec 2026.
    """
    recording = load_recording("overpass", "dining-york")
    elements = recording.response["elements"]
    assert len(elements) == 342
    assert sum(1 for e in elements if "fhrs:id" in e["tags"]) == 309
    byron = next(e for e in elements if e["id"] == 376042718)
    (found,) = await venues([byron])
    assert found.osm_id == "node/376042718"
    assert (found.name, found.venue_type, found.cuisine) == ("Byron", "restaurant", ["burger"])
    assert found.diet == {"vegetarian": "yes", "vegan": "yes"}
    assert found.fhrs_id == 245553
    assert found.opening_hours == "Su-Th 11:30-21:30; Fr,Sa 11:30-22:00"
    assert found.opening_hours_checked == date(2026, 10, 31)
    assert found.position.lat == 53.95814
    assert found.website is None
    nearest = await venues(elements)
    assert len(nearest) == 20
    assert all(v.fhrs_id is None or v.fhrs_id > 0 for v in nearest)


@pytest.mark.anyio
async def test_reads_the_recorded_lisbon_answer() -> None:
    """The recorded Lisbon answer (Overpass.ch, captured 14 Dec 2026).

    Working (counted in tests/recorded/overpass/dining-lisbon.json): 731 named places, none with
    an `fhrs:id` tag (the scheme covers the UK only), so every venue read from it has `fhrs_id`
    None. The adapter keeps the 20 nearest.
    Source: the recording, read 14 Dec 2026.
    """
    elements = load_recording("overpass", "dining-lisbon").response["elements"]
    assert len(elements) == 731
    assert not any("fhrs:id" in e["tags"] for e in elements)
    nearest = await venues(elements, LISBON)
    assert len(nearest) == 20
    assert all(v.fhrs_id is None for v in nearest)


def test_a_key_a_header_cannot_carry_stops_the_run_without_showing_it() -> None:
    """Working: a made-up key with a carriage return (as a pasted line can have) is refused, and
    the message does not contain the fake key. A clean made-up key and a missing key pass."""
    fake = "ovp_FAKE_KEY\r"
    with pytest.raises(pytest.fail.Exception) as refused:
        overpass_ch_key({"OVERPASS_CH_KEY": fake})
    assert "ovp_FAKE_KEY" not in str(refused.value)
    assert "can't carry" in str(refused.value)
    assert overpass_ch_key({"OVERPASS_CH_KEY": "ovp_FAKE-key_1"}) == "ovp_FAKE-key_1"
    assert overpass_ch_key({}) is None


def test_a_website_is_cut_down_before_it_is_recorded() -> None:
    """Working: made-up values of the shapes the guard refuses. A query string goes; a handle
    with "@" in the path is kept only if the cleaned link no longer looks like an email or a key
    (the guard's email pattern needs a dot after the "@", so "/@name" is fine); user info in the
    host and a non-web scheme give None. A plain link is unchanged. The York recording passes the
    guard as it is.
    Source: tests/recorded_check.py SECRET_VALUE (the guard, not weakened).
    """
    assert clean_website("https://example.com/menu?token=abc&x=1#top") == "https://example.com/menu"
    assert clean_website("https://example.com/path") == "https://example.com/path"
    assert clean_website("https://user@example.com/x") is None
    assert clean_website("mailto:someone@example.com") is None
    assert clean_website("https://example.com/contact@example.org") is None
    assert clean_website("not a url") is None
    assert find_secrets(load_recording("overpass", "dining-york").model_dump(mode="json")) == []


@pytest.mark.live
@pytest.mark.parametrize(
    ("name", "position"), [("dining-york", YORK), ("dining-lisbon", LISBON)], ids=["york", "lisbon"]
)
def test_live_overpass_rewrites_the_recording(name: str, position: GeoPoint) -> None:
    """Calls the real Overpass server for one city and rewrites its recording.

    Run by hand, once per city, with OVERPASS_CH_KEY exported (or without it, to use the
    adapter's own host): `uv run pytest tests/sources -m live -k "overpass and lisbon"`
    (or `york`). `-k overpass` alone runs both.
    """
    _live(name, position)
