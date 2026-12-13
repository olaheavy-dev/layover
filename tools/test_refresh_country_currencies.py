"""Tests for tools/refresh_country_currencies.py: the pure rules, on a recorded Wikidata answer, no network.

The recording is backend/tests/recorded/wikidata/country-currencies.json (captured 13 Dec 2026 from
https://query-next.wikidata.org/sparql for Q45, Q145, Q804, Q224, Q142, Q29999, Q213, Q37 and Q36).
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
# The same nine countries as RECORDED_COUNTRIES in backend/tests/sources/test_currency.py, whose
# live test writes the recording: add a country to both, then refresh the recording.
NAMES = {
    "Q45": "Portugal",
    "Q145": "United Kingdom",
    "Q804": "Panama",
    "Q224": "Croatia",
    "Q142": "France",
    "Q29999": "Netherlands",
    "Q213": "Czech Republic",
    "Q37": "Lithuania",
    "Q36": "Poland",
}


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


class Qualifiers(unittest.TestCase):
    """Wikidata's own rank, "applies to part" and code rules. Working is from the recorded answer."""

    def entries(self) -> list[dict]:
        return r.current_currencies(recorded_rows(), NAMES, TODAY)

    def test_one_preferred_statement_wins(self) -> None:
        """Lithuania (Q37): EUR is preferred rank; LTT (no end time) is normal rank, so EUR alone.

        Working: recorded rows for Q37: LTT normal, no end; LTL normal, ended 2014-12-31; EUR preferred.
        LTL is ended, leaving LTT (normal) and EUR (preferred); exactly one preferred, so EUR.
        """
        self.assertEqual(codes(self.entries(), "Q37"), ["EUR"])

    def test_two_preferred_statements_stay_unresolved(self) -> None:
        """Poland (Q36): PLN and PLZ are both preferred rank, so neither wins (Not known downstream).

        Working: recorded rows for Q36: PLZ preferred, PLN preferred, neither ended: two preferred.
        """
        self.assertEqual(codes(self.entries(), "Q36"), ["PLN", "PLZ"])

    def test_drops_statements_that_apply_to_a_part(self) -> None:
        """France (Q142): XPF carries "applies to part" (P518: Q35555, Q33788, Q30971), so it goes.

        Working: recorded rows for Q142: FRF ended 1999-01-01; XPF three rows with P518; EUR with none.
        Left after dropping parts and ended: EUR.
        """
        self.assertEqual(codes(self.entries(), "Q142"), ["EUR"])

    def test_a_country_whose_only_current_statements_name_parts_has_none(self) -> None:
        """Netherlands (Q29999): every current statement (AWG, EUR, USD, XCG) has P518, so none is left.

        Working: recorded rows for Q29999: AWG, EUR, USD, XCG preferred with P518; ANG and NLG ended.
        """
        self.assertEqual(codes(self.entries(), "Q29999"), [])

    def test_a_jurisdiction_that_is_the_country_itself_is_kept(self) -> None:
        base = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": None,
                "rank": "NormalRank", "part": None}
        self.assertTrue(r.is_current({**base, "jurisdiction": "Q1"}, TODAY))
        self.assertFalse(r.is_current({**base, "jurisdiction": "Q9"}, TODAY))

    def test_drops_codes_that_are_not_three_letters(self) -> None:
        """Czech Republic (Q213): code "203" (numeric) is dropped, leaving CZK (both preferred rank).

        Working: recorded rows for Q213 (read 13 Dec 2026): CSK ended 1993-02-07, so it is not
        current; "203" and CZK are current. "203" does not match ^[A-Z]{3}$, so CZK alone. The
        "200" row (Czechoslovak koruna, ended 1993-02-07) has left Wikidata's answer since the 9 Dec
        2026 recording; "203" is the numeric code this test still needs.
        """
        self.assertEqual(codes(self.entries(), "Q213"), ["CZK"])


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
