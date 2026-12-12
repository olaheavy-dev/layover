"""The currency a country uses, from a Wikidata data file (cached data, no network).

`data/country_currencies.json` is made by `tools/refresh_country_currencies.py` from Wikidata
(CC0): each country's current currencies with their ISO 4217 code and English name, keyed by the
country's Wikidata ID (the same IDs as `places.json`). A value is "cached", dated by the day
the file was downloaded. A country with no current currency, with more than one, or not in the
file gives None, shown as "Not known": a currency is never guessed (decision 0011 rules 1 and 4).
"""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.contract.common import SourceLabel

_DATA = Path(__file__).resolve().parent.parent / "data" / "country_currencies.json"


class CountryCurrency(BaseModel):
    """The one currency a country uses, with where that came from."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    name: str
    source: SourceLabel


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
    source = data["source"]
    return CountryCurrency(
        code=currency["code"],
        name=currency["name"],
        source=SourceLabel(
            status="cached",
            source=source["name"],
            source_url=source["page"],
            data_date=date.fromisoformat(source["downloaded"]),
            date_kind="downloaded",
        ),
    )
