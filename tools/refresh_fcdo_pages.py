"""Check backend/src/app/data/fcdo_pages.json against GOV.UK's list of travel advice pages.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_fcdo_pages.py

Standard library only. Needs the network, so it is never part of `make check`.

Which page covers a place is matched by hand: this never writes a match. It reads the GOV.UK
Content API's index (https://www.gov.uk/api/content/foreign-travel-advice, Open Government Licence
v3.0) and refuses when a row names a page the index no longer has, when a country or a territory
of the place list has no row, or when the index looks cut short. When all is well it dates every
row today, takes the page names from the index and records the index's slugs and names in
backend/tests/recorded/govuk/index.json, which the tests read.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

INDEX_URL = "https://www.gov.uk/api/content/foreign-travel-advice"
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "backend" / "src" / "app" / "data"
TABLE = DATA / "fcdo_pages.json"
RECORDING = ROOT / "backend" / "tests" / "recorded" / "govuk" / "index.json"
USER_AGENT = "data-refresh/1.0"
TIMEOUT_SECONDS = 30
FEWEST_PAGES = 200  # 226 on 25 Dec 2026

Row = dict[str, Any]


def read_index(payload: Row) -> dict[str, str]:
    """Slug to GOV.UK's name for every page the index lists."""
    return {
        child["base_path"].rsplit("/", 1)[-1]: child["details"]["country"]["name"]
        for child in payload["links"]["children"]
    }


def rows_of(table: Row) -> list[Row]:
    return [*table["countries"].values(), *table["territories"].values(), *table["places"]]


def problems(table: Row, index: dict[str, str], places: Row, codes: Row) -> list[str]:
    """Why the table can't be dated as it is; empty when it can."""
    if len(index) < FEWEST_PAGES:
        return [f"the index lists only {len(index)} pages"]
    found = [
        f"no page {slug} in the index"
        for slug in sorted({r["page"] for r in rows_of(table) if r["page"]} - set(index))
    ]
    found += [
        f"no row for the country {c}"
        for c in sorted(set(places["places"]) - set(table["countries"]))
    ]
    found += [
        f"no row for the territory {c}"
        for c in sorted(set(codes["own"].values()) - set(table["territories"]))
    ]
    return found


def dated(table: Row, index: dict[str, str], today: str) -> Row:
    """The table read `today`, with the index's name for each page it uses."""
    used = sorted({r["page"] for r in rows_of(table) if r["page"]})

    def row(old: Row) -> Row:
        return {**old, "read": today}

    return {
        **table,
        "read": today,
        "pages": {slug: index[slug] for slug in used},
        "countries": {name: row(r) for name, r in table["countries"].items()},
        "territories": {code: row(r) for code, r in table["territories"].items()},
        "names": {name: row(r) for name, r in table.get("names", {}).items()},
        "places": [row(r) for r in table["places"]],
    }


def _line(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def render(table: Row) -> str:
    """One row to a line, so a change to one match is one line of a diff."""
    parts = [f' "{key}": {_line(table[key])}' for key in ("about", "source", "read")]
    for key in ("pages", "countries", "territories", "names"):
        held = table.get(key, {})
        rows = ",\n".join(f"  {_line(name)}: {_line(value)}" for name, value in held.items())
        parts.append(f' "{key}": {{\n{rows}\n }}')
    rows = ",\n".join(f"  {_line(value)}" for value in table["places"])
    parts.append(f' "places": [\n{rows}\n ]')
    return "{\n" + ",\n".join(parts) + "\n}\n"


def recording(index: dict[str, str], today: str) -> str:
    record = {
        "provider": "govuk",
        "captured_at": today,
        "source": INDEX_URL,
        "request": {"method": "GET", "path": "/api/content/foreign-travel-advice"},
        "response": {"pages": dict(sorted(index.items()))},
    }
    return json.dumps(record, ensure_ascii=False, indent=1) + "\n"


def fetch(url: str) -> Row:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as answer:  # noqa: S310
        return json.load(answer)


def main(
    get: Callable[[str], Row] = fetch,
    table_path: Path = TABLE,
    recording_path: Path = RECORDING,
    data: Path = DATA,
    today: str | None = None,
) -> int:
    today = today or datetime.now(timezone.utc).date().isoformat()
    table = json.loads(table_path.read_text(encoding="utf-8"))
    places = json.loads((data / "places.json").read_text(encoding="utf-8"))
    codes = json.loads((data / "country_codes.json").read_text(encoding="utf-8"))
    index = read_index(get(INDEX_URL))
    found = problems(table, index, places, codes)
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    table_path.write_text(render(dated(table, index, today)), encoding="utf-8")
    recording_path.write_text(recording(index, today), encoding="utf-8")
    print(f"{len(index)} pages; {len(rows_of(table))} rows read {today}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
