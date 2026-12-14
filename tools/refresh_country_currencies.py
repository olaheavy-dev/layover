"""Make backend/src/app/data/country_currencies.json from Wikidata: the currency each country uses.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_country_currencies.py

Standard library only. Needs the network, so it is never part of `make check`.

Countries: every `country` entry in backend/src/app/data/places.json (the fixed place list, itself made from
Wikidata by tools/refresh_places.py), by Wikidata ID, including the United Kingdom (Q145), like any other country. If the list has no Q145 country entry, the tool stops and
writes nothing: GBP is the traveller's home currency, so such a list is broken. The tool never types a country or a currency.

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
6. Ended codes (#249): the code is a statement too (P498 with its own rank and end time). A code whose
   statement is deprecated, or ended on or before today, is dropped (Poland's PLZ, ended 1997). Applied with
   rule 4, before rule 5, to every statement, including those rules 7 and 8 read. Among one currency's code
   statements, a preferred one outranks a normal one (Wikidata's best rank; Turkey's TRL and TRY).
7. One currency in every part (#249): a country left with no whole-country statement after rules 1 to 6 is
   looked at again, keeping its current statements that carry P518 or P1001. If every one names the same single
   code, that code is used (Denmark DKK, Taiwan TWD). Wherever the traveller goes in that country, Wikidata gives
   the same currency.
8. The capital link (#249, guarded; owner: "Add a fragile extra rule", 13 Dec 2026): a country still empty after
   rule 7 keeps the one part statement whose part (P518) is "said to be the same as" (P460) an item with the
   same capital (P36) as the country (the Netherlands: European Netherlands is the same as the constituent
   country Netherlands, and both have Amsterdam). It applies only when exactly one part qualifies, and the
   countries it fills are written to `source.capital_link` in the file, which a test checks, so a later
   Wikidata edit fails loudly instead of picking a wrong currency quietly.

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

# The traveller's home country: its currency (GBP) must come from the place list like any other.
UNITED_KINGDOM_ID = "Q145"

Row = dict[str, Any]

QUERY_TEMPLATE = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?country ?currency ?code ?codeRank ?codeEnd ?label ?end ?rank ?part ?jurisdiction ?capital ?same ?sameCapital WHERE {
  VALUES ?country { %s }
  ?country p:P38 ?st . ?st ps:P38 ?currency . ?st wikibase:rank ?rank .
  OPTIONAL { ?st pq:P582 ?end }
  OPTIONAL { ?st pq:P518 ?part . OPTIONAL { ?part wdt:P460 ?same . OPTIONAL { ?same wdt:P36 ?sameCapital } } }
  OPTIONAL { ?st pq:P1001 ?jurisdiction }
  ?currency p:P498 ?cst . ?cst ps:P498 ?code . ?cst wikibase:rank ?codeRank .
  OPTIONAL { ?cst pq:P582 ?codeEnd }
  OPTIONAL { ?country wdt:P36 ?capital }
  ?currency rdfs:label ?label . FILTER(LANG(?label) = "en")
}
ORDER BY ?country ?currency"""


def countries(places_doc: Row) -> dict[str, str]:
    """Wikidata ID to name for every country entry of places.json."""
    found: dict[str, str] = {}
    for name, entries in places_doc["places"].items():
        for entry in entries:
            if entry[2] == "country":
                found[entry[0]] = entry[1]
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
                "code_rank": _tail(b["codeRank"]["value"]).rsplit("#", 1)[-1],
                "code_end": b["codeEnd"]["value"][:10] if "codeEnd" in b else None,
                "name": b["label"]["value"],
                "end": b["end"]["value"][:10] if "end" in b else None,
                "rank": _tail(b["rank"]["value"]).rsplit("#", 1)[-1],
                "part": _tail(b["part"]["value"]) if "part" in b else None,
                "jurisdiction": _tail(b["jurisdiction"]["value"]) if "jurisdiction" in b else None,
                "capital": _tail(b["capital"]["value"]) if "capital" in b else None,
                "same": _tail(b["same"]["value"]) if "same" in b else None,
                "same_capital": _tail(b["sameCapital"]["value"]) if "sameCapital" in b else None,
            }
        )
    return rows


def is_usable(row: Row, today: date) -> bool:
    """A statement that is live (rules 1, 2, 4 and 6): not deprecated, not ended, an alphabetic code that is current."""
    if row["rank"] == "DeprecatedRank" or row.get("code_rank") == "DeprecatedRank":
        return False
    if not ALPHA_CODE.fullmatch(row["code"]):
        return False
    code_end = row.get("code_end")
    if code_end is not None and date.fromisoformat(code_end) <= today:
        return False
    return row["end"] is None or date.fromisoformat(row["end"]) > today


def is_current(row: Row, today: date) -> bool:
    """A statement Layover may use for the whole country.

    Not deprecated; no end time on or before today; no "applies to part" (P518); no "applies to
    jurisdiction" (P1001) naming something other than the country itself; an ISO 4217 alphabetic code whose
    own statement is not deprecated or ended (rule 6).
    """
    if not is_usable(row, today):
        return False
    if row.get("part") is not None:
        return False
    return row.get("jurisdiction") in (None, row["country"])


def _entry(row: Row) -> Row:
    return {"code": row["code"], "name": row["name"]}


def _whole_country(country_rows: list[Row], today: date) -> dict[str, Row]:
    """Rules 1 to 6, then rule 5: the whole-country currencies by code."""
    found: dict[str, Row] = {}
    preferred: set[str] = set()
    for row in country_rows:
        if is_current(row, today):
            found[row["code"]] = _entry(row)
            if row["rank"] == "PreferredRank":
                preferred.add(row["code"])
    if len(found) > 1 and len(preferred) == 1:
        found = {code: found[code] for code in preferred}
    return found


def _every_part(country_rows: list[Row], today: date) -> dict[str, Row]:
    """Rule 7: the codes of the live statements that carry a part or a jurisdiction; used if there is one."""
    found = {
        row["code"]: _entry(row)
        for row in country_rows
        if is_usable(row, today) and (row.get("part") is not None or row.get("jurisdiction") is not None)
    }
    return found if len(found) == 1 else {}


def _capital_link(country_rows: list[Row], today: date) -> dict[str, Row]:
    """Rule 8: the one live part statement whose part is "same as" an item with the country's capital."""
    capitals = {row["capital"] for row in country_rows if row.get("capital")}
    parts: dict[str, dict[str, Row]] = {}
    for row in country_rows:
        if not is_usable(row, today) or row.get("part") is None:
            continue
        if row.get("same_capital") is not None and row["same_capital"] in capitals:
            parts.setdefault(row["part"], {})[row["code"]] = _entry(row)
    if len(parts) != 1:
        return {}
    (codes_for_part,) = parts.values()
    return codes_for_part if len(codes_for_part) == 1 else {}


def keep_best_codes(rows: list[Row]) -> list[Row]:
    """Wikidata's best-rank rule for a currency's codes: a preferred code statement outranks a normal one.

    The old query read the code through the truthy property (wdt:P498), which does this. Turkey's lira has
    TRL (normal) and TRY (preferred), and only TRY is the code in use.
    """
    preferred = {r["currency"] for r in rows if r.get("code_rank") == "PreferredRank"}
    return [r for r in rows if not (r["currency"] in preferred and r.get("code_rank") == "NormalRank")]


def resolve(rows: list[Row], names: dict[str, str], today: date) -> tuple[list[Row], list[str]]:
    """The entries (one per country, sorted by ID, currencies sorted by code), and the IDs rule 8 filled."""
    by_country: dict[str, list[Row]] = {q: [] for q in names}
    for row in keep_best_codes(rows):
        if row["country"] in by_country:
            by_country[row["country"]].append(row)
    entries: list[Row] = []
    by_capital_link: list[str] = []
    for q, country_rows in sorted(by_country.items()):
        found = _whole_country(country_rows, today)
        if not found:
            found = _every_part(country_rows, today)
        if not found:
            found = _capital_link(country_rows, today)
            if found:
                by_capital_link.append(q)
        entries.append({"wikidata": q, "name": names[q], "currencies": [found[c] for c in sorted(found)]})
    return entries, by_capital_link


def current_currencies(rows: list[Row], names: dict[str, str], today: date) -> list[Row]:
    """One entry per country, sorted by ID, each with its current currencies sorted by code (rules 1 to 8)."""
    return resolve(rows, names, today)[0]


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
    if UNITED_KINGDOM_ID not in names:
        print(
            f"{args.places} has no country entry for the United Kingdom ({UNITED_KINGDOM_ID}), so nothing was written.",
            file=sys.stderr,
        )
        return 1
    query = build_query(list(names))
    entries, by_capital_link = resolve(fetch(query), names, now)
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
            "capital_link": by_capital_link,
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
    print(f"Filled by the capital link, rule 8 ({len(by_capital_link)}): {', '.join(by_capital_link)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
