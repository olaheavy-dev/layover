"""Which GOV.UK foreign travel advice page covers a place (#435).

`data/fcdo_pages.json` is matched by hand and checked by tests over every place in `places.json`:
never by a country name alone, since GOV.UK's names differ ("Czechia", "USA") and some
territories have their own page (Hong Kong under China). The place is looked up by its ID in
today's place list, never by the country a trip saved: a trip about Yalta saved under Russia gets
Ukraine's page (#287).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from app.contract.place import TripPlace
from app.contract.widgets.not_known import TRAVEL_ADVICE
from app.tools.place_match import listed_place

_DATA = Path(__file__).resolve().parent.parent / "data" / "fcdo_pages.json"


@dataclass(frozen=True)
class AdvicePage:
    slug: str
    name: str  # GOV.UK's own name for the page's country


@cache
def _table() -> dict[str, Any]:
    table: dict[str, Any] = json.loads(_DATA.read_text(encoding="utf-8"))
    return table


def listed_today(place: TripPlace) -> TripPlace:
    """The place as the list has it now; as given when the list no longer has its ID."""
    return listed_place(place.id, place.country) or place


def advice_page(place: TripPlace) -> AdvicePage | None:
    """The page that covers `place`, or None: GOV.UK has none, or the list no longer has the place
    (its saved country is never trusted)."""
    listed = listed_place(place.id, place.country)
    if listed is None:
        return None
    table = _table()
    row = next(
        (
            row
            for row in table["places"]
            if (row["wikidata"], row["country"]) == (listed.id, listed.country)
        ),
        None,
    )
    row = row or table["territories"].get(listed.country_code) or table["countries"][listed.country]
    slug = row["page"]
    return None if slug is None else AdvicePage(slug, table["pages"][slug])


def page_url(slug: str | None) -> str:
    """The public page's address; with no slug, the general travel advice page."""
    return TRAVEL_ADVICE if slug is None else f"{TRAVEL_ADVICE}/{slug}"


def quoted_page(url: str) -> str | None:
    """The page an address is on, as `page_url` writes it; None for any other address, the
    general travel advice page among them."""
    if not url.startswith(f"{TRAVEL_ADVICE}/"):
        return None
    slug = url.removeprefix(f"{TRAVEL_ADVICE}/").split("/")[0].split("#")[0]
    return page_url(slug) if slug else None


@dataclass(frozen=True)
class KnownName:
    country: str | None  # None: no page is right for the name, so Layover asks


def known_name(name: str) -> KnownName | None:
    """A reviewed name the place list would send to the wrong country ("Holland", "Kashmir"),
    folded as the list's names are."""
    row = _table()["names"].get(name)
    return None if row is None else KnownName(row["country"])
