"""Tests for tools/refresh_uk_airports.py: the pure rules, on small inputs, no network.

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_uk_airports as r  # noqa: E402

HEADER = "id,ident,type,name,iso_country,municipality,scheduled_service,iata_code\n"


def csv_text(*rows: str) -> str:
    return HEADER + "".join(row + "\n" for row in rows)


def binding(code: str, item: str, is_airport: bool, place: str | None = None, label: str | None = None) -> dict:
    """One Wikidata result row, in the shape the tool reads after parsing the JSON."""
    return {"code": code, "item": item, "is_airport": is_airport, "place": place, "place_label": label}


class Airports(unittest.TestCase):
    def test_keeps_only_uk_scheduled_service_with_a_code_and_not_closed(self) -> None:
        text = csv_text(
            '1,EGLL,large_airport,London Heathrow Airport,GB,London,yes,LHR',
            '2,EGXX,small_airport,No Service Field,GB,Somewhere,no,XXA',
            '3,EGYY,small_airport,No Code Field,GB,Somewhere,yes,',
            '4,EGZZ,closed,Closed Field,GB,Somewhere,yes,ZZA',
            '5,LFPG,large_airport,Charles de Gaulle,FR,Paris,yes,CDG',
        )
        self.assertEqual(
            r.uk_airports(text),
            [{"iata": "LHR", "name": "London Heathrow Airport", "municipality": "London", "type": "large_airport"}],
        )

    def test_airports_are_sorted_by_code(self) -> None:
        text = csv_text(
            '1,A,small_airport,B Airport,GB,B,yes,MAN',
            '2,B,small_airport,A Airport,GB,A,yes,BFS',
        )
        self.assertEqual([a["iata"] for a in r.uk_airports(text)], ["BFS", "MAN"])

    def test_elsewhere_lists_non_uk_airports_with_service_and_a_code(self) -> None:
        text = csv_text(
            '1,LFPG,large_airport,Charles de Gaulle,FR,Paris,yes,CDG',
            '2,LFXX,small_airport,Field,FR,Nowhere,no,NWA',
            '3,EGLL,large_airport,London Heathrow Airport,GB,London,yes,LHR',
        )
        self.assertEqual(r.elsewhere(text), [{"iata": "CDG", "municipality": "Paris", "country": "FR"}])


class Items(unittest.TestCase):
    def test_a_code_with_one_item_uses_it(self) -> None:
        rows = [binding("LWK", "Q1", False, "P1", "Shetland Islands")]
        self.assertEqual(r.pick_items(rows), {"LWK": "Q1"})

    def test_a_shared_code_picks_the_airport_item(self) -> None:
        rows = [
            binding("CAL", "Q-raf", False, "P1", "Campbeltown"),
            binding("CAL", "Q-airport", True, "P1", "Campbeltown"),
        ]
        self.assertEqual(r.pick_items(rows), {"CAL": "Q-airport"})

    def test_an_unresolvable_shared_code_is_an_error(self) -> None:
        rows = [binding("XXX", "Q1", True), binding("XXX", "Q2", True)]
        with self.assertRaises(ValueError):
            r.pick_items(rows)
        rows = [binding("XXX", "Q1", False), binding("XXX", "Q2", False)]
        with self.assertRaises(ValueError):
            r.pick_items(rows)


class Groups(unittest.TestCase):
    ROWS = [
        binding("LHR", "Q-lhr", True, "Q84", "London"),
        binding("LGW", "Q-lgw", True, "Q84", "London"),
        binding("SEN", "Q-sen", True, "Q84", "London"),
        binding("SEN", "Q-sen", True, "Q99", "Southend-on-Sea"),
        binding("MAN", "Q-man", True, "Q1", "Manchester"),
        binding("FOA", "Q-foa", True),
        binding("CAL", "Q-raf", False, "Q55", "Wrong Place"),
        binding("CAL", "Q-cal", True, "Q2", "Campbeltown"),
        binding("CWL", "Q-cwl", True, "Q3", "Cardiff"),
    ]

    def test_a_group_is_a_place_that_two_or_more_listed_airports_serve(self) -> None:
        items = r.pick_items(self.ROWS)
        groups = r.form_groups(self.ROWS, items, {"LHR", "LGW", "SEN", "MAN", "FOA", "CAL", "CWL"})
        self.assertEqual(
            groups,
            [{"label": "London", "wikidata": "Q84", "value": "any-london", "codes": ["LGW", "LHR", "SEN"]}],
        )

    def test_a_place_served_only_by_the_wrong_item_is_ignored(self) -> None:
        rows = self.ROWS + [binding("CWL", "Q-cwl", True, "Q55", "Wrong Place")]
        items = r.pick_items(rows)
        groups = r.form_groups(rows, items, {"CAL", "CWL"})
        self.assertEqual(groups, [])

    def test_codes_not_in_the_airport_list_are_left_out(self) -> None:
        items = r.pick_items(self.ROWS)
        groups = r.form_groups(self.ROWS, items, {"LHR", "SEN", "MAN"})
        self.assertEqual(groups[0]["codes"], ["LHR", "SEN"])

    def test_value_is_a_slug_of_the_label(self) -> None:
        self.assertEqual(r.slug("Shetland Islands"), "shetland-islands")
        self.assertEqual(r.slug("Newcastle upon Tyne"), "newcastle-upon-tyne")
        self.assertEqual(r.slug("St. Mary's"), "st-mary-s")


class Refusal(unittest.TestCase):
    OLD = [{"label": "London", "wikidata": "Q84", "value": "any-london", "codes": ["LGW", "LHR"]}]

    def test_same_groups_are_no_change(self) -> None:
        self.assertIsNone(r.group_change(self.OLD, [dict(g) for g in self.OLD]))

    def test_no_old_file_is_no_change(self) -> None:
        self.assertIsNone(r.group_change(None, self.OLD))

    def test_a_new_group_is_named(self) -> None:
        new = self.OLD + [{"label": "Leeds", "wikidata": "Q9", "value": "any-leeds", "codes": ["A", "B"]}]
        message = r.group_change(self.OLD, new)
        self.assertIsNotNone(message)
        self.assertIn("Leeds", message or "")

    def test_a_lost_group_is_named(self) -> None:
        message = r.group_change(self.OLD, [])
        self.assertIn("London", message or "")

    def test_a_group_with_different_airports_is_named(self) -> None:
        new = [{**self.OLD[0], "codes": ["LGW", "LHR", "STN"]}]
        message = r.group_change(self.OLD, new)
        self.assertIn("STN", message or "")


class Main(unittest.TestCase):
    def test_refuses_to_write_when_groups_change(self) -> None:
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "uk.json"
            out.write_text(json.dumps({"city_groups": Refusal.OLD}), encoding="utf-8")
            before = out.read_text(encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()):
                code = r.main(
                    ["--output", str(out)], fetch_csv=lambda: csv_text(), fetch_rows=lambda codes: ([], "Q")
                )
            self.assertNotEqual(code, 0)
            self.assertEqual(out.read_text(encoding="utf-8"), before)

    def test_accept_flag_writes(self) -> None:
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "uk.json"
            out.write_text(json.dumps({"city_groups": Refusal.OLD}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                code = r.main(
                    ["--output", str(out), "--accept-group-change"],
                    fetch_csv=lambda: csv_text(),
                    fetch_rows=lambda codes: ([], "Q"),
                )
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["city_groups"], [])


if __name__ == "__main__":
    unittest.main()
