"""GET /v1/explore/{slug} (issue #326, P6a): dining and sights for one place.

Expected failure before the route exists: every call answers 404 for the wrong reason.
The outside servers are answered by a recorded-shape fake (httpx.MockTransport): no real call.
Real PostgreSQL for the cache, rolled back after each test.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.explore import cache, places, service

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 14)


class Outside:
    """The outside servers. A value that is an int is a refusal with that status; an Exception
    is a timeout. `calls` records the host and the kind of query of every request."""

    def __init__(self) -> None:
        self.dining: Any = {"elements": [self.venue(1)]}
        self.sights: Any = {"elements": [self.sight(2)]}
        self.guide: Any = 404
        self.calls: list[str] = []

    @staticmethod
    def venue(osm_id: int) -> dict[str, Any]:
        tags = {"name": f"Venue {osm_id}", "amenity": "cafe"}
        return {"type": "node", "id": osm_id, "lat": 38.71, "lon": -9.13, "tags": tags}

    @staticmethod
    def sight(osm_id: int) -> dict[str, Any]:
        tags = {"name": f"Sight {osm_id}", "tourism": "museum"}
        return {"type": "node", "id": osm_id, "lat": 38.71, "lon": -9.13, "tags": tags}

    def handler(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "overpass.private.coffee":
            query = request.content.decode()
            kind = "sights" if "tourism" in query else "dining"
            self.calls.append(f"overpass:{kind}")
            answer = self.sights if kind == "sights" else self.dining
        else:
            self.calls.append(host)
            answer = self.guide
        if isinstance(answer, Exception):
            raise httpx.ReadTimeout("slow", request=request)
        if isinstance(answer, int):
            return httpx.Response(answer, json={})
        return httpx.Response(200, json=answer)


@pytest.fixture
def outside(app: FastAPI, db_client: httpx.AsyncClient) -> Outside:
    fake = Outside()
    app.state.explore_client = httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    return fake


@pytest.fixture(autouse=True)
def today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "today", lambda: TODAY)


def labels(section: dict[str, Any]) -> list[tuple[str, str]]:
    return [(s["status"], s["source"]) for s in section["sources"]]


async def get(client: httpx.AsyncClient, slug: str = "lisbon", **params: str) -> httpx.Response:
    return await client.get(f"/v1/explore/{slug}", params=params)


async def test_a_place_gives_its_dining_and_sights(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    response = await get(db_client)
    assert response.status_code == 200
    body = response.json()
    assert body["place"]["slug"] == "lisbon"
    assert body["dining"]["state"] == "filled"
    assert body["dining"]["venues"][0]["name"] == "Venue 1"
    assert body["sights"]["state"] == "filled"
    assert body["sights"]["sights"][0]["name"] == "Sight 2"
    assert body["unavailable_reason"] is None
    assert outside.calls == ["overpass:dining", "overpass:sights"]  # in series, never together


async def test_events_are_not_offered_yet(db_client: httpx.AsyncClient, outside: Outside) -> None:
    assert (await get(db_client)).json()["events"] is None


async def test_unknown_place_is_404(db_client: httpx.AsyncClient, outside: Outside) -> None:
    response = await get(db_client, "nowhere-at-all")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert outside.calls == []


async def test_valletta_opens_because_a_capital_stays_on_the_list(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Valletta (Q23800, 5,197 people on Wikidata, read 20 Dec 2026) is Malta's capital, so decision
    0026 keeps it below the 15,000 floor; the Explore landing's fourth chip opens it (#395)."""
    response = await get(db_client, "valletta")
    assert response.status_code == 200
    assert response.json()["place"]["slug"] == "valletta"


async def test_a_shared_name_offers_choices(db_client: httpx.AsyncClient, outside: Outside) -> None:
    """York is England's (Q42462) and Pennsylvania's (Q821105): the bare name asks which."""
    response = await get(db_client, "york")
    assert response.status_code == 409
    body = response.json()
    assert body["detail"] == "Which country is York in?"
    slugs = {c["slug"]: c["country"] for c in body["choices"]}
    assert slugs["york-united-kingdom"] == "United Kingdom"
    assert slugs["york-united-states"] == "United States"
    assert outside.calls == []
    assert (await get(db_client, "york-united-kingdom")).status_code == 200


async def test_a_shared_name_in_one_country_asks_which_one(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Lohne (Q539693) and Löhne (Q14863) are both "lohne" and both in Germany, so the question
    is "Which Lohne do you mean?", not which country."""
    response = await get(db_client, "lohne-germany")
    assert response.status_code == 409
    body = response.json()
    assert body["detail"] == "Which Lohne do you mean?"
    assert {c["qid"] for c in body["choices"]} == {"Q539693", "Q14863"}


async def test_a_country_or_region_offers_towns_instead(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Owner, 14 Dec 2026, "Towns and cities only (Recommended)": Portugal (Q45, a country) and
    Scotland (Q22, a region) are not opened; each answers 409 with eight towns."""
    for slug, name in (("portugal", "Portugal"), ("scotland", "Scotland")):
        response = await get(db_client, slug)
        assert response.status_code == 409, slug
        body = response.json()
        assert (
            body["detail"]
            == f"Explore opens for towns and cities. Which place in {name} do you mean?"
        )
        assert len(body["choices"]) == 8
    assert outside.calls == []


async def test_a_country_with_no_towns_is_404(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    response = await get(db_client, "vatican-city")
    assert response.status_code == 404
    assert (
        response.json()["detail"]
        == "Explore opens for towns and cities, and the list has none for Vatican City."
    )


async def test_a_reversed_or_long_range_is_422(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Working: 2026-12-20 to 2026-12-19 is a day backwards. 2026-12-14 to 2027-01-14 is 31 days
    (December has 31 days: 17 days to 31 Dec, then 14 more), the longest allowed; to 2027-01-15
    is 32."""
    backwards = await get(db_client, **{"from": "2026-12-20", "to": "2026-12-19"})
    assert backwards.status_code == 422
    assert (await get(db_client, **{"from": "2026-12-14", "to": "2027-01-15"})).status_code == 422
    assert (await get(db_client, **{"from": "2026-12-14", "to": "2027-01-14"})).status_code == 200
    assert (await get(db_client, **{"from": "tomorrow"})).status_code == 422
    assert outside.calls.count("overpass:dining") == 1  # only the allowed range made calls


async def test_dates_outside_the_window_are_422_not_500(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Working: today is 14 Dec 2026. The window runs from yesterday, 13 Dec 2026, to today + 366
    days: 14 Dec 2026 + 365 days is 14 Dec 2027, so +366 is 15 Dec 2027. Anything outside is 422
    (a date near the year 9999 once made `from + 30 days` overflow into a 500)."""
    for bad in (
        {"from": "9999-12-31"},
        {"from": "9999-12-31", "to": "9999-12-31"},
        {"from": "0001-01-01"},
        {"to": "9999-12-31"},
        {"from": "2026-12-12"},  # two days ago
        {"from": "2026-12-13", "to": "2027-12-16"},  # one day past the window
        {"from": "2027-12-16"},
    ):
        response = await get(db_client, **bad)
        assert response.status_code == 422, bad
        assert response.headers["content-type"].startswith("application/problem+json"), bad
    ok = await get(db_client, **{"from": "2026-12-13", "to": "2026-12-14"})
    assert ok.status_code == 200
    edge = await get(db_client, **{"from": "2027-12-15", "to": "2027-12-15"})
    assert edge.status_code == 200


async def test_a_default_end_is_held_inside_the_window(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """From the last allowed day, "30 days on" would pass the window, so the end stops at it."""
    body = (await get(db_client, **{"from": "2027-12-15"})).json()
    assert (body["date_from"], body["date_to"]) == ("2027-12-15", "2027-12-15")


async def test_no_dates_means_the_next_30_days(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Working: today is 14 Dec 2026; 30 days on is 14 + 30 = 44, 44 - 31 = 13 Jan 2027."""
    body = (await get(db_client)).json()
    assert (body["date_from"], body["date_to"]) == ("2026-12-14", "2027-01-13")


async def test_given_dates_are_used(db_client: httpx.AsyncClient, outside: Outside) -> None:
    body = (await get(db_client, **{"from": "2026-12-20", "to": "2026-12-22"})).json()
    assert (body["date_from"], body["date_to"]) == ("2026-12-20", "2026-12-22")
    only_from = (await get(db_client, **{"from": "2026-12-20"})).json()
    assert only_from["date_to"] == "2027-01-19"  # from + 30 days: 20 + 30 = 50, 50 - 31 = 19 Jan


async def test_a_place_with_no_position_makes_no_calls(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Dibër Municipality (Q13037427, a place in Albania) has no position in the list. It
    resolves, every section is in the error state with an Unavailable label and the reason, and
    nothing was asked of any outside server."""
    slug = next(e.place.slug for e in places.all_places() if e.place.qid == "Q13037427")
    response = await get(db_client, slug)
    assert response.status_code == 200
    body = response.json()
    assert body["place"]["position"] is None
    assert body["unavailable_reason"] == "Layover has no map position for this place"
    for section in ("dining", "sights"):
        assert body[section]["state"] == "error"
        assert labels(body[section]) == [("unavailable", "OpenStreetMap")]
    assert body["dining"]["venues"] == []
    assert body["sights"]["sights"] == []
    assert body["events"] is None
    assert outside.calls == []


async def test_sights_failing_keeps_dining(db_client: httpx.AsyncClient, outside: Outside) -> None:
    outside.sights = 429
    body = (await get(db_client)).json()
    assert body["sights"]["state"] == "error"
    assert body["sights"]["sights"] == []
    assert labels(body["sights"]) == [("unavailable", "OpenStreetMap")]
    assert body["dining"]["state"] == "filled"
    assert body["dining"]["venues"]


async def test_dining_failing_keeps_sights(db_client: httpx.AsyncClient, outside: Outside) -> None:
    outside.dining = httpx.ReadTimeout("slow")
    body = (await get(db_client)).json()
    assert body["dining"]["state"] == "error"
    assert body["dining"]["venues"] == []
    assert body["sights"]["state"] == "filled"


async def test_a_repeat_visit_is_cached_with_its_age(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    first = (await get(db_client)).json()
    again = (await get(db_client)).json()
    assert outside.calls == ["overpass:dining", "overpass:sights"]  # nothing asked the second time
    assert first["dining"]["sources"][0]["status"] == "live"
    assert again["dining"]["sources"][0]["status"] == "cached"
    assert again["sights"]["sources"][0]["status"] == "cached"
    assert (
        again["dining"]["sources"][0]["captured_at"] == first["dining"]["sources"][0]["captured_at"]
    )


async def test_cache_keys_hold_the_country_and_qid_not_the_slug(
    db_client: httpx.AsyncClient, outside: Outside, db_session: Any
) -> None:
    """A slug can change when the place list is refreshed; the QID in its country does not.
    Lisbon is Q597 in Portugal (places.json)."""
    from sqlalchemy import select

    from app.explore.models import SourceCacheRow

    await get(db_client)
    keys = set((await db_session.scalars(select(SourceCacheRow.key))).all())
    assert keys == {"dining:Portugal:Q597", "sights:Portugal:Q597"}


async def test_over_the_daily_cap_the_sections_are_unavailable(
    db_client: httpx.AsyncClient, outside: Outside, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a cap of 1, the first place's dining uses the day's one call; its sights and the
    next place's section is Unavailable (error), never empty, and Overpass is asked once."""
    monkeypatch.setattr(cache, "DAILY_CAP", 1)
    body = (await get(db_client)).json()
    assert body["dining"]["state"] == "filled"
    assert body["sights"]["state"] == "error"
    assert labels(body["sights"]) == [("unavailable", "OpenStreetMap")]
    assert outside.calls == ["overpass:dining"]


async def test_the_response_is_valid_json_for_the_contract(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    from app.contract.explore import ExploreResult

    response = await get(db_client)
    ExploreResult.model_validate_json(response.content)
    assert json.loads(response.content)["place"]["qid"] == "Q597"


async def test_a_bare_name_that_one_town_has_opens_that_town(
    db_client: httpx.AsyncClient, outside: Outside
) -> None:
    """Paraná (Argentina) is the only town called Paraná; its slug is "parana-argentina" because
    a region in Brazil shares the name, so the bare "parana" used to be 404 (places.json, 15 Dec
    2026)."""
    response = await get(db_client, "parana")
    assert response.status_code == 200
    assert response.json()["place"]["slug"] == "parana-argentina"
