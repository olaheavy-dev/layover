"""Tests for tools/refresh_territory_currencies.py: the pure rules, no network.

Wikidata data is CC0 (https://www.wikidata.org/wiki/Wikidata:Licensing). The currency rules
themselves are tools/refresh_country_currencies.py's, tested in its own file.

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_territory_currencies as r  # noqa: E402

TODAY = date(2026, 12, 22)


def money(item: str, code: str, name: str) -> dict:
    return {
        "country": item,
        "currency": f"Q-{code}",
        "code": code,
        "code_rank": "NormalRank",
        "code_end": None,
        "name": name,
        "end": None,
        "rank": "NormalRank",
        "part": None,
        "jurisdiction": None,
        "capital": None,
        "same": None,
        "same_capital": None,
    }


class Codes(unittest.TestCase):
    def test_only_codes_no_listed_country_covers_are_asked_for(self) -> None:
        codes = {"codes": {"Q145": "GB", "Q29999": "NL"}, "own": {"Q1": "HK", "Q2": "BQ", "Q3": "GB"}}
        currencies = {"countries": [{"wikidata": "Q145"}, {"wikidata": "Q29999"}]}
        self.assertEqual(r.wanted_codes(codes, currencies), ["BQ", "HK"])

    def test_a_territory_keeps_its_name_and_currencies(self) -> None:
        items = [{"item": "Q8646", "code": "HK", "name": "Hong Kong"}]
        found = r.territories(["HK"], items, [money("Q8646", "HKD", "Hong Kong dollar")], TODAY)
        self.assertEqual(
            found,
            [
                {
                    "code": "HK",
                    "wikidata": "Q8646",
                    "name": "Hong Kong",
                    "currencies": [{"code": "HKD", "name": "Hong Kong dollar"}],
                }
            ],
        )

    def test_a_territory_with_two_or_none_keeps_both_or_none(self) -> None:
        items = [{"item": "Q1", "code": "MO", "name": "Macau"}, {"item": "Q2", "code": "HM", "name": "Heard"}]
        rows = [money("Q1", "MOP", "pataca"), money("Q1", "HKD", "Hong Kong dollar")]
        found = r.territories(["HM", "MO"], items, rows, TODAY)
        self.assertEqual([[c["code"] for c in t["currencies"]] for t in found], [[], ["HKD", "MOP"]])

    def test_a_code_with_no_item_or_two_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            r.territories(["HK"], [], [], TODAY)
        two = [{"item": "Q1", "code": "HK", "name": "A"}, {"item": "Q2", "code": "HK", "name": "B"}]
        with self.assertRaises(ValueError):
            r.territories(["HK"], two, [], TODAY)


if __name__ == "__main__":
    unittest.main()
