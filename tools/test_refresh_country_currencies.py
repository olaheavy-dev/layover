"""Tests for tools/refresh_country_currencies.py: the pure rules, on a recorded Wikidata answer, no network.

The recording is backend/tests/recorded/wikidata/country-currencies.json (captured 9 Dec 2026 from
https://query-next.wikidata.org/sparql for Portugal Q45, the United Kingdom Q145, Panama Q804 and Croatia Q224).
Wikidata data is CC0 (https://www.wikidata.org/wiki/Wikidata:Licensing, read 9 Dec 2026).

Run with: make check-design (it runs every tools/test_*.py). The live query is a `live` test in
backend/tests, never here.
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
import refresh_country_currencies as r  # noqa: E402

RECORDING = Path(__file__).resolve().parent.parent / "backend" / "tests" / "recorded" / "wikidata" / "country-currencies.json"
TODAY = date(2026, 12, 9)
NAMES = {"Q45": "Portugal", "Q145": "United Kingdom", "Q804": "Panama", "Q224": "Croatia"}


def recorded_rows() -> list[dict]:
    return r.parse_results(json.loads(RECORDING.read_text(encoding="utf-8"))["response"])


def codes(entries: list[dict], qid: str) -> list[str]:
    return [c["code"] for e in entries if e["wikidata"] == qid for c in e["currencies"]]


class Parsing(unittest.TestCase):
    def test_parse_reads_country_code_name_end_and_rank(self) -> None:
        rows = recorded_rows()
        escudo = next(x for x in rows if x["code"] == "PTE")
        # The recording holds the escudo for Portugal (Q45), ended 28 Feb 2002 (Wikidata Q468474 P498 PTE).
        self.assertEqual((escudo["country"], escudo["currency"], escudo["end"]), ("Q45", "Q468474", "2002-02-28"))
        euro = next(x for x in rows if x["country"] == "Q45" and x["code"] == "EUR")
        self.assertEqual((euro["name"], euro["end"], euro["rank"]), ("euro", None, "PreferredRank"))


class CurrentCurrencies(unittest.TestCase):
    def test_drops_ended_currencies(self) -> None:
        """Croatia: HRK ended 31 Dec 2022 and HRD ended 30 May 1994, so only the euro is current."""
        entries = r.current_currencies(recorded_rows(), NAMES, TODAY)
        self.assertEqual(codes(entries, "Q224"), ["EUR"])
        self.assertEqual(codes(entries, "Q45"), ["EUR"])

    def test_keeps_two_current_currencies(self) -> None:
        """Panama keeps the balboa and the US dollar (neither has an end time in the recording)."""
        entries = r.current_currencies(recorded_rows(), NAMES, TODAY)
        self.assertEqual(codes(entries, "Q804"), ["PAB", "USD"])

    def test_an_end_date_in_the_future_is_still_current(self) -> None:
        row = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": "2030-01-01", "rank": "NormalRank"}
        self.assertTrue(r.is_current(row, TODAY))
        self.assertFalse(r.is_current({**row, "end": "2026-12-09"}, TODAY))

    def test_drops_deprecated_statements(self) -> None:
        row = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": None, "rank": "DeprecatedRank"}
        self.assertFalse(r.is_current(row, TODAY))

    def test_a_country_with_no_row_is_kept_with_no_currencies(self) -> None:
        entries = r.current_currencies([], {"Q9": "Nowhere"}, TODAY)
        self.assertEqual(entries, [{"wikidata": "Q9", "name": "Nowhere", "currencies": []}])


class Countries(unittest.TestCase):
    def test_takes_country_entries_and_adds_the_united_kingdom(self) -> None:
        doc = {"places": {"Portugal": [["Q45", "Portugal", "country"], ["Q597", "Lisbon", "place"]]}}
        self.assertEqual(r.countries(doc), {"Q45": "Portugal", "Q145": "United Kingdom"})


class Writing(unittest.TestCase):
    def run_main(self, rows: list[dict], places: dict) -> tuple[int, Path]:
        directory = Path(tempfile.mkdtemp())
        (directory / "places.json").write_text(json.dumps(places), encoding="utf-8")
        output = directory / "out.json"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = r.main(
                ["--output", str(output), "--places", str(directory / "places.json")],
                fetch=lambda query: rows,
                today=TODAY,
            )
        return status, output

    def test_writes_source_and_date(self) -> None:
        places = {"places": {"Portugal": [["Q45", "Portugal", "country"]]}}
        status, output = self.run_main(recorded_rows(), places)
        self.assertEqual(status, 0)
        document = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(document["source"]["name"], "Wikidata")
        self.assertEqual(document["source"]["downloaded"], "2026-12-09")
        self.assertEqual(document["source"]["licence"], "CC0")
        self.assertIn("P38", document["source"]["query"])
        self.assertEqual(codes(document["countries"], "Q45"), ["EUR"])
        self.assertEqual(codes(document["countries"], "Q145"), ["GBP"])

    def test_refuses_when_most_countries_have_no_currency(self) -> None:
        places = {"places": {"Portugal": [["Q45", "Portugal", "country"]]}}
        status, output = self.run_main([], places)
        self.assertEqual(status, 1)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
