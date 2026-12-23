"""Make the decimal places of every currency, from Unicode CLDR.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_currencies.py

Standard library only. Needs the network, so it is never part of `make check`.

Source: the supplemental `currencyData` of Unicode CLDR's JSON data, at one tagged release
(VERSION, never a moving branch). Licence: Unicode License V3, which needs its copyright and
permission notice to stay with copies of the data, so the notice of that release is written into
both files (register, 22 Dec 2026).

Which codes get a number of decimal places:

1. A code that `fractions` lists takes its `_digits`. `_cashDigits` and cash rounding are about
   coins and notes, and are not read.
2. Any other currency in use takes `fractions.DEFAULT`'s `_digits`. In use: some area lists it in
   `region` with no `_to` date on or before today, and not `_tender: "false"`.
3. No other code gets one, so Layover never converts into it.

Writes two files:

- backend/src/app/data/currencies.json: every such code, which `app.money` rounds by.
- frontend/src/components/widgets/currencyExponents.json: the same list, which the website's
  `formatMoney` reads. It shows no amount for a code that is not in it. The browser's own `Intl`
  data may be another release, so it must not decide where the decimal point goes.

Fewer than 150 codes, or a list without GBP and EUR, is refused and nothing is written.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

VERSION = "49.0.0"
BASE_URL = f"https://raw.githubusercontent.com/unicode-org/cldr-json/{VERSION}/"
DATA_URL = BASE_URL + "cldr-json/cldr-core/supplemental/currencyData.json"
LICENCE_URL = BASE_URL + "LICENSE"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "backend" / "src" / "app" / "data" / "currencies.json"
DEFAULT_WEBSITE_OUTPUT = ROOT / "frontend" / "src" / "components" / "widgets" / "currencyExponents.json"
USER_AGENT = "layover-data-refresh/1.0"
TIMEOUT_SECONDS = 60
MIN_CODES = 150

Data = dict[str, Any]


def exponents(data: Data, today: date) -> dict[str, int]:
    """Each code's decimal places (rules 1 to 3), sorted by code."""
    currency_data = data["supplemental"]["currencyData"]
    fractions = currency_data["fractions"]
    default = int(fractions["DEFAULT"]["_digits"])
    found = {code: int(entry["_digits"]) for code, entry in fractions.items() if code != "DEFAULT"}
    for listed in currency_data["region"].values():
        for entry in listed:
            for code, about in entry.items():
                ended = "_to" in about and date.fromisoformat(about["_to"]) <= today
                if not ended and about.get("_tender") != "false":
                    found.setdefault(code, default)
    return dict(sorted(found.items()))


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return response.read()


def fetch() -> tuple[Data, str]:
    return json.loads(_get(DATA_URL)), _get(LICENCE_URL).decode("utf-8")


def _write(path: Path, document: Data) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def main(
    argv: list[str] | None = None,
    fetch: Callable[[], tuple[Data, str]] = fetch,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--website-output", type=Path, default=DEFAULT_WEBSITE_OUTPUT)
    args = parser.parse_args(argv)

    now = today or datetime.now(timezone.utc).date()
    data, notice = fetch()
    found = exponents(data, now)
    if len(found) < MIN_CODES or not {"GBP", "EUR"} <= found.keys():
        print(f"Only {len(found)} codes, so nothing was written.", file=sys.stderr)
        return 1
    head: Data = {
        "source": DATA_URL,
        "source_name": "Unicode CLDR, supplemental currencyData",
        "version": VERSION,
        "checked": now.isoformat(),
        "licence": "Unicode-3.0",
        "licence_url": LICENCE_URL,
        "licence_notice": notice,
    }
    _write(args.output, {**head, "minor_unit_exponents": found})
    _write(args.website_output, {**head, "minor_unit_exponents": found})
    print(f"Wrote {len(found)} currencies from CLDR {VERSION}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
