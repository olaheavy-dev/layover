"""Make backend/src/app/data/country_currencies.json from Wikidata: the currency each country uses.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_country_currencies.py

Standard library only. Needs the network, so it is never part of `make check`.

Countries: every `country` entry in backend/src/app/data/places.json (the fixed place list, itself made from
Wikidata by tools/refresh_places.py), by Wikidata ID, and the United Kingdom (Q145), whose places that list leaves out. The tool never types a country or a currency.

Currencies: one SPARQL query on Wikidata's own query service (QLever, the same CC0 data as
tools/refresh_places.py uses). For each country it reads every "currency" statement (P38) with its end time
(P582, optional) and rank, and the currency's ISO 4217 code (P498) and English label. The tool then keeps a statement only when all of these hold (Wikidata's
own qualifiers, no hand-picked answers):

1. Its rank is not deprecated.
2. It has no end time (P582) on or before today.
3. It has no "applies to part" (P518), and no "applies to jurisdiction" (P1001) other than the country itself:
   such a statement is about a territory, not the whole country (France's CFP franc).
4. The currency's code matches ^[A-Z]{3}$ (Wikidata's P498 also holds numeric codes such as "203").
5. If several statements remain and exactly one has preferred rank, only that one is kept.

A country can then keep zero, one or several currencies: the lookup in backend/src/app/sources/currency.py
shows a country's currency only when it has exactly one, and says "Not known" for the others (never a guess).

Safety: a refresh in which fewer than 80% of the countries have a current currency is refused (a broken query),
and the file is written through a temporary file.

File shape: `source` (name, page, url, query, downloaded, licence), `countries` (one entry per country: `wikidata`,
`name`, `currencies` as a list of `{code, name}`).

User-Agent: a generic one is enough. To send your own, set WIKIDATA_USER_AGENT before a refresh
(docs/references/data-sources.md).
"""

from __future__ import annotations

import argparse
import re
import json
import os
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

SPARQL_URL = "https://query-next.wikidata.org/sparql"
PAGE = "https://www.wikidata.org/wiki/Property:P38"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "backend" / "src" / "app" / "data" / "country_currencies.json"
DEFAULT_PLACES = ROOT / "backend" / "src" / "app" / "data" / "places.json"
# Generic on purpose: it names no person and no project.
DEFAULT_USER_AGENT = "layover-data-refresh/1.0"
TIMEOUT_SECONDS = 120
MIN_SHARE_WITH_CURRENCY = 0.8
# An ISO 4217 alphabetic code; Wikidata's P498 also holds numeric codes such as "203".
ALPHA_CODE = re.compile(r"^[A-Z]{3}$")

# places.json does not list the United Kingdom's own places, but Layover still needs its currency.
UNITED_KINGDOM = ("Q145", "United Kingdom")

Row = dict[str, Any]

QUERY_TEMPLATE = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?country ?currency ?code ?label ?end ?rank ?part ?jurisdiction WHERE {
  VALUES ?country { %s }
  ?country p:P38 ?st . ?st ps:P38 ?currency . ?st wikibase:rank ?rank .
  OPTIONAL { ?st pq:P582 ?end }
  OPTIONAL { ?st pq:P518 ?part }
  OPTIONAL { ?st pq:P1001 ?jurisdiction }
  ?currency wdt:P498 ?code .
  ?currency rdfs:label ?label . FILTER(LANG(?label) = "en")
}
ORDER BY ?country ?currency"""


def countries(places_doc: Row) -> dict[str, str]:
    """Wikidata ID to name for every country entry of places.json, plus the United Kingdom."""
    found: dict[str, str] = {}
    for name, entries in places_doc["places"].items():
        for entry in entries:
            if entry[2] == "country":
                found[entry[0]] = entry[1]
    found.setdefault(*UNITED_KINGDOM)
    return found


def build_query(qids: list[str]) -> str:
    return QUERY_TEMPLATE % " ".join(f"wd:{q}" for q in sorted(qids))


def _tail(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def parse_results(payload: Row) -> list[Row]:
    """Wikidata's JSON result into plain rows."""
    rows: list[Row] = []
    for b in payload["results"]["bindings"]:
        rows.append(
            {
                "country": _tail(b["country"]["value"]),
                "currency": _tail(b["currency"]["value"]),
                "code": b["code"]["value"],
                "name": b["label"]["value"],
                "end": b["end"]["value"][:10] if "end" in b else None,
                "rank": _tail(b["rank"]["value"]).rsplit("#", 1)[-1],
                "part": _tail(b["part"]["value"]) if "part" in b else None,
                "jurisdiction": _tail(b["jurisdiction"]["value"]) if "jurisdiction" in b else None,
            }
        )
    return rows


def is_current(row: Row, today: date) -> bool:
    """A statement Layover may use for the whole country.

    Not deprecated; no end time on or before today; no "applies to part" (P518); no "applies to
    jurisdiction" (P1001) naming something other than the country itself; and an ISO 4217 alphabetic code.
    """
    if row["rank"] == "DeprecatedRank" or not ALPHA_CODE.fullmatch(row["code"]):
        return False
    if row.get("part") is not None:
        return False
    if row.get("jurisdiction") not in (None, row["country"]):
        return False
    return row["end"] is None or date.fromisoformat(row["end"]) > today


def current_currencies(rows: list[Row], names: dict[str, str], today: date) -> list[Row]:
    """One entry per country, sorted by ID, each with its current currencies sorted by code.

    When several statements remain and exactly one has preferred rank, only that one is kept.
    """
    by_country: dict[str, dict[str, Row]] = {q: {} for q in names}
    preferred: dict[str, set[str]] = {q: set() for q in names}
    for row in rows:
        if row["country"] in by_country and is_current(row, today):
            by_country[row["country"]][row["code"]] = {"code": row["code"], "name": row["name"]}
            if row["rank"] == "PreferredRank":
                preferred[row["country"]].add(row["code"])
    entries = []
    for q, found in sorted(by_country.items()):
        if len(found) > 1 and len(preferred[q]) == 1:
            found = {code: found[code] for code in preferred[q]}
        entries.append({"wikidata": q, "name": names[q], "currencies": [found[c] for c in sorted(found)]})
    return entries


def fetch(query: str) -> list[Row]:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    data = urllib.parse.urlencode({"query": query}).encode()
    request = urllib.request.Request(
        SPARQL_URL, data=data, headers={"User-Agent": agent, "Accept": "application/sparql-results+json"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return parse_results(json.load(response))


def render(document: Row) -> str:
    head = {k: v for k, v in document.items() if k != "countries"}
    lines = ",\n".join("    " + json.dumps(c, ensure_ascii=False) for c in document["countries"])
    return json.dumps(head, indent=2, ensure_ascii=False)[:-2].rstrip() + ',\n  "countries": [\n' + lines + "\n  ]\n}\n"


def main(
    argv: list[str] | None = None,
    fetch: Callable[[str], list[Row]] = fetch,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--places", type=Path, default=DEFAULT_PLACES)
    args = parser.parse_args(argv)

    now = today or datetime.now(timezone.utc).date()
    names = countries(json.loads(args.places.read_text(encoding="utf-8")))
    query = build_query(list(names))
    entries = current_currencies(fetch(query), names, now)
    with_currency = sum(1 for e in entries if e["currencies"])
    if with_currency < MIN_SHARE_WITH_CURRENCY * len(entries):
        print(
            f"Only {with_currency} of {len(entries)} countries have a current currency, so nothing was written.",
            file=sys.stderr,
        )
        return 1
    document: Row = {
        "source": {
            "name": "Wikidata",
            "page": PAGE,
            "url": SPARQL_URL,
            "query": query,
            "downloaded": now.isoformat(),
            "licence": "CC0",
        },
        "countries": entries,
    }
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(render(document), encoding="utf-8")
    temporary.replace(args.output)
    several = [e["name"] for e in entries if len(e["currencies"]) > 1]
    none = [e["name"] for e in entries if not e["currencies"]]
    print(f"Wrote {args.output}: {len(entries)} countries, {with_currency} with a current currency.")
    print(f"Several currencies ({len(several)}): {', '.join(several)}")
    print(f"No current currency ({len(none)}): {', '.join(none)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
