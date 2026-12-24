"""Make backend/src/app/data/trip_islands.json: the islands and city-states that can be a trip's place.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_trip_islands.py

Standard library only. Needs the network, so it is never part of `make check`.

Which islands: the owner-reviewed list in tools/data/trip-islands.json (step 3 design, section 11), by
Wikidata ID, each with the main coastal town whose position the weather, sea, daylight and time use (owner,
22 Dec 2026). A city-state has no town and uses its own position. No position or name is typed: they are read.
The one exception is a `town_name` the owner chose, written in the reviewed list; a row's `source` then
covers its positions and the other names.

Positions: from backend/src/app/data/places.json where it has one. Else from Wikidata's P625 (CC0), where the
first statement of the best rank is used, in Wikidata's own order, and never an average. places.json leaves a
position out when two statements share the best rank (Kos, Zakynthos, Cagliari); this list needs one, and for
Kos and Zakynthos the first is the island's centre. Deprecated statements, 0, 0 and other globes are dropped.
Positions are rounded to 4 places (tools/position.py).

Names: the reviewed list's `town_name` where the owner chose one, else the town's name in places.json, else
Wikidata's English label.

The tool writes nothing when an island is not in places.json or any position or name is missing.

File shape: `source` (name, url, licence), `islands` (one row each: `island_id`, `island_position` [lat, lon],
`town_id` or null, `town_name`, `town_position`, `source`, and one download date for each position,
`island_retrieved` and `town_retrieved`).

User-Agent: a generic one is enough. To send your own, set WIKIDATA_USER_AGENT before a refresh
(docs/references/data-sources.md).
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

from position import round_position

API_URL = "https://www.wikidata.org/w/api.php"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "backend" / "src" / "app" / "data" / "trip_islands.json"
DEFAULT_PLACES = ROOT / "backend" / "src" / "app" / "data" / "places.json"
DEFAULT_LIST = ROOT / "tools" / "data" / "trip-islands.json"
DEFAULT_USER_AGENT = "layover-data-refresh/1.0"
TIMEOUT_SECONDS = 60
EARTH = "http://www.wikidata.org/entity/Q2"
SOURCE = "Wikidata (CC0)"
_RANKS = {"preferred": 0, "normal": 1}

Row = dict[str, Any]
Claims = dict[str, list[Row]]


def listed(places_doc: Row) -> dict[str, tuple[str, list[float] | None]]:
    """Wikidata ID to (name, position or None) for every entry of places.json."""
    return {
        entry[0]: (entry[1], entry[4] if len(entry) > 4 else None)
        for entries in places_doc["places"].values()
        for entry in entries
    }


def first_position(statements: list[Row]) -> list[float] | None:
    """[lat, lon] of the first P625 statement of the best rank, or None."""
    ranked = sorted((s for s in statements if s.get("rank") in _RANKS), key=lambda s: _RANKS[s["rank"]])
    for statement in ranked:
        value = statement.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if value.get("globe") != EARTH:
            continue
        rounded = round_position(value.get("latitude"), value.get("longitude"))
        if rounded is not None:
            return list(rounded)
    return None


def needed(islands: list[Row], places_doc: Row) -> tuple[list[str], list[str]]:
    """The IDs whose position, and whose name, must come from Wikidata."""
    known = listed(places_doc)
    ids = [q for i in islands for q in (i["island_id"], i["town_id"]) if q is not None]
    positions = [q for q in ids if q not in known or known[q][1] is None]
    names = [i["town_id"] for i in islands if i["town_id"] is not None and i["town_id"] not in known]
    return positions, names


def build_rows(islands: list[Row], places_doc: Row, claims: Claims, labels: dict[str, str], today: date) -> list[Row]:
    """One row for each island of the reviewed list. Raises ValueError rather than leave anything out."""
    known = listed(places_doc)
    downloaded = places_doc["source"]["downloaded"]

    def position(qid: str) -> tuple[list[float], str]:
        if qid in known and known[qid][1] is not None:
            return known[qid][1], downloaded
        found = first_position(claims.get(qid, []))
        if found is None:
            raise ValueError(f"no position for {qid}")
        return found, today.isoformat()

    rows: list[Row] = []
    for island in islands:
        island_id, town_id = island["island_id"], island["town_id"]
        if island_id not in known:
            raise ValueError(f"{island_id} is not in the place list")
        island_position, island_date = position(island_id)
        town = town_id or island_id
        town_position, town_date = position(town)
        name = island.get("town_name") or (known[town][0] if town in known else labels.get(town))
        if not name:
            raise ValueError(f"no name for {town}")
        rows.append(
            {
                "island_id": island_id,
                "island_position": island_position,
                "town_id": town_id,
                "town_name": name,
                "town_position": town_position,
                "source": SOURCE,
                "island_retrieved": island_date,
                "town_retrieved": town_date,
            }
        )
    return rows


def _get(params: dict[str, str]) -> Row:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    url = f"{API_URL}?{urllib.parse.urlencode({**params, 'format': 'json'})}"
    request = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return json.load(response)


def fetch(position_ids: list[str], name_ids: list[str]) -> tuple[Claims, dict[str, str]]:
    """The P625 statements and English labels, in one request (Wikidata limits bursts of requests)."""
    wanted = sorted({*position_ids, *name_ids})
    answer = _get({"action": "wbgetentities", "ids": "|".join(wanted), "props": "claims|labels", "languages": "en"})
    entities = answer["entities"]
    claims = {q: entities[q].get("claims", {}).get("P625", []) for q in position_ids}
    labels = {q: entities[q]["labels"]["en"]["value"] for q in name_ids if "en" in entities[q].get("labels", {})}
    return claims, labels


def render(rows: list[Row]) -> str:
    head = {"source": {"name": "Wikidata", "url": API_URL, "licence": "CC0"}}
    lines = ",\n".join("    " + json.dumps(row, ensure_ascii=False) for row in rows)
    return json.dumps(head, indent=2)[:-2].rstrip() + ',\n  "islands": [\n' + lines + "\n  ]\n}\n"


def main(
    argv: list[str] | None = None,
    fetch: Callable[[list[str], list[str]], tuple[Claims, dict[str, str]]] = fetch,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--places", type=Path, default=DEFAULT_PLACES)
    parser.add_argument("--islands", type=Path, default=DEFAULT_LIST)
    args = parser.parse_args(argv)

    places_doc = json.loads(args.places.read_text(encoding="utf-8"))
    islands = json.loads(args.islands.read_text(encoding="utf-8"))["islands"]
    claims, labels = fetch(*needed(islands, places_doc))
    try:
        rows = build_rows(islands, places_doc, claims, labels, today or datetime.now(timezone.utc).date())
    except ValueError as error:
        print(f"{error}, so nothing was written.", file=sys.stderr)
        return 1
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(render(rows), encoding="utf-8")
    temporary.replace(args.output)
    print(f"Wrote {args.output}: {len(rows)} islands and city-states.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
