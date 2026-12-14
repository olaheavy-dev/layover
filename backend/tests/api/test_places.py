"""GET /v1/places?q= (issue #326, P6a): the place search behind Explore's combobox.

Expected failure before the route exists: every call answers 404.
"""

import httpx
import pytest

pytestmark = pytest.mark.anyio


async def test_prefix_of_a_name_finds_the_place(client: httpx.AsyncClient) -> None:
    """Lisbon is Wikidata Q597, in Portugal, with the slug "lisbon" (places.json, 14 Dec 2026)."""
    response = await client.get("/v1/places", params={"q": "lisb"})
    assert response.status_code == 200
    first = response.json()[0]
    assert (first["qid"], first["name"], first["country"], first["slug"]) == (
        "Q597",
        "Lisbon",
        "Portugal",
        "lisbon",
    )
    assert first["position"] == {"lat": 38.708, "lon": -9.139}


async def test_accents_and_case_are_folded(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/places", params={"q": "SÃO pau"})
    assert response.json()[0]["name"] == "São Paulo"


async def test_at_most_eight(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/places", params={"q": "san"})
    assert len(response.json()) == 8


async def test_a_short_query_is_an_empty_list(client: httpx.AsyncClient) -> None:
    for query in ("", "l", " l "):
        response = await client.get("/v1/places", params={"q": query})
        assert response.status_code == 200
        assert response.json() == []
    assert (await client.get("/v1/places")).json() == []


async def test_a_place_with_no_position_has_a_null_position(client: httpx.AsyncClient) -> None:
    """Dibër Municipality (Q13037427, a place in Albania) has no position in the list: null,
    never 0, 0."""
    found = (await client.get("/v1/places", params={"q": "diber mun"})).json()
    entry = next(p for p in found if p["qid"] == "Q13037427")
    assert entry["position"] is None


async def test_countries_and_regions_are_not_offered(client: httpx.AsyncClient) -> None:
    """Owner, 14 Dec 2026: "Towns and cities only (Recommended)"."""
    found = (await client.get("/v1/places", params={"q": "portugal"})).json()
    assert "Q45" not in [p["qid"] for p in found]
    assert "Q22" not in [p["qid"] for p in (await client.get("/v1/places?q=scotland")).json()]


async def test_a_very_long_query_is_refused(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/places", params={"q": "x" * 101})
    assert response.status_code == 422
