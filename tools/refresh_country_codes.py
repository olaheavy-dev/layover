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

A country with no code is listed in `without`, and Layover then has no code for it (never a guess). A
refresh in which fewer than 90% of the countries have a code is refused (a broken query).

File shape: `source` (name, page, url, query, downloaded, licence), `codes` (Wikidata ID to code),
`without` (`wikidata`, `name`).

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
DEFAULT_USER_AGENT = "layover-data-refresh/1.0"
TIMEOUT_SECONDS = 120
MIN_SHARE_WITH_CODE = 0.9
ALPHA2 = re.compile(r"^[A-Z]{2}$")

Row = dict[str, Any]

QUERY_TEMPLATE = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
PREFIX wikibase: <http://wikiba.se/ontology#>
SELECT ?country ?code ?rank ?end ?part WHERE {
  VALUES ?country { %s }
  {
    ?country p:P297 ?st .
  } UNION {
    ?country wdt:P150 ?part . ?country wdt:P36 ?capital . ?part wdt:P36 ?capital . ?part p:P297 ?st .
  }
  ?st ps:P297 ?code . ?st wikibase:rank ?rank .
  OPTIONAL { ?st pq:P582 ?end }
}
ORDER BY ?country ?code"""


def countries(places_doc: Row) -> dict[str, str]:
    """Wikidata ID to name for every country entry of places.json."""
    return {
        entry[0]: entry[1]
        for entries in places_doc["places"].values()
        for entry in entries
        if entry[2] == "country"
    }


def build_query(qids: list[str]) -> str:
    return QUERY_TEMPLATE % " ".join(f"wd:{q}" for q in sorted(qids))


def _tail(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def parse_results(payload: Row) -> list[Row]:
    return [
        {
            "country": _tail(b["country"]["value"]),
            "code": b["code"]["value"],
            "rank": _tail(b["rank"]["value"]).rsplit("#", 1)[-1],
            "end": b["end"]["value"][:10] if "end" in b else None,
            "part": _tail(b["part"]["value"]) if "part" in b else None,
        }
        for b in payload["results"]["bindings"]
    ]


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
        mine = [r for r in rows if r["country"] == qid]
        code = _one_code([r for r in mine if r["part"] is None], today)
        code = code or _one_code([r for r in mine if r["part"] is not None], today)
        if code:
            found[qid] = code
    return found


def fetch(query: str) -> list[Row]:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    data = urllib.parse.urlencode({"query": query}).encode()
    request = urllib.request.Request(
        SPARQL_URL, data=data, headers={"User-Agent": agent, "Accept": "application/sparql-results+json"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return parse_results(json.load(response))


def render(document: Row) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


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
    codes = resolve(fetch(query), list(names), now)
    if len(codes) < MIN_SHARE_WITH_CODE * len(names):
        print(f"Only {len(codes)} of {len(names)} countries have a code, so nothing was written.", file=sys.stderr)
        return 1
    without = [{"wikidata": q, "name": names[q]} for q in sorted(names) if q not in codes]
    document: Row = {
        "source": {
            "name": "Wikidata",
            "page": PAGE,
            "url": SPARQL_URL,
            "query": query,
            "downloaded": now.isoformat(),
            "licence": "CC0",
        },
        "codes": codes,
        "without": without,
    }
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(render(document), encoding="utf-8")
    temporary.replace(args.output)
    print(f"Wrote {args.output}: {len(codes)} of {len(names)} countries have a code.")
    print(f"Without one ({len(without)}): {', '.join(c['name'] for c in without)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
