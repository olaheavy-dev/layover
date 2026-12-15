"""Make frontend/src/lib/nearMe/towns.json from backend/src/app/data/places.json: the town list "Near me" uses.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/build_near_me_towns.py
    uv run --no-project --python "$(cat .python-version)" python3 tools/build_near_me_towns.py --check

Standard library only, no network. The list holds every `place` entry of places.json that has a position inside
BOX (the British Isles and the near coast: Shetland and the Isles of Scilly inside, Paris outside; the agent's
call, register 15 Dec 2026). A UK town has the flag 1; a town of another country (Ireland, the Isle of Man, the
Channel Islands, northern France) has 0. The other rows exist only to tell "abroad" from "too far from a UK town"
without a new data source. Positions are copied as places.json holds them. The tool never types a town or a
position. `--check` exits 1 when the committed file differs from a fresh build (a test does the same).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "backend" / "src" / "app" / "data" / "places.json"
OUT = ROOT / "frontend" / "src" / "lib" / "nearMe" / "towns.json"

# [south, west, north, east], in degrees.
BOX = (49.0, -11.0, 61.5, 2.5)
UK_NAME = "United Kingdom"  # the country key of the UK entries in places.json (decision 0023)
# Rows that are not towns (agent's call, 15 Dec 2026, #297 review). Wikidata lists an urban area, a
# metropolitan area and the like on the same point as its city, so they would win "nearest" there
# ("Greater London Urban Area" at Trafalgar Square); they are matched by the end of the name, in lower
# case. "Mainland" (Shetland, Orkney) is a bare island name that means nothing in a message. Real island
# names such as "Lewis and Harris", and districts such as "City of Westminster", stay.
NOT_TOWN_ENDINGS = (
    "urban area",
    "metropolitan area",
    "built-up area",
    "county borough",
    "city region",
)
NOT_TOWN_NAMES = ("mainland",)
FROM = "backend/src/app/data/places.json"


def build(places_doc: dict) -> dict:
    south, west, north, east = BOX
    towns: list[list] = []
    for country, entries in places_doc["places"].items():
        for entry in entries:
            if entry[2] != "place" or len(entry) < 5:
                continue
            lowered = entry[1].lower()
            if lowered in NOT_TOWN_NAMES or lowered.endswith(NOT_TOWN_ENDINGS):
                continue
            lat, lon = entry[4]
            if south <= lat <= north and west <= lon <= east:
                towns.append([entry[1], lat, lon, 1 if country == UK_NAME else 0])
    return {
        "source": {
            "from": FROM,
            "downloaded": places_doc["source"]["downloaded"],
            "licence": places_doc["source"]["licence"],
        },
        "box": list(BOX),
        "towns": towns,
    }


def render(doc: dict) -> str:
    def one(value: object) -> str:
        return json.dumps(value, ensure_ascii=False)

    lines = [
        "{",
        f'  "source": {one(doc["source"])},',
        f'  "box": {one(doc["box"])},',
        '  "towns": [',
        ",\n".join(f"    {one(town)}" for town in doc["towns"]),
        "  ]",
        "}",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed file is out of date")
    parser.add_argument("--places", type=Path, default=PLACES)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    doc = build(json.loads(args.places.read_text(encoding="utf-8")))
    text = render(doc)
    if args.check:
        if args.out.read_text(encoding="utf-8") != text:
            print(f"{args.out} is out of date: run tools/build_near_me_towns.py", file=sys.stderr)
            return 1
        return 0
    args.out.write_text(text, encoding="utf-8")
    uk = sum(1 for town in doc["towns"] if town[3] == 1)
    print(f"{len(doc['towns'])} towns ({uk} UK, {len(doc['towns']) - uk} other), {len(text.encode('utf-8'))} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
