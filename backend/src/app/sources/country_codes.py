"""A place's ISO 3166-1 alpha-2 code, from a Wikidata data file (cached data, no network).

`data/country_codes.json` is made by `tools/refresh_country_codes.py` (CC0; its docstring gives
the rules). Some places have their own code, not their country's (Hong Kong is listed under
China), so the place's own comes first. No code known gives None, never a guess (decision 0011).
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_DATA = Path(__file__).resolve().parent.parent / "data"


def _json(name: str) -> Any:
    return json.loads((_DATA / name).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load() -> tuple[dict[str, str], dict[str, str]]:
    """Entry ID to its own code, and country name (as `places.json` files it) to country code."""
    codes = _json("country_codes.json")
    by_name = {
        country: codes["codes"][entry[0]]
        for country, entries in _json("places.json")["places"].items()
        for entry in entries
        if entry[2] == "country" and entry[0] in codes["codes"]
    }
    return codes["own"], by_name


def country_code_for(place_id: str, country: str) -> str | None:
    """The code for the place with this Wikidata ID, listed under `country` (the country's name,
    as `TripPlace.country` has it): the place's own code first, else its country's, else None."""
    own, by_name = _load()
    return own.get(place_id) or by_name.get(country)
