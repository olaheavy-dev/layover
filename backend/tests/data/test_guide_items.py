"""The reviewed table of guide items (`app/data/guide_items.json`, issue #487).

The file is made by `tools/refresh_guide_items.py` from the review in `tools/data/guide-items.json`.
Expected IDs are Wikidata's: Tromsø Q42328401 (guide item Q26087), Ålesund Q42900680 (Q62266),
Tulum Q277408 (Q725883) and Sicily, the island, Q4951156 (Q1460).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from app.sources.guide_items import guide_items

BACKEND = Path(__file__).resolve().parents[2]
DATA = BACKEND / "src/app/data"


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


TABLE = _json(DATA / "guide_items.json")
REVIEWED = _json(BACKEND.parent / "tools/data/guide-items.json")["rows"]
PLACES = {
    e[0]: (e[1], e[2])
    for entries in _json(DATA / "places.json")["places"].values()
    for e in entries
}


def test_the_table_holds_the_four_places_of_the_issue() -> None:
    found = {place: row.item for place, row in guide_items().items()}
    assert {
        "Q42328401": "Q26087",
        "Q42900680": "Q62266",
        "Q277408": "Q725883",
        "Q4951156": "Q1460",
    }.items() <= found.items()


def test_the_table_is_exactly_the_reviewed_rows_that_are_kept() -> None:
    kept = {(r["place"], r["guide"], r["read"]) for r in REVIEWED if r["keep"]}
    assert {(r["place"], r["guide"], r["read"]) for r in TABLE["places"]} == kept
    assert len(TABLE["places"]) == len(kept)
    assert all(r["reason"] and r["read"] for r in REVIEWED)


def test_every_row_is_a_listed_town_or_island_with_its_guides_title() -> None:
    """Working: only a row added by hand may have a title other than the place's name."""
    for row in TABLE["places"]:
        name, kind = PLACES[row["place"]]
        assert kind == "place"
        assert row["title"].casefold() == name.casefold()
        assert row["link"] in {"capital of", "in", "by hand"}


def test_the_table_names_its_source_licence_and_date() -> None:
    source = TABLE["source"]
    assert source["licence"] == "CC0"
    assert source["url"].startswith("https://")
    assert date.fromisoformat(source["downloaded"])


def test_a_settlement_on_a_larger_island_has_no_row() -> None:
    """Askøy (Q10419861) is a settlement; the guide of that name covers the whole island."""
    assert "Q10419861" not in guide_items()
