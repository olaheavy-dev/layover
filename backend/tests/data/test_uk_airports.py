"""The UK airports data file: each airport has a code, and each group holds listed airports.

Source: backend/src/app/data/uk_airports.json, made by tools/refresh_uk_airports.py from OurAirports
(airports) and Wikidata P931 "place served by transport hub" (city groups).
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

DATA_FILE = Path(__file__).parents[2] / "src" / "app" / "data" / "uk_airports.json"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return loaded


def test_every_airport_has_an_iata_code(data: dict[str, Any]) -> None:
    """Source: uk_airports.json, OurAirports rows with scheduled service and an IATA code."""
    assert data["airports"], "the file lists no airports"
    codes = [airport["iata"] for airport in data["airports"]]
    assert all(re.fullmatch(r"[A-Z]{3}", code) for code in codes)
    assert len(set(codes)) == len(codes), "a code is listed twice"
    assert codes == sorted(codes)
    for airport in data["airports"]:
        assert airport["name"].strip()
        assert airport["type"] != "closed"


def test_file_records_source_and_date(data: dict[str, Any]) -> None:
    """Source: uk_airports.json records OurAirports and Wikidata, each with its date and licence."""
    assert "OurAirports" in data["source"]
    assert "Wikidata" in data["source"]
    for key in ("airports_source", "city_groups_source"):
        source = data[key]
        assert source["name"]
        assert source["url"].startswith("https://")
        assert DATE.match(source["downloaded"])
        assert source["licence"]
    assert data["airports_source"]["name"] == "OurAirports"
    assert data["city_groups_source"]["name"] == "Wikidata"
    assert "P931" in data["city_groups_source"]["query"]


def test_groups_only_hold_listed_airports(data: dict[str, Any]) -> None:
    """Source: uk_airports.json, Wikidata P931; a group's codes are all in the airport list."""
    listed = {airport["iata"] for airport in data["airports"]}
    for group in data["city_groups"]:
        assert set(group["codes"]) <= listed, group["label"]


def test_a_group_has_at_least_two_codes(data: dict[str, Any]) -> None:
    """Source: uk_airports.json; a group is a place that two or more listed airports serve."""
    assert data["city_groups"], "the file has no city groups"
    for group in data["city_groups"]:
        assert len(group["codes"]) >= 2, group["label"]
        assert group["codes"] == sorted(group["codes"])
        assert group["value"] == "any-" + re.sub(r"[^a-z0-9]+", "-", group["label"].lower()).strip(
            "-"
        )
        assert re.fullmatch(r"Q\d+", group["wikidata"])


def test_elsewhere_lists_non_uk_airports_by_code(data: dict[str, Any]) -> None:
    """Source: uk_airports.json `elsewhere`, OurAirports rows outside GB ("not a UK airport")."""
    uk = {airport["iata"] for airport in data["airports"]}
    assert data["elsewhere"]
    for row in data["elsewhere"]:
        assert re.fullmatch(r"[A-Z]{3}", row["iata"])
        assert row["country"] != "GB"
        assert row["iata"] not in uk


def test_every_listed_airport_has_a_valid_position(data: dict[str, Any]) -> None:
    """#240. Source: uk_airports.json, OurAirports `latitude_deg` and `longitude_deg` (public).

    A position is `lat` and `lon` together, to 4 places, inside the WGS84 ranges and never 0, 0
    (the contract's GeoPoint refuses 0, 0: decision 0011, rule 4). An airport OurAirports cannot
    place has neither.
    """
    for key in ("airports", "elsewhere"):
        placed = 0
        for airport in data[key]:
            assert ("lat" in airport) == ("lon" in airport), airport["iata"]
            if "lat" not in airport:
                continue
            placed += 1
            lat, lon = airport["lat"], airport["lon"]
            assert -90 <= lat <= 90, airport["iata"]
            assert -180 <= lon <= 180, airport["iata"]
            assert (lat, lon) != (0, 0), airport["iata"]
            assert round(lat, 4) == lat, airport["iata"]
            assert round(lon, 4) == lon, airport["iata"]
        assert placed > 0.99 * len(data[key]), key


def test_the_uk_airports_sit_in_the_uk(data: dict[str, Any]) -> None:
    """#240. A loose box around the UK: latitude 49 to 61 north, longitude 9 west to 2 east.

    The box is the agent's sanity check, not a source: it only catches swapped or sign-flipped
    numbers. Every listed UK airport with a position must fall inside it.
    """
    for airport in data["airports"]:
        if "lat" in airport:
            assert 49 <= airport["lat"] <= 61, airport["iata"]
            assert -9 <= airport["lon"] <= 2, airport["iata"]
