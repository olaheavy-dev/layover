"""Make backend/src/app/data/guide_items.json: the places whose guide is on another Wikidata item (#487).

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_guide_items.py

Standard library only. Needs the network, so it is never part of `make check`.

A candidate is a town or an island of places.json with no English Wikivoyage guide on its own item,
where an item Wikidata says it is in (P131) or is the capital of (P36, P1376) has a guide whose title
equals the place's name. A title with a qualifier, such as "(department)", is about the wider area, so
it never equals the name.

Every row is read by a person before it is used. tools/data/guide-items.json holds that review: for
each candidate, `keep`, the reason and the date the guide was read. A row with `by_hand` was not found
by the rule above. The tool writes nothing when a candidate has no review, or a reviewed row no longer
holds. A stored guide outlives a removed row, so removing one also means deleting that place's stored
guide.

Data: Wikidata (CC0), read from its query service. User-Agent: a generic one is enough. To send your
own, set WIKIDATA_USER_AGENT before a refresh (docs/references/data-sources.md).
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

SPARQL_URL = "https://query-next.wikidata.org/sparql"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "backend" / "src" / "app" / "data" / "guide_items.json"
DEFAULT_PLACES = ROOT / "backend" / "src" / "app" / "data" / "places.json"
DEFAULT_REVIEWED = ROOT / "tools" / "data" / "guide-items.json"
DEFAULT_USER_AGENT = "layover-data-refresh/1.0"
TIMEOUT_SECONDS = 120
CHUNK = 400  # IDs in one query
ABOUT = (
    "Places whose Wikivoyage guide is linked to another Wikidata item, used only when the place's own item "
    "has no guide (#487). Made by tools/refresh_guide_items.py from the review in tools/data/guide-items.json."
)

_PREFIXES = (
    "PREFIX wd: <http://www.wikidata.org/entity/>\n"
    "PREFIX wdt: <http://www.wikidata.org/prop/direct/>\n"
    "PREFIX schema: <http://schema.org/>\n"
)
_GUIDE = "schema:isPartOf <https://en.wikivoyage.org/>"

Row = dict[str, Any]
Found = dict[str, dict[str, str]]
Fetched = tuple[set[str], list[Row], dict[str, str]]


def direct_query(ids: list[str]) -> str:
    """Which of the items have a guide of their own."""
    values = " ".join(f"wd:{i}" for i in ids)
    return f"{_PREFIXES}SELECT ?i WHERE {{ VALUES ?i {{ {values} }} ?a schema:about ?i ; {_GUIDE} . }}"


def area_query(ids: list[str]) -> str:
    """The guides of the items each place is in, or is the capital of."""
    values = " ".join(f"wd:{i}" for i in ids)
    return (
        f"{_PREFIXES}SELECT DISTINCT ?i ?m ?title ?how WHERE {{ VALUES ?i {{ {values} }} "
        '{ ?i wdt:P131 ?m BIND("in" AS ?how) } '
        'UNION { ?m wdt:P36 ?i BIND("capital" AS ?how) } '
        'UNION { ?i wdt:P1376 ?m BIND("capital" AS ?how) } '
        f"?a schema:about ?m ; {_GUIDE} ; schema:name ?title . }}"
    )


def title_query(ids: list[str]) -> str:
    """The guide titles of the items named by hand."""
    values = " ".join(f"wd:{i}" for i in ids)
    return f"{_PREFIXES}SELECT ?i ?title WHERE {{ VALUES ?i {{ {values} }} ?a schema:about ?i ; {_GUIDE} ; schema:name ?title . }}"


def _qid(binding: Row, name: str) -> str:
    return binding[name]["value"].rsplit("/", 1)[-1]


def places_by_id(places_doc: Row) -> dict[str, str]:
    """Wikidata ID to name for every town and island of places.json."""
    return {e[0]: e[1] for entries in places_doc["places"].values() for e in entries if e[2] == "place"}


def candidates(places: dict[str, str], direct: set[str], bindings: list[Row]) -> Found:
    """Place ID to the guide found for it. Raises ValueError when a place has two."""
    found: Found = {}
    for binding in bindings:
        place, guide, title = _qid(binding, "i"), _qid(binding, "m"), binding["title"]["value"]
        if place in direct or place not in places or title.casefold() != places[place].casefold():
            continue
        link = "capital of" if binding["how"]["value"] == "capital" else "in"
        held = found.setdefault(place, {"guide": guide, "title": title, "link": link})
        if held["guide"] != guide:
            raise ValueError(f"two guides for {place}")
        if link == "capital of":
            held["link"] = link
    return found


def build_rows(
    places: dict[str, str],
    direct: set[str],
    found: Found,
    titles: dict[str, str],
    reviewed: list[Row],
    today: date,
) -> tuple[list[Row], list[str]]:
    """The rows to write, and the candidates nobody has reviewed. Raises ValueError on a reviewed row
    that no longer holds."""
    rows: list[Row] = []
    seen: set[str] = set()
    for row in reviewed:
        place, guide = row["place"], row["guide"]
        if place in seen:
            raise ValueError(f"two reviewed rows for {place}")
        seen.add(place)
        if places.get(place) != row["name"]:
            raise ValueError(f"{place} is not {row['name']} in the place list")
        if row.get("by_hand"):
            if place in direct or place in found or guide not in titles:
                raise ValueError(f"the row added by hand for {place} no longer holds")
            title, link = titles[guide], "by hand"
        else:
            if found.get(place, {}).get("guide") != guide:
                raise ValueError(f"the reviewed guide {guide} for {place} was not found")
            title, link = found[place]["title"], found[place]["link"]
        if row["keep"]:
            read = min(date.fromisoformat(row["read"]), today).isoformat()
            rows.append({"place": place, "guide": guide, "title": title, "link": link, "read": read})
    return rows, sorted(set(found) - seen)


def _sparql(query: str) -> list[Row]:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    request = urllib.request.Request(
        SPARQL_URL,
        data=urllib.parse.urlencode({"query": query}).encode(),
        headers={"User-Agent": agent, "Accept": "application/sparql-results+json"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return json.load(response)["results"]["bindings"]


def _chunks(ids: list[str]) -> list[list[str]]:
    return [ids[i : i + CHUNK] for i in range(0, len(ids), CHUNK)]


def fetch(ids: list[str], hand_guides: list[str]) -> Fetched:
    """The places with a guide of their own, the guides around the rest, and the titles of the items
    named by hand. One query at a time."""
    direct = {_qid(b, "i") for chunk in _chunks(ids) for b in _sparql(direct_query(chunk))}
    missing = [i for i in ids if i not in direct]
    bindings = [b for chunk in _chunks(missing) for b in _sparql(area_query(chunk))]
    titles = {_qid(b, "i"): b["title"]["value"] for b in _sparql(title_query(hand_guides))} if hand_guides else {}
    return direct, bindings, titles


def render(rows: list[Row], today: date) -> str:
    source = {
        "name": "Wikidata (sitelinks, P131, P36 and P1376)",
        "url": SPARQL_URL,
        "licence": "CC0",
        "downloaded": today.isoformat(),
    }
    head = json.dumps({"about": ABOUT, "source": source}, indent=2, ensure_ascii=False)[:-2].rstrip()
    lines = ",\n".join("    " + json.dumps(row, ensure_ascii=False) for row in rows)
    return head + ',\n  "places": [\n' + lines + "\n  ]\n}\n"


def main(
    argv: list[str] | None = None,
    fetch: Callable[[list[str], list[str]], Fetched] = fetch,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--places", type=Path, default=DEFAULT_PLACES)
    parser.add_argument("--reviewed", type=Path, default=DEFAULT_REVIEWED)
    args = parser.parse_args(argv)

    today = today or datetime.now(timezone.utc).date()
    places = places_by_id(json.loads(args.places.read_text(encoding="utf-8")))
    reviewed = json.loads(args.reviewed.read_text(encoding="utf-8"))["rows"]
    hand = sorted(row["guide"] for row in reviewed if row.get("by_hand"))
    direct, bindings, titles = fetch(sorted(places), hand)
    try:
        found = candidates(places, direct, bindings)
        rows, unreviewed = build_rows(places, direct, found, titles, reviewed, today)
    except ValueError as error:
        print(f"{error}, so nothing was written.", file=sys.stderr)
        return 1
    if unreviewed:
        for place in unreviewed:
            print(f"{place} {places[place]}: guide {found[place]['guide']} ({found[place]['link']})")
        print(f"Review these in {args.reviewed}. Nothing was written.", file=sys.stderr)
        return 1
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(render(rows, today), encoding="utf-8")
    temporary.replace(args.output)
    print(f"Wrote {args.output}: {len(rows)} places, {len(reviewed) - len(rows)} left out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
