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


def row(
    item: str,
    code: str,
    rank: str = "NormalRank",
    end: str | None = None,
    part: str | None = None,
    numeric: str | None = None,
    dissolved: str | None = None,
) -> dict:
    return {
        "item": item,
        "code": code,
        "rank": rank,
        "end": end,
        "part": part,
        "numeric": numeric,
        "dissolved": dissolved,
    }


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
        found = r.resolve(r.parse_results(response["codes"]), ["Q45", "Q756617", "Q37362"], TODAY)
        self.assertEqual(found, {"Q45": "PT", "Q756617": "DK"})

    def test_recorded_answer_gives_places_their_own_codes(self) -> None:
        """Wikidata read 22 Dec 2026: Hong Kong (Q8646, P297 HK), Greenland (Q223, GL) and Curaçao
        (Q25279, CW) have their own codes. The listed "Puerto Rico" island (Q2076337) and San Juan
        (Q41211) have none, and lie in the territory Q1183 (PR). Lisbon (Q597) lies in no territory."""
        response = json.loads(RECORDING.read_text(encoding="utf-8"))["response"]
        places = {
            "China": [["Q148", "China", "country"], ["Q8646", "Hong Kong", "place"]],
            "Denmark": [["Q756617", "Denmark", "country"], ["Q223", "Greenland", "place"]],
            "Netherlands": [["Q29999", "Netherlands", "country"], ["Q25279", "Curaçao", "place"]],
            "United States": [
                ["Q30", "United States", "country"],
                ["Q2076337", "Puerto Rico", "place"],
                ["Q41211", "San Juan", "place"],
            ],
            "Portugal": [["Q45", "Portugal", "country"], ["Q597", "Lisbon", "place"]],
        }
        codes = {"Q148": "CN", "Q756617": "DK", "Q29999": "NL", "Q30": "US", "Q45": "PT"}
        found = r.own_codes(
            r.parse_results(response["codes"]), {"places": places}, codes, r.parse_located(response["located"]), TODAY
        )
        self.assertEqual(found, {"Q223": "GL", "Q2076337": "PR", "Q25279": "CW", "Q41211": "PR", "Q8646": "HK"})


class Overrides(unittest.TestCase):
    PLACES = {"places": {"Denmark": [["Q1", "Denmark", "country"], ["Q2", "Town", "place"], ["Q3", "Other", "place"]]}}

    def test_an_override_adds_a_code_or_takes_one_away(self) -> None:
        rows = [row("Q3", "GL", numeric="304")]
        overrides = [{"wikidata": "Q2", "code": "FO"}, {"wikidata": "Q3", "code": None}]
        found = r.own_codes(rows, self.PLACES, {"Q1": "DK"}, {}, TODAY, overrides)
        self.assertEqual(found, {"Q2": "FO"})

    def test_an_entrys_own_reserved_code_is_not_used(self) -> None:
        self.assertEqual(r.own_codes([row("Q2", "CQ")], self.PLACES, {"Q1": "DK"}, {}, TODAY), {})


class Territories(unittest.TestCase):
    PLACES = {"places": {"China": [["Q1", "China", "country"], ["Q2", "Town", "place"]]}}

    def own(self, rows: list[dict], located: dict[str, set[str]]) -> dict[str, str]:
        return r.own_codes(rows, self.PLACES, {"Q1": "CN"}, located, TODAY)

    def test_a_code_the_same_as_the_countrys_is_not_recorded(self) -> None:
        self.assertEqual(self.own([row("Q2", "CN", numeric="156")], {}), {})

    def test_a_place_takes_the_one_code_of_the_territory_it_lies_in(self) -> None:
        territory = row("Q3", "HK", numeric="344")
        self.assertEqual(self.own([territory], {"Q2": {"Q3"}}), {"Q2": "HK"})
        self.assertEqual(self.own([territory, row("Q4", "MO", numeric="446")], {"Q2": {"Q3", "Q4"}}), {})

    def test_a_reserved_or_dissolved_territory_gives_no_code(self) -> None:
        """AC has no ISO 3166-1 numeric code (reserved, not official); SU's item is dissolved."""
        self.assertEqual(self.own([row("Q3", "AC")], {"Q2": {"Q3"}}), {})
        self.assertEqual(self.own([row("Q3", "SU", numeric="810", dissolved="1991-12-26")], {"Q2": {"Q3"}}), {})


if __name__ == "__main__":
    unittest.main()
