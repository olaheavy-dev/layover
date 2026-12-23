"""Make backend/src/app/data/territory_currencies.json: the currency of each code no listed country has.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_territory_currencies.py

Standard library only. Needs the network, so it is never part of `make check`.

Some places have their own ISO 3166-1 code (Hong Kong is HK, Bonaire is BQ: data/country_codes.json,
`own`), and country_currencies.json holds listed countries only. This reads the same Wikidata
statements for the territory with each such code (CC0, on Wikidata's QLever query service).

1. The territory is the item with that code (P297) and an ISO 3166-1 numeric code (P299), not
   dissolved (P576). Exactly one item must have it, or nothing is written.
2. Its currencies follow refresh_country_currencies.py's rules. A territory can keep none, one or
   several; Layover names a currency only when there is exactly one.

A refresh in which fewer than 80% of the territories have a currency is refused.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import refresh_country_currencies as countries  # noqa: E402

DATA = countries.ROOT / "backend" / "src" / "app" / "data"
DEFAULT_OUTPUT = DATA / "territory_currencies.json"

Row = dict[str, Any]

ITEMS_QUERY = """PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?item ?code ?label WHERE {
  VALUES ?code { %s }
  ?item wdt:P297 ?code . ?item wdt:P299 ?numeric .
  MINUS { ?item wdt:P576 ?dissolved }
  ?item rdfs:label ?label . FILTER(LANG(?label) = "en")
}
ORDER BY ?code ?item"""


def wanted_codes(codes_doc: Row, currencies_doc: Row) -> list[str]:
    """The `own` codes that no country in country_currencies.json has."""
    covered = {codes_doc["codes"].get(c["wikidata"]) for c in currencies_doc["countries"]}
    return sorted(set(codes_doc["own"].values()) - covered)


def build_items_query(codes: list[str]) -> str:
    return ITEMS_QUERY % " ".join(f'"{code}"' for code in codes)


def territories(codes: list[str], items: list[Row], rows: list[Row], today: date) -> list[Row]:
    """One entry per code, in code order; refuses a code without exactly one item."""
    by_code: dict[str, dict[str, str]] = {}
    for item in items:
        by_code.setdefault(item["code"], {})[item["item"]] = item["name"]
    wrong = [code for code in codes if len(by_code.get(code, {})) != 1]
    if wrong:
        raise ValueError(f"not exactly one Wikidata item for: {', '.join(wrong)}")
    names = {qid: name for code in codes for qid, name in by_code[code].items()}
    entries = {e["wikidata"]: e for e in countries.current_currencies(rows, names, today)}
    found = []
    for code in sorted(codes):
        ((qid, name),) = by_code[code].items()
        found.append({"code": code, "wikidata": qid, "name": name, "currencies": entries[qid]["currencies"]})
    return found


def fetch_items(query: str) -> list[Row]:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or countries.DEFAULT_USER_AGENT
    request = urllib.request.Request(
        countries.SPARQL_URL,
        data=urllib.parse.urlencode({"query": query}).encode(),
        headers={"User-Agent": agent, "Accept": "application/sparql-results+json"},
    )
    with urllib.request.urlopen(request, timeout=countries.TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        bindings = json.load(response)["results"]["bindings"]
    return [
        {"item": b["item"]["value"].rsplit("/", 1)[-1], "code": b["code"]["value"], "name": b["label"]["value"]}
        for b in bindings
    ]


def render(document: Row) -> str:
    head = {k: v for k, v in document.items() if k != "territories"}
    lines = ",\n".join("    " + json.dumps(t, ensure_ascii=False) for t in document["territories"])
    return json.dumps(head, indent=2, ensure_ascii=False)[:-2].rstrip() + ',\n  "territories": [\n' + lines + "\n  ]\n}\n"


def main(
    argv: list[str] | None = None,
    fetch_items: Callable[[str], list[Row]] = fetch_items,
    fetch_currencies: Callable[[str], list[Row]] = countries.fetch,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    now = today or datetime.now(timezone.utc).date()
    codes = wanted_codes(
        json.loads((DATA / "country_codes.json").read_text(encoding="utf-8")),
        json.loads((DATA / "country_currencies.json").read_text(encoding="utf-8")),
    )
    items = fetch_items(build_items_query(codes))
    query = countries.build_query(sorted({item["item"] for item in items}))
    found = territories(codes, items, fetch_currencies(query), now)
    with_currency = sum(1 for t in found if t["currencies"])
    if with_currency < countries.MIN_SHARE_WITH_CURRENCY * len(found):
        print(f"Only {with_currency} of {len(found)} territories have a currency, so nothing was written.", file=sys.stderr)
        return 1
    document: Row = {
        "source": {
            "name": "Wikidata",
            "page": countries.PAGE,
            "url": countries.SPARQL_URL,
            "items_query": build_items_query(codes),
            "query": query,
            "downloaded": now.isoformat(),
            "licence": "CC0",
        },
        "territories": found,
    }
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(render(document), encoding="utf-8")
    temporary.replace(args.output)
    print(f"Wrote {args.output}: {len(found)} territories, {with_currency} with a currency.")
    print("Not exactly one:", ", ".join(t["name"] for t in found if len(t["currencies"]) != 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
