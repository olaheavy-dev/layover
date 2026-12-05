"""Make backend/src/app/data/places.json from Wikidata: the fixed list of real places for web search.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_places.py

Standard library only. Needs the network, so it is never part of `make check`.

What goes in the list: every sovereign state (Q3624078); each state's first-level regions
("contains the administrative territorial entity", P150); and every city, town, other human
settlement (Q486972 and its subclasses) and island (Q23442) with a population (P1082) of 15,000
or more. Each entry has Wikidata's English label as its name, the English aliases (skos:altLabel),
and the English label of its country. Nothing in the United Kingdom (Q145) is kept, regions
included. The tool never types a place: the list is only what Wikidata returns.

Service: query-next.wikidata.org is Wikidata's own query service built on QLever, with the same CC0
Wikidata data. Wikidata lists it at https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service. The old
endpoint (query.wikidata.org) stays available until June 2027, according to that page, but it stops any
query after 60 seconds and timed out on large countries; this one answered Germany's full settlements
query in 1.5 seconds. QLever needs explicit PREFIX lines, which the old service added by itself. A
generic User-Agent is enough here. The population bands and the splitting below stay, as a guard
against time-outs.

Why: a web search query is built from a place on this list, never from the traveller's own words
(docs/superpowers/specs/2026-12-04-web-search-place-and-topic-design.md). Wikidata is CC0.

When a name appears twice in one country, the more populous item is kept. A name in two countries
(Valencia in Spain and Venezuela) keeps both. Four queries run, not one, because a query that takes too
long is stopped; the settlement and island queries also run for groups
of countries (a `VALUES ?country` line added when the query is sent), halving a group the service
stops.

User-Agent: a generic one is enough. To send your own (a name and contact details), set
WIKIDATA_USER_AGENT before a refresh (docs/references/data-sources.md).
"""

from __future__ import annotations

import argparse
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

SPARQL_URL = "https://query-next.wikidata.org/sparql"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "backend" / "src" / "app" / "data" / "places.json"
# Generic on purpose: it names no person and no project.
DEFAULT_USER_AGENT = "places-refresh/1.0 (python-urllib)"
TIMEOUT_SECONDS = 120
MIN_POPULATION = 15000
UK = "Q145"
COUNTRY_GROUP = 3
# A single large country can still pass the 60 second limit, so it is fetched in bands:
# (low, high) with the low end included and the high end excluded; None means no upper end.
POPULATION_BANDS: tuple[tuple[int, int | None], ...] = ((MIN_POPULATION, 30000), (30000, 100000), (100000, None))

Row = dict[str, Any]


class QueryTimeout(Exception):
    """The Query Service stopped a query that ran too long."""

_PREFIXES = (
    "PREFIX wd: <http://www.wikidata.org/entity/>\n"
    "PREFIX wdt: <http://www.wikidata.org/prop/direct/>\n"
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
    "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"
)
_HEAD = "SELECT ?item ?itemLabel ?country ?countryLabel ?population (GROUP_CONCAT(DISTINCT ?alias; separator=\"|\") AS ?aliases) WHERE {\n"
_TAIL = (
    '  ?item rdfs:label ?itemLabel . FILTER(LANG(?itemLabel) = "en")\n'
    '  ?country rdfs:label ?countryLabel . FILTER(LANG(?countryLabel) = "en")\n'
    '  OPTIONAL { ?item skos:altLabel ?alias . FILTER(LANG(?alias) = "en") }\n'
    "}\n"
    "GROUP BY ?item ?itemLabel ?country ?countryLabel ?population"
)
_SOVEREIGN = "?country wdt:P31 wd:Q3624078 . FILTER NOT EXISTS { ?country wdt:P576 [] }\n"
_POPULATION = f"  ?item wdt:P1082 ?pop . FILTER(?pop >= {MIN_POPULATION})\n"


def _population_query(kind_clause: str) -> str:
    return _PREFIXES + (
        "SELECT ?item ?itemLabel ?country ?countryLabel (MAX(?pop) AS ?population) "
        '(GROUP_CONCAT(DISTINCT ?alias; separator="|") AS ?aliases) WHERE {\n'
        f"  {kind_clause}\n"
        f"{_POPULATION}"
        f"  ?item wdt:P17 ?country . {_SOVEREIGN}"
        + _TAIL.replace("?countryLabel ?population", "?countryLabel")
    )


def build_queries() -> dict[str, str]:
    """The four SPARQL queries, by name."""
    countries = _PREFIXES + (
        "SELECT ?item ?itemLabel ?country ?countryLabel (GROUP_CONCAT(DISTINCT ?alias; separator=\"|\") AS ?aliases) WHERE {\n"
        "  ?item wdt:P31 wd:Q3624078 . FILTER NOT EXISTS { ?item wdt:P576 [] }\n"
        "  BIND(?item AS ?country)\n"
        + _TAIL.replace(" ?population", "")
    )
    regions = _PREFIXES + (
        "SELECT ?item ?itemLabel ?country ?countryLabel (GROUP_CONCAT(DISTINCT ?alias; separator=\"|\") AS ?aliases) WHERE {\n"
        f"  {_SOVEREIGN}"
        "  ?country wdt:P150 ?item . FILTER NOT EXISTS { ?item wdt:P576 [] }\n"
        + _TAIL.replace(" ?population", "")
    )
    return {
        "countries": countries,
        "regions": regions,
        "settlements": _population_query("?item wdt:P31/wdt:P279* wd:Q486972 ."),
        "islands": _population_query("?item wdt:P31/wdt:P279* wd:Q23442 ."),
    }


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


_KINDS = {"countries": "country", "regions": "region", "settlements": "place", "islands": "place"}


def parse_results(payloads: dict[str, dict[str, Any]]) -> list[Row]:
    """Wikidata's JSON results into the place list: no UK places, one entry per name and country."""
    best: dict[tuple[str, str], tuple[float, Row]] = {}
    for query_name, kind in _KINDS.items():
        for b in payloads.get(query_name, {"results": {"bindings": []}})["results"]["bindings"]:
            item = _qid(b["item"]["value"])
            name = b["itemLabel"]["value"]
            country_id = _qid(b["country"]["value"])
            country = b["countryLabel"]["value"]
            if country_id == UK or item == UK:
                continue
            if re.fullmatch(r"Q\d+", name) or re.fullmatch(r"Q\d+", country):
                continue  # no English label: Wikidata returns the bare Q-number
            raw = b["aliases"]["value"] if "aliases" in b else ""
            aliases = sorted({a for a in raw.split("|") if a and a != name})
            population = float(b["population"]["value"]) if "population" in b else 0.0
            row = {"id": item, "name": name, "aliases": aliases, "country": country, "kind": kind}
            key = (name, country)
            if key not in best or population > best[key][0]:
                best[key] = (population, row)
    return sorted((row for _, row in best.values()), key=lambda p: (p["name"], p["country"]))


def _fetch_one(query: str) -> dict[str, Any]:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    url = SPARQL_URL + "?" + urllib.parse.urlencode({"query": query})
    for attempt in range(6):
        # A new Request for every try: through a proxy, urllib changes the Request the first time it
        # is used, and a reused one then asks the proxy for port 80 (CONNECT host:80), which is refused.
        request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/sparql-results+json"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
                body = response.read()
            try:
                return dict(json.loads(body))
            except json.JSONDecodeError as error:
                # On a time-out the service answers HTTP 200 with part of the JSON, then Java error text.
                raise QueryTimeout("the Query Service stopped the query: its answer was cut off") from error
        except urllib.error.HTTPError as error:
            # 429: the service allows about one request a minute for a generic agent. 502 to 504: its
            # backend was busy. Wait, then try again; anything else is a real error.
            if error.code == 500:
                # The service answers HTTP 500 when a query passes its 60 second limit: do not retry here.
                raise QueryTimeout("the Query Service stopped the query: HTTP 500") from error
            if error.code not in (429, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(65 if error.code == 429 else 15)
        except urllib.error.URLError:
            # A network error (a dropped connection, a refused tunnel): wait and try again.
            if attempt == 5:
                raise
            time.sleep(20)
    raise AssertionError("unreachable")


def _country_ids(payload: dict[str, Any]) -> list[str]:
    return sorted({_qid(b["country"]["value"]) for b in payload["results"]["bindings"]} - {UK})


def _tries(sent: str, tries: int) -> list[Any]:
    """Run one query up to `tries` times, waiting between tries; the last error is raised."""
    for attempt in range(tries):
        try:
            return list(_fetch_one(sent)["results"]["bindings"])
        except (QueryTimeout, urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(20)
    raise AssertionError("unreachable")


def _band_query(sent: str, low: int, high: int | None) -> str:
    """The query with its population filter narrowed to one band."""
    old = f"FILTER(?pop >= {MIN_POPULATION})"
    condition = f"?pop >= {low}" if high is None else f"?pop >= {low} && ?pop < {high}"
    return sent.replace(old, f"FILTER({condition})")


def _run_in_bands(sent: str, country: str) -> list[Any]:
    """Fetch one country in population bands. A row may match two bands; parse_results keeps one."""
    if f"FILTER(?pop >= {MIN_POPULATION})" not in sent:
        raise QueryTimeout(f"{country} still timed out when asked alone, after 3 tries")
    rows: list[Any] = []
    for low, high in POPULATION_BANDS:
        label = f"{low} and up" if high is None else f"{low} to under {high}"
        try:
            rows += _tries(_band_query(sent, low, high), 3)
        except QueryTimeout as error:
            raise QueryTimeout(f"{country} still timed out in the population band {label}, after 3 tries") from error
    return rows


def _run_for_countries(query: str, countries: list[str]) -> list[Any]:
    """Run a query for these countries; when the service times out, run it again for each half.

    A single country that still times out is fetched in population bands.
    """
    values = "VALUES ?country { " + " ".join("wd:" + c for c in countries) + " } "
    sent = query.replace("?item wdt:P17 ?country .", values + "?item wdt:P17 ?country .")
    if len(countries) == 1:
        try:
            return _tries(sent, 3)
        except QueryTimeout:
            return _run_in_bands(sent, countries[0])
    try:
        return _tries(sent, 1)
    except (QueryTimeout, urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
        middle = len(countries) // 2
        return _run_for_countries(query, countries[:middle]) + _run_for_countries(query, countries[middle:])


def fetch(queries: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Run each query on the Wikidata Query Service.

    The settlement and island queries are too heavy for the 60 second limit when they cover every
    country, so they run for groups of countries (the ones the countries query found), splitting a
    group in half whenever the service stops it.
    """
    results = {name: _fetch_one(queries[name]) for name in ("countries", "regions")}
    countries = _country_ids(results["countries"])
    for name in ("settlements", "islands"):
        bindings: list[Any] = []
        for start in range(0, len(countries), COUNTRY_GROUP):
            bindings += _run_for_countries(queries[name], countries[start : start + COUNTRY_GROUP])
            print(f"  {name}: {len(bindings)} rows after {min(start + COUNTRY_GROUP, len(countries))} countries", file=sys.stderr)
        results[name] = {"results": {"bindings": bindings}}
    return results


def render(document: Row) -> str:
    """JSON with one place per line, so a refresh shows as a small diff."""
    lines = ",\n".join("    " + json.dumps(p, ensure_ascii=False) for p in document["places"])
    head = json.dumps(document["source"], indent=2, ensure_ascii=False).replace("\n", "\n  ")
    return f'{{\n  "source": {head},\n  "places": [\n{lines}\n  ]\n}}\n'


def main(argv: list[str] | None = None, fetch: Callable[[dict[str, str]], dict[str, dict[str, Any]]] = fetch) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    queries = build_queries()
    try:
        places = parse_results(fetch(queries))
    except QueryTimeout as error:
        print(f"The Query Service timed out, so nothing was written: {error}.", file=sys.stderr)
        return 1
    counts = {kind: sum(1 for p in places if p["kind"] == kind) for kind in ("country", "region", "place")}
    if counts["country"] == 0:
        print("The result has no countries, so nothing was written.", file=sys.stderr)
        return 1

    document: Row = {
        "source": {
            "name": "Wikidata",
            "url": SPARQL_URL,
            "downloaded": datetime.now(timezone.utc).date().isoformat(),
            "licence": "CC0",
            "query": "\n\n".join(f"# {name}\n{text}" for name, text in queries.items()),
        },
        "places": places,
    }
    args.output.write_text(render(document), encoding="utf-8")
    print(f"Wrote {args.output}: {counts['country']} countries, {counts['region']} regions, {counts['place']} places.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
