"""Tests for tools/refresh_central_banks.py, which says whose central bank each provider is.

Source: https://api.frankfurter.dev/v2/openapi.json (Provider: `country_code`, `pivot_currency`).
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_central_banks as r  # noqa: E402


def provider(key: str, country: str | None, pivot: str) -> dict[str, object]:
    return {"key": key, "name": key, "country_code": country, "pivot_currency": pivot}


class Banks(unittest.TestCase):
    CURRENCIES = {"CU": ["CUP"], "TW": ["TWD"], "MO": ["HKD", "MOP"], "PS": ["ILS", "JOD"]}

    def test_a_bank_is_its_countrys_currencys(self) -> None:
        found = r.banks(
            [
                provider("BCC", "CU", "CUP"),
                # Publishes against the dollar, and is still Taiwan's bank.
                provider("CBC", "TW", "USD"),
                # Two currencies: the one it publishes against.
                provider("AMCM", "MO", "MOP"),
                # A shared bank has no country.
                provider("BCEAO", None, "XOF"),
                # Two currencies, neither its pivot: no guess.
                provider("PMA", "PS", "USD"),
                # A tax office is not a central bank.
                provider("HMRC", "GB", "GBP"),
            ],
            self.CURRENCIES,
        )
        self.assertEqual(found, {"CUP": ["BCC"], "MOP": ["AMCM"], "TWD": ["CBC"], "XOF": ["BCEAO"]})

    def test_too_few_currencies_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "central_banks.json"
            few = [provider("BCC", "CU", "CUP")]
            code = r.main(["--output", str(output)], fetch=lambda: (few, []))
            self.assertEqual(code, 1)
            self.assertFalse(output.exists())

    def test_the_file_has_its_source_and_date(self) -> None:
        providers = [provider(f"B{n}", None, f"A{chr(65 + n // 26)}{chr(65 + n % 26)}") for n in range(60)]
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "central_banks.json"
            code = r.main(["--output", str(output)], fetch=lambda: (providers, []), today=date(2026, 12, 22))
            document = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(document["source"], "https://api.frankfurter.dev/v2/providers")
        self.assertEqual(document["checked"], "2026-12-22")
        self.assertEqual(len(document["banks"]), 60)


def row(quote: str, rate: float, banks: dict[str, float] | None = None) -> dict[str, object]:
    found: dict[str, object] = {"date": "2026-12-22", "base": "GBP", "quote": quote, "rate": rate}
    if banks:
        found["providers"] = [{"key": key, "rate": figure} for key, figure in banks.items()]
    return found


class Apart(unittest.TestCase):
    """Source: register, 22 Dec 2026: "Not known over 10%" and "Remember the known ones". All
    figures are made up."""

    BANKS = {"CUP": ["BCC"], "PKR": ["SBP"], "MAD": ["BAM"]}
    KEPT = {"code": "CUP", "bank": "BCC", "over_percent": 10, "checked": "2026-12-01", "source": "s"}

    def test_a_far_bank_is_listed_with_no_rate_and_both_rates_are_printed(self) -> None:
        """Working: 1200 / 30 - 1 = 39, over 10%; 105 / 100 - 1 = 0.05 is within it. A bank's
        figure stays under its own terms, so the file holds none."""
        rows = [row("CUP", 30, {"BCC": 1200}), row("MAD", 105, {"BAM": 100})]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            found = r.apart(rows, self.BANKS, [], date(2026, 12, 22))
        self.assertEqual(
            found,
            [{"code": "CUP", "bank": "BCC", "over_percent": 10, "checked": "2026-12-22", "source": r.RATES_URL}],
        )
        self.assertEqual(printed.getvalue(), "CUP: Frankfurter 30, BCC 1200 (not written)\n")

    def test_a_listed_entry_loses_any_other_field(self) -> None:
        found = r.apart([], self.BANKS, [{**self.KEPT, "rate": 30, "bank_rate": 1200}], date(2026, 12, 22))
        self.assertEqual(found, [self.KEPT])

    def test_exactly_10_percent_is_not_listed(self) -> None:
        """Working: 110 / 100 - 1 = 0.10."""
        self.assertEqual(r.apart([row("MAD", 110, {"BAM": 100})], self.BANKS, [], date(2026, 12, 22)), [])

    def test_a_silent_bank_never_drops_a_listed_currency(self) -> None:
        for rows in ([row("CUP", 30, {"BDI": 30})], [row("CUP", 30)], []):
            with self.subTest(rows=rows):
                self.assertEqual(r.apart(rows, self.BANKS, [self.KEPT], date(2026, 12, 22)), [self.KEPT])

    def test_a_bank_back_within_10_percent_drops_it(self) -> None:
        """Working: 31 / 30 - 1 = 0.033."""
        rows = [row("CUP", 30, {"BCC": 31})]
        self.assertEqual(r.apart(rows, self.BANKS, [self.KEPT], date(2026, 12, 22)), [])

    def test_a_refresh_keeps_the_list_already_in_the_file(self) -> None:
        providers = [provider(f"B{n}", None, f"A{chr(65 + n // 26)}{chr(65 + n % 26)}") for n in range(60)]
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "central_banks.json"
            output.write_text(json.dumps({"apart": [self.KEPT]}), encoding="utf-8")
            code = r.main(["--output", str(output)], fetch=lambda: (providers, []), today=date(2026, 12, 22))
            document = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(document["apart"], [self.KEPT])
        self.assertIn("frankfurter.dev", document["terms"])


if __name__ == "__main__":
    unittest.main()
