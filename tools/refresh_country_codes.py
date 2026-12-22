"""Make backend/src/app/data/country_codes.json from Wikidata: each country's ISO 3166-1 alpha-2 code.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_country_codes.py

Standard library only. Needs the network, so it is never part of `make check`.

Countries: every `country` entry in backend/src/app/data/places.json, by Wikidata ID. No code is typed.

Codes: Wikidata's P297 (CC0, https://www.wikidata.org/wiki/Property:P297), read on Wikidata's own query
service (QLever), with these rules:

1. A statement is not deprecated, has no end time (P582) on or before today, and is two capital letters.
2. Among a country's statements a preferred one outranks a normal one; then exactly one code must remain.
3. A country left with none takes the one code of the parts it contains (P150) that share its capital (P36):
   the list's "Denmark" is the Kingdom of Denmark, whose own DK statement is deprecated, and Denmark (Q35)
   inside it has DK.

Places with their own code: every other entry of places.json whose code is not its country's, keyed
by its ID (Hong Kong is HK although listed under China).

4. Its own current P297 code (rules 1 and 2), if it has an ISO 3166-1 numeric code (P299): the
   reserved codes of Sark (CQ), Diego Garcia (DG) and Clipperton (CP) have none.
5. Else the one code of the territories it lies in (P131, at any depth): San Juan and the listed
   "Puerto Rico" island have no code and lie in Puerto Rico (PR). A territory is an item with a
   current code and an ISO 3166-1 numeric code (P299, which the reserved codes such as AC lack),
   not dissolved (P576), that is not a listed country and whose code is no listed country's. A
   place in two territories with different codes gets none.

6. Last, the reviewed exceptions in tools/data/country-code-overrides.json, hand-kept, each with its
   source: a code Wikidata states only on a wider item (Svalbard is SJ), or null for a place that
   takes its country's code (El Marsa: disputed status, waits for #287).

XK (Kosovo) is a user-assigned code that Wikidata records, not an official ISO 3166-1 one.

A country with no code is listed in `without`, and Layover then has no code for it (never a guess). A
refresh in which fewer than 90% of the countries have a code, or in which no place lies in a
territory, is refused (a broken query).

File shape: `source` (name, page, url, query, located_query, downloaded, licence), `codes` (country
ID to code), `own` (entry ID to code, where it differs from the country's), `without`
(`wikidata`, `name`).

User-Agent: a generic one is enough. To send your own, set WIKIDATA_USER_AGENT before a refresh
(docs/references/data-sources.md).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

SPARQL_URL = "https://query-next.wikidata.org/sparql"
PAGE = "https://www.wikidata.org/wiki/Property:P297"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "backend" / "src" / "app" / "data" / "country_codes.json"
DEFAULT_PLACES = ROOT / "backend" / "src" / "app" / "data" / "places.json"
DEFAULT_OVERRIDES = ROOT / "tools" / "data" / "country-code-overrides.json"
DEFAULT_USER_AGENT = "layover-data-refresh/1.0"
TIMEOUT_SECONDS = 120
MIN_SHARE_WITH_CODE = 0.9
ALPHA2 = re.compile(r"^[A-Z]{2}$")

Row = dict[str, Any]

PREFIXES = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
PREFIX wikibase: <http://wikiba.se/ontology#>
"""
# Every item's code statements, and those of a listed country's parts that share its capital.
QUERY_TEMPLATE = (
    PREFIXES
    + """SELECT ?item ?code ?rank ?end ?part ?numeric ?dissolved WHERE {
  {
    ?item p:P297 ?st .
  } UNION {
    VALUES ?item { %s }
    ?item wdt:P150 ?part . ?item wdt:P36 ?capital . ?part wdt:P36 ?capital . ?part p:P297 ?st .
  }
  ?st ps:P297 ?code . ?st wikibase:rank ?rank .
  OPTIONAL { ?st pq:P582 ?end }
  OPTIONAL { ?item wdt:P299 ?numeric }
  OPTIONAL { ?item wdt:P576 ?dissolved }
}
ORDER BY ?item ?code"""
)
LOCATED_TEMPLATE = (
    PREFIXES
    + """SELECT DISTINCT ?item ?territory WHERE {
  VALUES ?territory { %s }
  %s?item wdt:P131+ ?territory .
}
ORDER BY ?item ?territory"""
)


def countries(places_doc: Row) -> dict[str, str]:
    """Wikidata ID to name for every country entry of places.json."""
    return {
        entry[0]: entry[1]
        for entries in places_doc["places"].values()
        for entry in entries
        if entry[2] == "country"
    }


def _values(qids: list[str]) -> str:
    return " ".join(f"wd:{q}" for q in sorted(qids))


def build_query(qids: list[str]) -> str:
    return QUERY_TEMPLATE % _values(qids)


def build_located_query(territory_ids: list[str], item_ids: list[str] | None = None) -> str:
    """Which items lie in each territory; `item_ids` narrows it (the recording asks about a few)."""
    only = f"VALUES ?item {{ {_values(item_ids)} }}\n  " if item_ids else ""
    return LOCATED_TEMPLATE % (_values(territory_ids), only)


def _tail(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def parse_results(payload: Row) -> list[Row]:
    return [
        {
            "item": _tail(b["item"]["value"]),
            "code": b["code"]["value"],
            "rank": _tail(b["rank"]["value"]).rsplit("#", 1)[-1],
            "end": b["end"]["value"][:10] if "end" in b else None,
            "part": _tail(b["part"]["value"]) if "part" in b else None,
            "numeric": b["numeric"]["value"] if "numeric" in b else None,
            "dissolved": b["dissolved"]["value"][:10] if "dissolved" in b else None,
        }
        for b in payload["results"]["bindings"]
    ]


def parse_located(payload: Row) -> dict[str, set[str]]:
    """Item ID to the territories it lies in."""
    found: dict[str, set[str]] = {}
    for b in payload["results"]["bindings"]:
        found.setdefault(_tail(b["item"]["value"]), set()).add(_tail(b["territory"]["value"]))
    return found


def _one_code(rows: list[Row], today: date) -> str | None:
    """Rules 1 and 2."""
    live = [
        r
        for r in rows
        if r["rank"] != "DeprecatedRank"
        and ALPHA2.fullmatch(r["code"])
        and (r["end"] is None or date.fromisoformat(r["end"]) > today)
    ]
    best = [r for r in live if r["rank"] == "PreferredRank"] or live
    codes = {r["code"] for r in best}
    return codes.pop() if len(codes) == 1 else None


def resolve(rows: list[Row], qids: list[str], today: date) -> dict[str, str]:
    """Wikidata ID to code, for the countries that have one (rules 1 to 3)."""
    found: dict[str, str] = {}
    for qid in sorted(qids):
        mine = [r for r in rows if r["item"] == qid]
        code = _one_code([r for r in mine if r["part"] is None], today)
        code = code or _one_code([r for r in mine if r["part"] is not None], today)
        if code:
            found[qid] = code
    return found


def _rows_by_item(rows: list[Row]) -> dict[str, list[Row]]:
    found: dict[str, list[Row]] = {}
    for row in rows:
        if row["part"] is None:
            found.setdefault(row["item"], []).append(row)
    return found


def territories(rows: list[Row], country_ids: list[str], today: date) -> dict[str, str]:
    """Item ID to code, for the territories a place may take its code from (rule 5)."""
    by_item = _rows_by_item(rows)
    taken = set(resolve(rows, country_ids, today).values())
    found: dict[str, str] = {}
    for qid, mine in sorted(by_item.items()):
        if qid in country_ids or any(r["dissolved"] for r in mine):
            continue
        code = _one_code([r for r in mine if r["numeric"]], today)
        if code and code not in taken:
            found[qid] = code
    return found


def own_codes(
    rows: list[Row],
    places_doc: Row,
    codes: dict[str, str],
    located: dict[str, set[str]],
    today: date,
    overrides: list[Row] | None = None,
) -> dict[str, str]:
    """Entry ID to code, for the places whose code is not their country's (rules 4 to 6)."""
    reviewed = {o["wikidata"]: o["code"] for o in overrides or []}
    by_item = _rows_by_item(rows)
    lies_in = territories(rows, list(countries(places_doc)), today)
    found: dict[str, str] = {}
    for entries in places_doc["places"].values():
        country_code = next((codes.get(e[0]) for e in entries if e[2] == "country"), None)
        for entry in entries:
            qid, kind = entry[0], entry[2]
            if kind == "country":
                continue
            code = _one_code([r for r in by_item.get(qid, []) if r["numeric"]], today)
            if code is None:
                around = {lies_in[t] for t in located.get(qid, ()) if t in lies_in}
                code = around.pop() if len(around) == 1 else None
            if qid in reviewed:
                code = reviewed[qid]
            if code and code != country_code:
                found[qid] = code
    return dict(sorted(found.items()))


def fetch(query: str) -> Row:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    data = urllib.parse.urlencode({"query": query}).encode()
    request = urllib.request.Request(
        SPARQL_URL, data=data, headers={"User-Agent": agent, "Accept": "application/sparql-results+json"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return json.load(response)


def render(document: Row) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def main(
    argv: list[str] | None = None,
    fetch: Callable[[str], Row] = fetch,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--places", type=Path, default=DEFAULT_PLACES)
    parser.add_argument("--overrides", type=Path, default=DEFAULT_OVERRIDES)
    args = parser.parse_args(argv)

    now = today or datetime.now(timezone.utc).date()
    places_doc = json.loads(args.places.read_text(encoding="utf-8"))
    names = countries(places_doc)
    query = build_query(list(names))
    rows = parse_results(fetch(query))
    codes = resolve(rows, list(names), now)
    if len(codes) < MIN_SHARE_WITH_CODE * len(names):
        print(f"Only {len(codes)} of {len(names)} countries have a code, so nothing was written.", file=sys.stderr)
        return 1
    located_query = build_located_query(list(territories(rows, list(names), now)))
    located = parse_located(fetch(located_query))
    if not located:
        print("No place lies in any territory, so nothing was written.", file=sys.stderr)
        return 1
    overrides = json.loads(args.overrides.read_text(encoding="utf-8"))["overrides"]
    own = own_codes(rows, places_doc, codes, located, now, overrides)
    without = [{"wikidata": q, "name": names[q]} for q in sorted(names) if q not in codes]
    document: Row = {
        "source": {
            "name": "Wikidata",
            "page": PAGE,
            "url": SPARQL_URL,
            "query": query,
            "located_query": located_query,
            "downloaded": now.isoformat(),
            "licence": "CC0",
        },
        "codes": codes,
        "own": own,
        "without": without,
    }
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(render(document), encoding="utf-8")
    temporary.replace(args.output)
    print(f"Wrote {args.output}: {len(codes)} of {len(names)} countries have a code, {len(own)} places their own.")
    print(f"Without one ({len(without)}): {', '.join(c['name'] for c in without)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
