"""Places whose Wikivoyage guide is linked to another Wikidata item (#487).

`data/guide_items.json` is made by `tools/refresh_guide_items.py`, each row read by a person. A row
is used only when the place's own item has no guide, and the page must name the row's item.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.sources import mediawiki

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


def title_to_ask(qid: str, name: str) -> str:
    """The guide page to ask for by title: the table's for a place in it, else the place's name."""
    other = guide_items().get(qid)
    return other.title if other else name


def guide_page(payload: Any, qid: str) -> dict[str, Any] | None:
    """The page of a query when it is about the place's own item, else about the table's item."""
    page = mediawiki.page_about(payload, qid)
    other = guide_items().get(qid)
    if page is None and other is not None:
        page = mediawiki.page_about(payload, other.item)
    return page
