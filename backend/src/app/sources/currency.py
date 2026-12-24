"""The currency a country uses, from a Wikidata data file (cached data, no network).

`data/country_currencies.json` is made by `tools/refresh_country_currencies.py` from Wikidata
(CC0): each country's current currencies with their ISO 4217 code and English name, keyed by the
country's Wikidata ID (the same IDs as `places.json`). A value is "cached", dated by the day
the file was downloaded. A country with no current currency, with more than one, or not in the
file gives None, shown as "Not known": a currency is never guessed (decision 0011 rules 1 and 4).

A place is looked up by its ISO 3166-1 code (`currencies_at`). Some codes belong to no listed
country (Hong Kong HK, Bonaire's BQ): `data/territory_currencies.json`, made by
`tools/refresh_territory_currencies.py` from the same Wikidata statements, covers those.
"""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.contract.common import SourceLabel

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_DATA = _DATA_DIR / "country_currencies.json"
_TERRITORIES = _DATA_DIR / "territory_currencies.json"


class CountryCurrency(BaseModel):
    """The one currency a country uses, with where that came from."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    name: str
    source: SourceLabel


class Currency(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    name: str


class AreaCurrencies(BaseModel):
    """The currencies of the country or territory with one code: none, one or several."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    currencies: tuple[Currency, ...]
    source: SourceLabel


def _label(source: dict[str, str], read: str | None = None) -> SourceLabel:
    """`read` is the day one row was read, when that is not the day the file was downloaded."""
    return SourceLabel(
        status="cached",
        source=source["name"],
        source_url=source["page"],
        data_date=date.fromisoformat(read or source["downloaded"]),
        date_kind="downloaded",
    )


@lru_cache(maxsize=1)
def _by_code() -> dict[str, AreaCurrencies]:
    """Code to its currencies: a listed country's first, else the territory's."""
    codes = json.loads((_DATA_DIR / "country_codes.json").read_text(encoding="utf-8"))["codes"]
    territories = json.loads(_TERRITORIES.read_text(encoding="utf-8"))
    countries = _load()
    found = {
        entry["code"]: AreaCurrencies(
            name=entry["name"],
            currencies=entry["currencies"],
            source=_label(territories["source"]),
        )
        for entry in territories["territories"]
    }
    for entry in countries["countries"]:
        if (code := codes.get(entry["wikidata"])) is not None:
            found[code] = AreaCurrencies(
                name=entry["name"],
                currencies=entry["currencies"],
                source=_label(countries["source"], entry.get("read")),
            )
    return found


def currencies_at(country_code: str) -> AreaCurrencies | None:
    """The currencies of the area with this ISO 3166-1 alpha-2 code, or None for no such code."""
    return _by_code().get(country_code)


@lru_cache(maxsize=1)
def _load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_DATA.read_text(encoding="utf-8"))
    return data


def currency_for(country_qid: str) -> CountryCurrency | None:
    """The currency of the country with this Wikidata ID, or None when it is not known."""
    data = _load()
    entry = next((c for c in data["countries"] if c["wikidata"] == country_qid), None)
    if entry is None or len(entry["currencies"]) != 1:
        return None
    currency = entry["currencies"][0]
    return CountryCurrency(
        code=currency["code"],
        name=currency["name"],
        source=_label(data["source"], entry.get("read")),
    )
