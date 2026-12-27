"""Tests for tools/refresh_guide_items.py: the pure rules, on answers in the query service's shape,
no network.

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_guide_items as r  # noqa: E402

TODAY = date(2026, 12, 26)
# A small place list. Wikidata IDs as in places.json.
PLACES = {
    "places": {
        "Norway": [["Q42328401", "Tromsø", "place", []], ["Q26087", "Tromsø", "region", []]],
        "Italy": [["Q4951156", "Sicily", "place", []]],
        "Mexico": [["Q277408", "Tulum", "place", []]],
        "Portugal": [["Q597", "Lisbon", "place", []]],
        "Colombia": [["Q1442422", "Sucre", "place", []]],
    }
}
NAMES = r.places_by_id(PLACES)


def binding(place: str, area: str, title: str, how: str) -> dict:
    entity = "http://www.wikidata.org/entity/"
    return {
        "i": {"value": entity + place},
        "m": {"value": entity + area},
        "title": {"value": title},
        "how": {"value": how},
    }


def reviewed(place: str, guide: str, keep: bool = True, **more: object) -> dict:
    row = {"place": place, "name": NAMES[place], "guide": guide, "keep": keep, "reason": "read", "read": "2026-12-26"}
    return {**row, **more}


TROMSO = binding("Q42328401", "Q26087", "Tromsø", "capital")


class Candidates(unittest.TestCase):
    def test_only_towns_and_islands_are_asked_about(self) -> None:
        self.assertNotIn("Q26087", NAMES)

    def test_an_area_with_the_places_name_is_a_candidate(self) -> None:
        self.assertEqual(
            r.candidates(NAMES, set(), [TROMSO, binding("Q4951156", "Q1460", "sicily", "in")]),
            {
                "Q42328401": {"guide": "Q26087", "title": "Tromsø", "link": "capital of"},
                "Q4951156": {"guide": "Q1460", "title": "sicily", "link": "in"},
            },
        )

    def test_capital_of_is_recorded_before_in(self) -> None:
        inside = binding("Q42328401", "Q26087", "Tromsø", "in")
        for bindings in ([inside, TROMSO], [TROMSO, inside]):
            self.assertEqual(r.candidates(NAMES, set(), bindings)["Q42328401"]["link"], "capital of")

    def test_a_place_with_a_guide_of_its_own_is_never_a_candidate(self) -> None:
        self.assertEqual(r.candidates(NAMES, {"Q42328401"}, [TROMSO]), {})

    def test_a_title_with_a_qualifier_or_another_name_is_left_out(self) -> None:
        bindings = [
            binding("Q1442422", "Q235188", "Sucre (department)", "in"),
            binding("Q277408", "Q1709171", "Quintana Roo", "in"),
        ]
        self.assertEqual(r.candidates(NAMES, set(), bindings), {})

    def test_two_guides_for_one_place_stops_the_tool(self) -> None:
        with self.assertRaises(ValueError):
            r.candidates(NAMES, set(), [TROMSO, binding("Q42328401", "Q1", "Tromsø", "in")])


class Rows(unittest.TestCase):
    found = r.candidates(NAMES, set(), [TROMSO])

    def build(self, rows: list, direct: set | None = None, titles: dict | None = None) -> tuple:
        return r.build_rows(NAMES, direct or set(), self.found, titles or {}, rows, TODAY)

    def test_a_kept_row_is_written_with_the_date_it_was_read(self) -> None:
        rows, unreviewed = self.build([reviewed("Q42328401", "Q26087")])
        self.assertEqual(
            rows,
            [{"place": "Q42328401", "guide": "Q26087", "title": "Tromsø", "link": "capital of", "read": "2026-12-26"}],
        )
        self.assertEqual(unreviewed, [])

    def test_a_row_left_out_is_not_written(self) -> None:
        self.assertEqual(self.build([reviewed("Q42328401", "Q26087", keep=False)]), ([], []))

    def test_a_candidate_nobody_has_read_is_not_written(self) -> None:
        self.assertEqual(self.build([]), ([], ["Q42328401"]))

    def test_a_row_added_by_hand_takes_its_title_from_the_guide_item(self) -> None:
        rows, unreviewed = self.build(
            [reviewed("Q42328401", "Q26087"), reviewed("Q277408", "Q725883", by_hand=True)],
            titles={"Q725883": "Tulum"},
        )
        self.assertEqual(
            rows[1], {"place": "Q277408", "guide": "Q725883", "title": "Tulum", "link": "by hand", "read": "2026-12-26"}
        )
        self.assertEqual(unreviewed, [])

    def test_a_row_that_no_longer_holds_stops_the_tool(self) -> None:
        kept = reviewed("Q42328401", "Q26087")
        hand = reviewed("Q277408", "Q725883", by_hand=True)
        cases = {
            "not found any more": ([kept, reviewed("Q4951156", "Q1460")], set(), {}),
            "by hand, guide gone": ([kept, hand], set(), {}),
            "by hand, place has its own": ([kept, hand], {"Q277408"}, {"Q725883": "Tulum"}),
            "another name": ([{**kept, "name": "Bergen"}], set(), {}),
            "twice": ([kept, kept], set(), {}),
        }
        for case, (rows, direct, titles) in cases.items():
            with self.subTest(case), self.assertRaises(ValueError):
                self.build(rows, direct, titles)


class Main(unittest.TestCase):
    def run_tool(self, rows: list) -> tuple[int, Path, str]:
        folder = Path(tempfile.mkdtemp())
        places, table, output = folder / "places.json", folder / "reviewed.json", folder / "out.json"
        places.write_text(json.dumps(PLACES), encoding="utf-8")
        table.write_text(json.dumps({"rows": rows}), encoding="utf-8")

        def fetch(ids: list[str], hand: list[str]) -> tuple:
            return set(), [TROMSO], {}

        said = io.StringIO()
        with redirect_stdout(said), redirect_stderr(said):
            code = r.main(
                ["--places", str(places), "--reviewed", str(table), "--output", str(output)], fetch=fetch, today=TODAY
            )
        return code, output, said.getvalue()

    def test_it_writes_the_file_with_its_source_licence_and_date(self) -> None:
        code, output, _ = self.run_tool([reviewed("Q42328401", "Q26087")])
        written = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual((written["source"]["licence"], written["source"]["downloaded"]), ("CC0", "2026-12-26"))
        self.assertEqual([row["place"] for row in written["places"]], ["Q42328401"])

    def test_an_unread_candidate_is_listed_and_nothing_is_written(self) -> None:
        code, output, said = self.run_tool([])
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())
        self.assertIn("Q42328401 Tromsø: guide Q26087", said)


if __name__ == "__main__":
    unittest.main()
