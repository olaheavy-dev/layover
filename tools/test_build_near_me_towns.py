"""Tests for tools/build_near_me_towns.py: the town list "Near me" uses in the browser.

Run with: make check-design (it runs every tools/test_*.py). No network: the fixture is a small
hand-written copy of the places.json shape (fields: id, name, kind, aliases, position).
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build_near_me_towns as b  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "backend" / "src" / "app" / "data" / "places.json"
COMMITTED = ROOT / "frontend" / "src" / "lib" / "nearMe" / "towns.json"

DOC = {
    "source": {"name": "Wikidata", "downloaded": "2026-12-14", "licence": "CC0"},
    "fields": ["id", "name", "kind", "aliases", "position"],
    "places": {
        "United Kingdom": [
            ["Q145", "United Kingdom", "country", ["UK"]],
            ["Q23436", "Edinburgh", "place", [], [55.9533, -3.1883]],
            ["Q1", "Lerwick", "place", [], [60.155, -1.145]],
            ["Q2", "Scotland", "region", [], [56.8, -4.2]],
            ["Q3", "Nowhere", "place", []],
            ["Q4", "Far Away Rock", "place", [], [62.0, -3.0]],
        ],
        "France": [
            ["Q142", "France", "country", []],
            ["Q5", "Calais", "place", [], [50.9581, 1.8564]],
            ["Q6", "Paris", "place", [], [48.8566, 2.3522]],
        ],
        "Ireland": [["Q7", "Dublin", "place", [], [53.3498, -6.2603]]],
    },
}


class BuildTests(unittest.TestCase):
    def test_only_places_inside_the_box_are_kept(self) -> None:
        names = [t[0] for t in b.build(DOC)["towns"]]
        # Kept: places with a position inside the box. Left out: a region, a place with no position,
        # a place north of the box (62.0 > 61.5) and Paris (48.8566 < 49.0, south of the box).
        self.assertEqual(names, ["Edinburgh", "Lerwick", "Calais", "Dublin"])

    def test_uk_flag(self) -> None:
        flags = {t[0]: t[3] for t in b.build(DOC)["towns"]}
        self.assertEqual(flags, {"Edinburgh": 1, "Lerwick": 1, "Calais": 0, "Dublin": 0})

    def test_positions_are_copied_as_places_json_holds_them(self) -> None:
        towns = {t[0]: (t[1], t[2]) for t in b.build(DOC)["towns"]}
        self.assertEqual(towns["Edinburgh"], (55.9533, -3.1883))

    def test_source_and_box(self) -> None:
        doc = b.build(DOC)
        self.assertEqual(doc["box"], [49.0, -11.0, 61.5, 2.5])
        self.assertEqual(
            doc["source"],
            {"from": "backend/src/app/data/places.json", "downloaded": "2026-12-14", "licence": "CC0"},
        )

    def test_render_has_one_town_per_line_and_parses(self) -> None:
        text = b.render(b.build(DOC))
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text), b.build(DOC))
        self.assertEqual(sum(1 for line in text.splitlines() if line.startswith('    ["')), 4)

    def test_names_keep_apostrophes_and_accents(self) -> None:
        doc = json.loads(json.dumps(DOC))
        doc["places"]["United Kingdom"].append(["Q8", "Bishop's Stortford é", "place", [], [51.87, 0.16]])
        self.assertIn("Bishop's Stortford é", b.render(b.build(doc)))


class CommittedFileTests(unittest.TestCase):
    def test_committed_towns_match_places(self) -> None:
        fresh = b.render(b.build(json.loads(PLACES.read_text(encoding="utf-8"))))
        self.assertEqual(COMMITTED.read_text(encoding="utf-8"), fresh)

    def test_file_is_at_most_64_kib(self) -> None:
        self.assertLessEqual(COMMITTED.stat().st_size, 64 * 1024)

    def test_check_flag_exits_1_when_the_file_differs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "towns.json"
            out.write_text("{}\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(b.main(["--check", "--places", str(PLACES), "--out", str(out)]), 1)
                self.assertEqual(b.main(["--places", str(PLACES), "--out", str(out)]), 0)
                self.assertEqual(b.main(["--check", "--places", str(PLACES), "--out", str(out)]), 0)


if __name__ == "__main__":
    unittest.main()
