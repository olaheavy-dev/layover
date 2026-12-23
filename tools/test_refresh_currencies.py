"""Tests for tools/refresh_currencies.py on small hand-written CLDR data, no network.

The shape is Unicode CLDR's supplemental `currencyData`
(https://github.com/unicode-org/cldr-json, `cldr-core/supplemental/currencyData.json`):
`fractions` gives a code's `_digits` (and `DEFAULT`), `region` lists each area's currencies with
`_from`, `_to` and `_tender`.

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_currencies as r  # noqa: E402

TODAY = date(2026, 12, 22)
LICENCE = "UNICODE LICENSE V3\n\nCopyright (c) Unicode, Inc.\n"


def data(fractions: dict, regions: dict) -> dict:
    fractions = {"DEFAULT": {"_digits": "2"}, **fractions}
    currency_data = {"fractions": fractions, "region": regions}
    return {"supplemental": {"version": {"_cldrVersion": "49"}, "currencyData": currency_data}}


class Exponents(unittest.TestCase):
    def test_a_listed_code_takes_its_digits_not_its_cash_digits(self) -> None:
        """Working: AMD is listed with _digits 2 and _cashDigits 0, so 2; KWD with 3.
        Source: the CLDR fields; _digits is the accounting figure."""
        fractions = {"AMD": {"_digits": "2", "_cashDigits": "0"}, "KWD": {"_digits": "3"}}
        self.assertEqual(r.exponents(data(fractions, {}), TODAY), {"AMD": 2, "KWD": 3})

    def test_an_unlisted_current_currency_takes_the_default(self) -> None:
        """Working: MAD is used now (no _to) and not listed in fractions, so DEFAULT's 2; an end
        date still to come is current too.
        Source: CLDR DEFAULT."""
        regions = {"MA": [{"MAD": {"_from": "1959-10-17"}}], "XX": [{"AAA": {"_to": "2027-01-01"}}]}
        self.assertEqual(r.exponents(data({}, regions), TODAY), {"AAA": 2, "MAD": 2})

    def test_an_ended_or_non_tender_code_gets_nothing(self) -> None:
        """Working: an ended currency, and gold (_tender false), are not current, and neither is
        listed in fractions.
        Source: CLDR region data."""
        regions = {"BG": [{"BGN": {"_to": "2026-01-31"}}], "ZZ": [{"XAU": {"_tender": "false"}}]}
        self.assertEqual(r.exponents(data({}, regions), TODAY), {})


class Files(unittest.TestCase):
    def run_tool(self, source: dict) -> tuple[int, Path, Path]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        backend, website = Path(folder.name) / "currencies.json", Path(folder.name) / "web.json"
        code = r.main(
            ["--output", str(backend), "--website-output", str(website)],
            fetch=lambda: (source, LICENCE),
            today=TODAY,
        )
        return code, backend, website

    def test_both_files_keep_the_source_version_date_and_notice(self) -> None:
        """Working: the website's file holds every code the backend's does, GBP's 2 included, so
        the website can tell 2 places from a code it does not know.
        Source: CLDR; Unicode License V3 (the notice stays with the data)."""
        many = {f"A{a}{b}": {"_digits": "2"} for a in "ABCDEFGHIJKLM" for b in "ABCDEFGHIJKLM"}
        fractions = {**many, "GBP": {"_digits": "2"}, "EUR": {"_digits": "2"}, "JPY": {"_digits": "0"}}
        code, backend, website = self.run_tool(data(fractions, {}))
        self.assertEqual(code, 0)
        full = json.loads(backend.read_text(encoding="utf-8"))
        web = json.loads(website.read_text(encoding="utf-8"))
        for document in (full, web):
            self.assertEqual((document["version"], document["checked"]), ("49.0.0", "2026-12-22"))
            self.assertIn("/49.0.0/", document["source"])
            self.assertEqual(document["licence"], "Unicode-3.0")
            self.assertEqual(document["licence_notice"], LICENCE)
        self.assertEqual(full["minor_unit_exponents"]["GBP"], 2)
        self.assertEqual(web["minor_unit_exponents"], full["minor_unit_exponents"])

    def test_a_short_list_writes_nothing(self) -> None:
        code, backend, website = self.run_tool(data({"GBP": {"_digits": "2"}}, {}))
        self.assertEqual(code, 1)
        self.assertFalse(backend.exists() or website.exists())


if __name__ == "__main__":
    unittest.main()
