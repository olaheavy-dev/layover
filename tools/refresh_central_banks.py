"""Say which of Frankfurter's providers is each currency's own central bank.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_central_banks.py

Standard library only. Needs the network, so it is never part of `make check`.

Source: Frankfurter's `/v2/providers` (https://frankfurter.dev/), whose `country_code` and
`pivot_currency` say whose bank a provider is. The exchange rate adapter compares an average with
this bank's figure (register, 22 Dec 2026).

A bank's currency is, in this order:

1. its `pivot_currency`, when its country uses it, or it has no country in the list (a shared
   bank, such as BCEAO for the West African CFA franc, or the European Central Bank);
2. else its country's one currency (Taiwan's bank publishes against the US dollar);
3. else none: never a guess.

Tax offices, customs services, statistics series and market sites are not central banks and are
left out (NOT_BANKS). Read a new provider's name before accepting a refresh.

The countries' currencies are the ones Layover already holds, from Wikidata. Fewer than 60
currencies is refused and nothing is written.

It also writes `apart`: the currencies whose own bank is more than 10% from Frankfurter's rate in
today's `/v2/rates`, with the bank's key, the 10%, the date and the source. Both rates are printed
for whoever runs the tool and never written. The adapter keeps such a currency Not known while its
bank gives no figure (register, 22 Dec 2026). A bank that gives a figure within 10% takes its
currency off the list; a bank that gives none never does.

Terms: Frankfurter states no licence or terms for the list of providers itself
(https://frankfurter.dev/, read 22 Dec 2026). The API is free for commercial use, and a
provider's own figures stay under that provider's terms, so the file holds none. The software is
MIT (https://github.com/lineofflight/frankfurter/blob/main/LICENSE).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

URL = "https://api.frankfurter.dev/v2/providers"
RATES_URL = "https://api.frankfurter.dev/v2/rates?base=GBP&expand=providers"
TERMS = (
    "Frankfurter states no licence or terms for this list. Its API is free for commercial use "
    "(https://frankfurter.dev/, read 22 Dec 2026). No provider's figure is kept here."
)
OVER_PERCENT = 10
MOST_APART = 1 + Decimal(OVER_PERCENT) / 100
KEPT_FIELDS = ("code", "bank", "over_percent", "checked", "source")
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "backend" / "src" / "app" / "data"
DEFAULT_OUTPUT = DATA / "central_banks.json"
USER_AGENT = "layover-data-refresh/1.0"
TIMEOUT_SECONDS = 60
MIN_CURRENCIES = 60
# Japan Customs, New Zealand Customs, India's customs board, two revenue authorities, the UK tax
# and Swiss tax offices, the US Treasury, the IMF, the BIS, the European Commission's accounting
# rates, two market sites and a benchmark company.
NOT_BANKS = frozenset(
    {"JPC", "NZCS", "CBIC", "MRA", "URA", "HMRC", "ESTV", "UST", "IMF", "BIS", "INFOREURO", "CM", "JVCEA", "FBIL"}
)

Provider = dict[str, Any]


def banks(providers: list[Provider], currencies: dict[str, list[str]]) -> dict[str, list[str]]:
    """Each currency's own central bank or banks (rules 1 to 3), sorted."""
    found: dict[str, list[str]] = {}
    for entry in providers:
        if entry["key"] in NOT_BANKS:
            continue
        used = currencies.get(entry["country_code"] or "", [])
        pivot = entry["pivot_currency"]
        if pivot and (not used or pivot in used):
            code = pivot
        elif len(used) == 1:
            code = used[0]
        else:
            continue
        found.setdefault(code, []).append(entry["key"])
    return {code: sorted(keys) for code, keys in sorted(found.items())}


def apart(rows: list[Provider], own: dict[str, list[str]], listed: list[Provider], today: date) -> list[Provider]:
    """The currencies to keep Not known while their bank is silent, in code order."""
    found = {entry["code"]: {field: entry[field] for field in KEPT_FIELDS} for entry in listed}
    for row in rows:
        code = row["quote"]
        rate = Decimal(str(row["rate"]))
        figures = [
            (Decimal(str(p["rate"])), p["key"])
            for p in row.get("providers", [])
            if p["key"].split(".")[0] in own.get(code, [])
        ]
        if not figures:
            continue
        far = [(f, key) for f, key in figures if max(rate, f) > MOST_APART * min(rate, f)]
        if not far:
            found.pop(code, None)
            continue
        figure, key = max(far, key=lambda item: max(rate, item[0]) / min(rate, item[0]))
        print(f"{code}: Frankfurter {rate}, {key} {figure} (not written)")
        found[code] = {
            "code": code,
            "bank": key,
            "over_percent": OVER_PERCENT,
            "checked": today.isoformat(),
            "source": RATES_URL,
        }
    return [found[code] for code in sorted(found)]


def country_currencies() -> dict[str, list[str]]:
    """ISO 3166-1 code to currency codes, from the two Wikidata files."""

    def read(name: str) -> Any:
        return json.loads((DATA / name).read_text(encoding="utf-8"))

    codes = read("country_codes.json")["codes"]
    found = {t["code"]: [c["code"] for c in t["currencies"]] for t in read("territory_currencies.json")["territories"]}
    for country in read("country_currencies.json")["countries"]:
        if code := codes.get(country["wikidata"]):
            found[code] = [c["code"] for c in country["currencies"]]
    return found


def _get(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
        return json.load(response)


def fetch() -> tuple[list[Provider], list[Provider]]:
    """The providers, and today's rates from pounds with each provider's figure."""
    return _get(URL), _get(RATES_URL)


def main(
    argv: list[str] | None = None,
    fetch: Callable[[], tuple[list[Provider], list[Provider]]] = fetch,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    now = today or datetime.now(timezone.utc).date()
    providers, rows = fetch()
    found = banks(providers, country_currencies())
    if len(found) < MIN_CURRENCIES:
        print(f"Only {len(found)} currencies have a bank, so nothing was written.", file=sys.stderr)
        return 1
    listed = json.loads(args.output.read_text(encoding="utf-8")).get("apart", []) if args.output.exists() else []
    far = apart(rows, found, listed, now)
    document = {"source": URL, "terms": TERMS, "checked": now.isoformat(), "banks": found, "apart": far}
    temporary = args.output.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(f"Wrote {args.output}: {len(found)} currencies; apart: {', '.join(e['code'] for e in far) or 'none'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
