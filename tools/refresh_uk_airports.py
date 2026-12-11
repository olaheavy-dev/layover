"""Make backend/src/app/data/uk_airports.json from OurAirports and Wikidata.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_uk_airports.py

Standard library only. Needs the network, so it is never part of `make check`.

Airports: OurAirports' `airports.csv` (public domain), from its GitHub mirror (ourairports.com
itself fails some sandboxes' certificate check). Data dictionary:
https://ourairports.com/help/data-dictionary.html. A row is kept when `iso_country` is GB,
`scheduled_service` is "yes", `iata_code` is not empty and `type` is not "closed". Each airport
keeps OurAirports' own `name`, `municipality` and `type`.

Positions: each airport also has `lat` and `lon`, OurAirports' `latitude_deg` and `longitude_deg`
(WGS84 decimal degrees) rounded to 4 places (tools/position.py). A row with no valid position (empty,
not a number, out of range, or 0, 0) keeps its airport and has no `lat` or `lon`. OurAirports gives "no
guarantee of accuracy" (https://ourairports.com/data/); the map's arc is a symbol, not the flight path.

Not-UK list (`elsewhere`): the same rows for every other country, as `{iata, municipality,
country, lat, lon}` only. The departure lookup uses it to say "that is not a UK airport" instead of
"I don't know that place".

City groups: Wikidata's "place served by transport hub" (P931), read from the Wikidata Query
Service. The query takes the items whose IATA code (P238) is one of the listed airports' codes and
that are in the UK (P17 = Q145), with their P931 places and the places' English labels. A group is
a place that two or more listed airports serve. Its label is Wikidata's own English label; the
tool never types a group. Its `value` is "any-" plus the label as a slug.

Shared codes: a few codes (CAL, CWL, NQY) belong to two Wikidata items, because an RAF station or
heliport shares the airport's code. When a code has several items, the tool keeps the one that is
an instance of airport (P31, then P279 any number of times, to Q1248784). A code with one item
uses it whatever its type. A code that still has no single airport item stops the tool.

Owner gate: the groups are a product decision (register, 30 Nov 2026). When the file already
exists and the groups found differ from the groups in it (a new group, a lost group, or a group
with other airports), the tool names the difference, exits with status 1 and writes nothing. Only
the owner's decision allows `--accept-group-change`.

File shape: `source` (names both sources), `airports_source` and `city_groups_source` (name, page,
url, downloaded, licence; the second also holds the SPARQL `query`), `airports`, `city_groups`,
`elsewhere`. There are no top-level `page`, `downloaded` or `licence`: each source has its own.

User-Agent: Wikimedia's policy asks for a User-Agent that names the client and gives a contact.
Set WIKIDATA_USER_AGENT to one with your contact details before a refresh; the default names no
person or project and is held to the lower rate limit (docs/references/data-sources.md).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from position import round_position  # noqa: E402

CSV_URL = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"
SPARQL_URL = "https://query.wikidata.org/sparql"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "backend" / "src" / "app" / "data" / "uk_airports.json"
# Generic on purpose: it names no person and no project.
DEFAULT_USER_AGENT = "uk-airports-refresh/1.0 (python-urllib)"
TIMEOUT_SECONDS = 120

Row = dict[str, Any]


def _rows(csv_text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(csv_text)))


def _has_service(row: dict[str, str]) -> bool:
    return row["scheduled_service"] == "yes" and bool(row["iata_code"]) and row["type"] != "closed"


def _position(row: dict[str, str]) -> Row:
    """`{"lat", "lon"}` for a row with a valid position, else nothing."""
    found = round_position(row.get("latitude_deg"), row.get("longitude_deg"))
    return {} if found is None else {"lat": found[0], "lon": found[1]}


def uk_airports(csv_text: str) -> list[Row]:
    """The UK airports with scheduled service and an IATA code, sorted by code."""
    found = [
        {"iata": r["iata_code"], "name": r["name"], "municipality": r["municipality"], "type": r["type"], **_position(r)}
        for r in _rows(csv_text)
        if r["iso_country"] == "GB" and _has_service(r)
    ]
    return sorted(found, key=lambda a: a["iata"])


def elsewhere(csv_text: str) -> list[Row]:
    """Airports outside the UK with scheduled service and a code: code, municipality and country only."""
    found: dict[str, Row] = {}
    for r in _rows(csv_text):
        if r["iso_country"] != "GB" and _has_service(r):
            found.setdefault(
                r["iata_code"],
                {
                    "iata": r["iata_code"],
                    "municipality": r["municipality"],
                    "country": r["iso_country"],
                    **_position(r),
                },
            )
    return [found[code] for code in sorted(found)]


def build_query(codes: list[str]) -> str:
    """The SPARQL text: UK items with these IATA codes, whether each is an airport, and the places served."""
    values = " ".join(f'"{code}"' for code in sorted(codes))
    return (
        "SELECT ?code ?item ?isAirport ?place ?placeLabel WHERE {\n"
        f"  VALUES ?code {{ {values} }}\n"
        "  ?item wdt:P238 ?code ; wdt:P17 wd:Q145 .\n"
        "  BIND(EXISTS { ?item wdt:P31/wdt:P279* wd:Q1248784 } AS ?isAirport)\n"
        "  OPTIONAL { ?item wdt:P931 ?place . ?place rdfs:label ?placeLabel . FILTER(LANG(?placeLabel) = \"en\") }\n"
        "}\n"
        "ORDER BY ?code ?item ?place"
    )


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def parse_results(payload: dict[str, Any]) -> list[Row]:
    """Wikidata's JSON result into plain rows."""
    rows: list[Row] = []
    for b in payload["results"]["bindings"]:
        rows.append(
            {
                "code": b["code"]["value"],
                "item": _qid(b["item"]["value"]),
                "is_airport": b["isAirport"]["value"] == "true",
                "place": _qid(b["place"]["value"]) if "place" in b else None,
                "place_label": b["placeLabel"]["value"] if "placeLabel" in b else None,
            }
        )
    return rows


def pick_items(rows: list[Row]) -> dict[str, str]:
    """One Wikidata item per IATA code: the only item, or else the one item that is an airport."""
    by_code: dict[str, dict[str, bool]] = {}
    for row in rows:
        by_code.setdefault(row["code"], {})[row["item"]] = row["is_airport"]
    chosen: dict[str, str] = {}
    for code, items in sorted(by_code.items()):
        if len(items) == 1:
            chosen[code] = next(iter(items))
            continue
        airports = [item for item, is_airport in items.items() if is_airport]
        if len(airports) != 1:
            raise ValueError(f"code {code} has {len(items)} Wikidata items and {len(airports)} are airports")
        chosen[code] = airports[0]
    return chosen


def slug(label: str) -> str:
    """Lower case, letters and digits, one hyphen between words."""
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def form_groups(rows: list[Row], items: dict[str, str], listed: set[str]) -> list[Row]:
    """The places that two or more listed airports serve, sorted by label."""
    places: dict[str, dict[str, Any]] = {}
    for row in rows:
        code = row["code"]
        if code not in listed or items.get(code) != row["item"] or row["place"] is None:
            continue
        place = places.setdefault(row["place"], {"label": row["place_label"], "codes": set()})
        place["codes"].add(code)
    groups = [
        {"label": p["label"], "wikidata": qid, "value": "any-" + slug(p["label"]), "codes": sorted(p["codes"])}
        for qid, p in places.items()
        if len(p["codes"]) >= 2
    ]
    return sorted(groups, key=lambda g: (g["label"], g["wikidata"]))


def group_change(old: list[Row] | None, new: list[Row]) -> str | None:
    """Words that name how the groups differ, or None when they are the same (or there are no old ones)."""
    if old is None:
        return None
    before = {g["wikidata"]: g for g in old}
    after = {g["wikidata"]: g for g in new}
    lines = []
    for qid in sorted(after.keys() - before.keys()):
        lines.append(f"new group {after[qid]['label']} ({qid}): {', '.join(after[qid]['codes'])}")
    for qid in sorted(before.keys() - after.keys()):
        lines.append(f"lost group {before[qid]['label']} ({qid}): {', '.join(before[qid]['codes'])}")
    for qid in sorted(before.keys() & after.keys()):
        if before[qid]["codes"] != after[qid]["codes"] or before[qid]["label"] != after[qid]["label"]:
            lines.append(
                f"changed group {after[qid]['label']} ({qid}): "
                f"{', '.join(before[qid]['codes'])} became {', '.join(after[qid]['codes'])}"
            )
    return "\n".join(lines) if lines else None


def fetch_csv() -> str:
    with urllib.request.urlopen(CSV_URL, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return str(response.read().decode("utf-8"))


def fetch_rows(codes: list[str]) -> tuple[list[Row], str]:
    """Run the query on the Wikidata Query Service; returns the rows and the query text."""
    query = build_query(codes)
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    url = SPARQL_URL + "?" + urllib.parse.urlencode({"query": query})
    request = urllib.request.Request(
        url, headers={"User-Agent": agent, "Accept": "application/sparql-results+json"}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
                return parse_results(json.load(response)), query
        except urllib.error.HTTPError as error:
            # The service allows about one request a minute for a generic agent: wait, then try again.
            if error.code != 429 or attempt == 2:
                raise
            time.sleep(65)
    raise AssertionError("unreachable")


def _line_list(rows: list[Row]) -> str:
    """A JSON list with one entry per line, so a refresh shows as a small diff."""
    if not rows:
        return "[]"
    return "[\n" + ",\n".join("    " + json.dumps(row, ensure_ascii=False) for row in rows) + "\n  ]"


def render(document: Row) -> str:
    head = {k: v for k, v in document.items() if k not in ("airports", "city_groups", "elsewhere")}
    parts = [json.dumps(head, indent=2, ensure_ascii=False)[:-2].rstrip()]
    for key in ("airports", "city_groups", "elsewhere"):
        parts.append(f'  "{key}": {_line_list(document[key])}')
    return ",\n".join(parts) + "\n}\n"


def main(
    argv: list[str] | None = None,
    fetch_csv: Callable[[], str] = fetch_csv,
    fetch_rows: Callable[[list[str]], tuple[list[Row], str]] = fetch_rows,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--accept-group-change",
        action="store_true",
        help="write even when the city groups differ from the file (the owner's decision)",
    )
    args = parser.parse_args(argv)

    old: list[Row] | None = None
    if args.output.exists():
        old = json.loads(args.output.read_text(encoding="utf-8")).get("city_groups")

    today = datetime.now(timezone.utc).date().isoformat()
    csv_text = fetch_csv()
    airports = uk_airports(csv_text)
    codes = [a["iata"] for a in airports]
    rows, query = fetch_rows(codes)
    groups = form_groups(rows, pick_items(rows), set(codes))

    change = group_change(old, groups)
    if change and not args.accept_group_change:
        print("The city groups differ from the file, so nothing was written:", file=sys.stderr)
        print(change, file=sys.stderr)
        print("Ask the owner, then run again with --accept-group-change.", file=sys.stderr)
        return 1

    document: Row = {
        "source": "OurAirports (airports) and Wikidata (city groups)",
        "airports_source": {
            "name": "OurAirports",
            "page": "https://ourairports.com/data/",
            "url": CSV_URL,
            "downloaded": today,
            "licence": "Public domain",
        },
        "city_groups_source": {
            "name": "Wikidata",
            "page": "https://www.wikidata.org/wiki/Property:P931",
            "url": SPARQL_URL,
            "query": query,
            "downloaded": today,
            "licence": "CC0",
        },
        "airports": airports,
        "city_groups": groups,
        "elsewhere": elsewhere(csv_text),
    }
    args.output.write_text(render(document), encoding="utf-8")
    print(f"Wrote {args.output}: {len(airports)} airports, {len(groups)} groups, {len(document['elsewhere'])} elsewhere.")
    for group in groups:
        print(f"  {group['label']} ({group['value']}): {', '.join(group['codes'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
