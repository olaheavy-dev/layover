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
