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


async def test_a_bare_name_that_one_town_has_is_that_town(client: httpx.AsyncClient) -> None:
    """Paraná the town (Argentina) has the slug "parana-argentina", because a region in Brazil is
    also called Paraná. The bare name "parana" and "parana-argentina" are both that one town, the
    only town of the name (places.json, read 15 Dec 2026)."""
    for slug in ("parana", "parana-argentina"):
        response = await client.get(f"/v1/places/{slug}")
        assert response.status_code == 200, slug
        assert response.json()["slug"] == "parana-argentina"
        assert response.json()["country"] == "Argentina"


async def test_a_shared_name_still_asks_which(client: httpx.AsyncClient) -> None:
    """York is England's and Pennsylvania's: 409 with both, as the Explore route answers."""
    response = await client.get("/v1/places/york")
    assert response.status_code == 409
    slugs = {c["slug"] for c in response.json()["choices"]}
    assert {"york-united-kingdom", "york-united-states"} <= slugs


async def test_an_exact_slug_gives_its_place(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/places/lisbon")
    assert response.status_code == 200
    assert response.json()["qid"] == "Q597"


async def test_an_unknown_place_is_404(client: httpx.AsyncClient) -> None:
    response = await client.get("/v1/places/not-a-place")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_a_country_offers_its_towns(client: httpx.AsyncClient) -> None:
    """Portugal is a country, which Explore does not open (owner, 14 Dec 2026)."""
    response = await client.get("/v1/places/portugal")
    assert response.status_code == 409
    assert response.json()["choices"]
