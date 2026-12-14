"""Tests for the dining adapter (app.sources.dining), issue #304.

Overpass and the FSA are both faked with `httpx.MockTransport`: no network. Hand-made rows, so
each expected value is worked from the row, not copied from the code's output.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.contract.widgets._parts import GeoPoint
from app.sources import dining

YORK = GeoPoint(lat=53.9591, lon=-1.0815)
UK, PORTUGAL = "Q145", "Q45"


def node(osm_id: int, lat: float, **tags: str) -> dict[str, Any]:
    base = {"name": f"Venue {osm_id}", "amenity": "restaurant"}
    return {"type": "node", "id": osm_id, "lat": lat, "lon": -1.08, "tags": base | tags}


def fsa_row(fhrs_id: int, value: str = "5") -> dict[str, Any]:
    return {
        "FHRSID": fhrs_id,
        "SchemeType": "FHRS",
        "RatingValue": value,
        "RatingDate": "2026-02-03T00:00:00",
    }


def world(
    elements: list[dict[str, Any]] | None = None,
    rows: list[dict[str, Any]] | None = None,
    *,
    overpass_status: int = 200,
    fsa_status: int = 200,
) -> tuple[httpx.AsyncClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "overpass.private.coffee":
            return httpx.Response(overpass_status, json={"elements": elements or []})
        return httpx.Response(fsa_status, json={"establishments": rows or []})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), seen


@pytest.mark.anyio
async def test_uk_venues_are_rated_only_through_their_fhrs_link() -> None:
    """Working: venue 1 has `fhrs:id=100` and the FSA has 100 ("0"), so it is rated "0" (a real
    0, kept). Venue 2 has no `fhrs:id`, and the FSA row 200 has the same position and a similar
    name in the real world, but there is no name or position matching, so it is not known. Venue 3
    has `fhrs:id=300`, which the FSA answer lacks, so it is not known too.
    """
    elements = [
        node(1, 53.9601, **{"fhrs:id": "100"}),
        node(2, 53.9602),
        node(3, 53.9603, **{"fhrs:id": "300"}),
    ]
    client, seen = world(elements, [fsa_row(100, "0"), fsa_row(200)])
    async with client:
        result = await dining.dining_for("York", YORK, UK, client=client)
    assert result.state == "filled"
    by_id = {v.osm_id: v for v in result.venues}
    assert by_id["node/1"].hygiene_status == "rated"
    assert by_id["node/1"].hygiene is not None
    assert by_id["node/1"].hygiene.value == "0"
    assert by_id["node/2"].hygiene_status == "not_known"
    assert by_id["node/3"].hygiene_status == "not_known"
    assert by_id["node/2"].hygiene is None
    assert [r.url.host for r in seen] == ["overpass.private.coffee", "api.ratings.food.gov.uk"]


@pytest.mark.anyio
async def test_venues_abroad_are_outside_the_scheme_and_the_fsa_is_not_called() -> None:
    """Working: Portugal is Q45, not the UK's Q145, so every venue is `not_in_scheme`, even one
    with an `fhrs:id` tag, and only Overpass is called."""
    client, seen = world([node(1, 53.9601, **{"fhrs:id": "100"})], [fsa_row(100)])
    async with client:
        result = await dining.dining_for("Lisbon", YORK, PORTUGAL, client=client)
    assert [v.hygiene_status for v in result.venues] == ["not_in_scheme"]
    assert result.venues[0].hygiene is None
    assert [r.url.host for r in seen] == ["overpass.private.coffee"]
    assert [s.source for s in result.sources] == ["OpenStreetMap"]


@pytest.mark.anyio
async def test_overpass_failing_is_an_error() -> None:
    for status in (429, 406, 502):
        client, seen = world([node(1, 53.96)], [fsa_row(1)], overpass_status=status)
        async with client:
            result = await dining.dining_for("York", YORK, UK, client=client)
        assert (result.state, result.venues) == ("error", [])
        assert [(s.source, s.status) for s in result.sources] == [("OpenStreetMap", "unavailable")]
        assert [r.url.host for r in seen] == ["overpass.private.coffee"]  # the FSA is not called


@pytest.mark.anyio
async def test_no_venues_is_empty() -> None:
    client, seen = world([], [fsa_row(1)])
    async with client:
        result = await dining.dining_for("York", YORK, UK, client=client)
    assert (result.state, result.venues) == ("empty", [])
    assert [(s.source, s.status) for s in result.sources] == [("OpenStreetMap", "live")]
    assert len(seen) == 1


@pytest.mark.anyio
async def test_fsa_failing_keeps_the_venues() -> None:
    """Working: the FSA answers 500, so the one venue stays, `unavailable` (not "not known" and
    not a rating), and the FSA label is Unavailable beside OpenStreetMap's Live one."""
    client, _ = world([node(1, 53.96, **{"fhrs:id": "100"})], [], fsa_status=500)
    async with client:
        result = await dining.dining_for("York", YORK, UK, client=client)
    assert result.state == "filled"
    assert [v.hygiene_status for v in result.venues] == ["unavailable"]
    assert [(s.source, s.status) for s in result.sources] == [
        ("OpenStreetMap", "live"),
        ("Food Standards Agency", "unavailable"),
    ]


@pytest.mark.anyio
async def test_every_result_names_its_sources() -> None:
    """A UK result has a live OpenStreetMap label (with the copyright link and a capture time) and
    a live Food Standards Agency label, and each rating carries the FSA label too."""
    client, _ = world([node(1, 53.96, **{"fhrs:id": "100"})], [fsa_row(100, "4")])
    async with client:
        result = await dining.dining_for("York", YORK, UK, client=client)
    osm, fsa = result.sources
    assert (osm.source, osm.status, str(osm.source_url)) == (
        "OpenStreetMap",
        "live",
        "https://www.openstreetmap.org/copyright",
    )
    assert osm.captured_at is not None
    assert (fsa.source, fsa.status, str(fsa.source_url)) == (
        "Food Standards Agency",
        "live",
        "https://ratings.food.gov.uk/",
    )
    assert fsa.captured_at is not None
    rating = result.venues[0].hygiene
    assert rating is not None
    assert rating.source.source == "Food Standards Agency"
    assert rating.rating_date is not None
    assert rating.rating_date.isoformat() == "2026-02-03"


@pytest.mark.anyio
async def test_the_fsa_is_not_called_when_no_venue_has_the_link() -> None:
    """Working: two UK venues, neither tagged `fhrs:id`, so the FSA could rate neither. No FSA
    call is made, both are `not_known`, and the only label is OpenStreetMap's."""
    client, seen = world([node(1, 53.96), node(2, 53.9601)], [fsa_row(1)])
    async with client:
        result = await dining.dining_for("York", YORK, UK, client=client)
    assert [v.hygiene_status for v in result.venues] == ["not_known", "not_known"]
    assert [r.url.host for r in seen] == ["overpass.private.coffee"]
    assert [s.source for s in result.sources] == ["OpenStreetMap"]


@pytest.mark.anyio
async def test_a_uk_place_with_no_ratings_in_the_answer_still_labels_the_fsa() -> None:
    client, _ = world([node(1, 53.96, **{"fhrs:id": "100"})], [])
    async with client:
        result = await dining.dining_for("York", YORK, UK, client=client)
    assert [(s.source, s.status) for s in result.sources] == [
        ("OpenStreetMap", "live"),
        ("Food Standards Agency", "live"),
    ]
    assert [v.hygiene_status for v in result.venues] == ["not_known"]
