"""Places whose Wikivoyage guide is linked to another Wikidata item (#487).

`data/guide_items.json` is made by `tools/refresh_guide_items.py`, each row read by a person. A row
is used only when the place's own item has no guide, and the page must name the row's item.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "data" / "guide_items.json"


@dataclass(frozen=True)
class GuideItem:
    item: str  # the Wikidata item the guide is linked to
    title: str


@lru_cache(maxsize=1)
def guide_items() -> dict[str, GuideItem]:
    """By the place's Wikidata ID."""
    rows = json.loads(_PATH.read_text(encoding="utf-8"))["places"]
    return {row["place"]: GuideItem(row["guide"], row["title"]) for row in rows}
