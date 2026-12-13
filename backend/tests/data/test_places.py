"""The places data file: backend/src/app/data/places.json, made by tools/refresh_places.py."""

import json
from pathlib import Path
from typing import Any

DATA_FILE = Path(__file__).parents[2] / "src" / "app" / "data" / "places.json"


def test_angola_is_back() -> None:
    """Angola keeps its entries although Wikidata no longer gives it an English label (#270).

    On 8 Dec 2026 a Wikidata bot removed the English label from Angola (Q916), leaving a "mul" one.
    Source: Wikidata Q916 (country), Q3897 (Luanda) and Q207322 (Huambo). The refresh of 12 Dec 2026
    kept Angola's 140 entries (the country and 139 places and regions), so a refresh that loses the
    "mul" fallback fails here. The floor of 100 is a margin below 140, not Wikidata's own figure.
    """
    places: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))["places"]
    angola = {row[0]: row for row in places["Angola"]}
    assert angola["Q916"][1:3] == ["Angola", "country"]
    assert angola["Q3897"][1:3] == ["Luanda", "place"]
    assert angola["Q207322"][1:3] == ["Huambo", "place"]
    assert len(angola) >= 100


def _places() -> dict[str, Any]:
    places: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))["places"]
    return places


def test_uk_places_are_listed_under_the_united_kingdom() -> None:
    """Decision 0023: the United Kingdom is a country entry with its four regions and its places.

    Source: Wikidata Q145 (United Kingdom), Q21 England, Q22 Scotland, Q25 Wales, Q26 Northern
    Ireland (first-level regions by P150) and Q23436 Edinburgh (about 500,000 people, an English
    Wikipedia article). The refresh of 13 Dec 2026 listed 1,017 UK places; the floor of 800 is a
    margin below that."""
    uk = {row[0]: row for row in _places()["United Kingdom"]}
    assert uk["Q145"][1:3] == ["United Kingdom", "country"]
    for region_id, name in (
        ("Q21", "England"),
        ("Q22", "Scotland"),
        ("Q25", "Wales"),
        ("Q26", "Northern Ireland"),
    ):
        assert uk[region_id][1:3] == [name, "region"]
    assert uk["Q23436"][1:3] == ["Edinburgh", "place"]
    assert sum(1 for row in uk.values() if row[2] == "place") >= 800


def test_the_file_has_no_uk_names_key() -> None:
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    assert "uk_names" not in raw
    assert set(raw) == {"source", "fields", "places"}


def test_saint_helier_is_listed_only_under_jersey() -> None:
    """Wikidata also reaches Saint Helier (Q147738) through the UK (P17/P17); it is listed once,
    under Jersey."""
    listed = [country for country, rows in _places().items() for row in rows if row[0] == "Q147738"]
    assert listed == ["Jersey"]


def test_a_place_in_another_country_is_not_also_a_uk_place() -> None:
    """Suakin (Q571215) is in Sudan, and the islands Ireland (Q22890) and Cyprus (Q644636) are in
    their own countries, although Wikidata also reaches each under the UK. None is listed under the
    UK: Suakin is listed under Sudan, and the two islands are not listed at all, because in their
    own countries the country entry of the same name wins."""
    uk_ids = {row[0] for row in _places()["United Kingdom"]}
    assert not uk_ids & {"Q571215", "Q22890", "Q644636"}
    assert any(row[0] == "Q571215" for row in _places()["Sudan"])


def test_places_file_is_under_the_size_limit() -> None:
    """The pre-commit hook allows 3 MiB (`--maxkb=3072` in .pre-commit-config.yaml)."""
    assert DATA_FILE.stat().st_size <= 3 * 1024 * 1024
