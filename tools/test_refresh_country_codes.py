"""Tests for tools/refresh_country_codes.py: the pure rules, on a recorded Wikidata answer, no network.

The recording is backend/tests/recorded/wikidata/country-codes.json, written by the `live` test in
backend/tests/data/test_country_codes.py. Wikidata data is CC0
(https://www.wikidata.org/wiki/Wikidata:Licensing).

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_country_codes as r  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RECORDING = ROOT / "backend" / "tests" / "recorded" / "wikidata" / "country-codes.json"
TODAY = date(2026, 12, 22)


def row(country: str, code: str, rank: str = "NormalRank", end: str | None = None, part: str | None = None) -> dict:
    return {"country": country, "code": code, "rank": rank, "end": end, "part": part}


class Codes(unittest.TestCase):
    def test_one_current_code_is_used(self) -> None:
        rows = [row("Q1", "AA"), row("Q1", "BB", end="1990-01-01"), row("Q1", "CC", rank="DeprecatedRank")]
        self.assertEqual(r.resolve(rows, ["Q1"], TODAY), {"Q1": "AA"})

    def test_a_preferred_code_outranks_a_normal_one_and_two_equals_give_none(self) -> None:
        self.assertEqual(r.resolve([row("Q1", "AA"), row("Q1", "BB", rank="PreferredRank")], ["Q1"], TODAY), {"Q1": "BB"})
        self.assertEqual(r.resolve([row("Q1", "AA"), row("Q1", "BB")], ["Q1"], TODAY), {})

    def test_a_country_with_none_takes_the_code_of_the_part_that_shares_its_capital(self) -> None:
        rows = [row("Q1", "AA", rank="DeprecatedRank"), row("Q1", "BB", part="Q2")]
        self.assertEqual(r.resolve(rows, ["Q1"], TODAY), {"Q1": "BB"})
        self.assertEqual(r.resolve([*rows, row("Q1", "CC", part="Q3")], ["Q1"], TODAY), {})

    def test_a_non_alpha2_value_is_no_code(self) -> None:
        self.assertEqual(r.resolve([row("Q1", "AAA")], ["Q1"], TODAY), {})

    def test_recorded_answer_gives_denmark_dk(self) -> None:
        """Wikidata read 22 Dec 2026: the Kingdom of Denmark (Q756617, the list's "Denmark") has its
        own DK statement deprecated; Denmark (Q35), one of its parts with the same capital, has DK.
        Portugal (Q45) is PT."""
        response = json.loads(RECORDING.read_text(encoding="utf-8"))["response"]
        found = r.resolve(r.parse_results(response), ["Q45", "Q756617", "Q37362"], TODAY)
        self.assertEqual(found, {"Q45": "PT", "Q756617": "DK"})


if __name__ == "__main__":
    unittest.main()
