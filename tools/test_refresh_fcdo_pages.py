"""Tests for tools/refresh_fcdo_pages.py, on made-up tables, no network.

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_fcdo_pages as r  # noqa: E402

PLACES = {"places": {"Portugal": [], "Jersey": []}}
CODES = {"own": {"Q8646": "HK"}}
TABLE = {
    "about": "a",
    "source": {"name": "s"},
    "read": "2026-01-01",
    "pages": {},
    "countries": {
        "Portugal": {"page": "portugal", "read": "2026-01-01"},
        "Jersey": {"page": None, "read": "2026-01-01"},
    },
    "territories": {"HK": {"page": "hong-kong", "read": "2026-01-01"}},
    "places": [],
}
INDEX = {"portugal": "Portugal", "hong-kong": "Hong Kong", **{f"p{n}": "x" for n in range(200)}}


class Checks(unittest.TestCase):
    def test_a_table_that_matches_the_index_has_no_problem(self) -> None:
        self.assertEqual(r.problems(TABLE, INDEX, PLACES, CODES), [])

    def test_a_missing_page_country_or_territory_is_named(self) -> None:
        index = {k: v for k, v in INDEX.items() if k != "hong-kong"}
        places = {"places": {**PLACES["places"], "Spain": []}}
        codes = {"own": {**CODES["own"], "Q14773": "MO"}}
        self.assertEqual(
            r.problems(TABLE, index, places, codes),
            [
                "no page hong-kong in the index",
                "no row for the country Spain",
                "no row for the territory MO",
            ],
        )

    def test_an_index_cut_short_is_refused(self) -> None:
        self.assertEqual(
            r.problems(TABLE, {"portugal": "Portugal"}, PLACES, CODES),
            ["the index lists only 1 pages"],
        )

    def test_dating_keeps_every_match_and_takes_the_names_from_the_index(self) -> None:
        dated = r.dated(TABLE, INDEX, "2026-12-25")
        self.assertEqual(dated["pages"], {"hong-kong": "Hong Kong", "portugal": "Portugal"})
        self.assertEqual(dated["countries"]["Jersey"], {"page": None, "read": "2026-12-25"})
        self.assertEqual(json.loads(r.render(dated)), dated)


class Main(unittest.TestCase):
    def test_a_problem_writes_nothing(self) -> None:
        payload = {"links": {"children": []}}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "table.json").write_text(json.dumps(TABLE), encoding="utf-8")
            (root / "places.json").write_text(json.dumps(PLACES), encoding="utf-8")
            (root / "country_codes.json").write_text(json.dumps(CODES), encoding="utf-8")
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                code = r.main(
                    lambda _: payload, root / "table.json", root / "index.json", root, "2026-12-25"
                )
            self.assertEqual(code, 1)
            self.assertFalse((root / "index.json").exists())
            self.assertEqual(json.loads((root / "table.json").read_text(encoding="utf-8")), TABLE)


if __name__ == "__main__":
    unittest.main()
