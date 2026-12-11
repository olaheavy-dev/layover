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

HEADER = "id,ident,type,name,iso_country,municipality,scheduled_service,iata_code,latitude_deg,longitude_deg\n"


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


class Positions(unittest.TestCase):
    """The position of each airport: OurAirports' `latitude_deg` and `longitude_deg`, rounded to 4 places.

    Rule: round half up, away from zero (agent's call: the plan, 9 Dec 2026, fixes 4 places and names no
    rule; at the 5th place a half is about 0.5 m, so no result depends on it). Rows below are from the
    recorded `airports.csv` of the GitHub mirror, read 11 Dec 2026.
    """

    def test_position_rounds_to_four_places(self) -> None:
        """Working, from the CSV rows (latitude_deg, longitude_deg):

        LHR 51.470748, -0.459909: the 5th place of 51.470748 is 4, so it stays 51.4707; of -0.459909 it is 0,
        so it stays -0.4599.
        CDG 49.00896, 2.554117: the 5th place of 49.00896 is 6, so 49.0089 goes up to 49.0090; of 2.554117
        it is 1, so it stays 2.5541.
        LIS 38.7813, -9.13592: 38.7813 has 4 places already; the 5th place of -9.13592 is 2, so it stays
        -9.1359.
        Rule cases, made up to show the rule: 10.000049 is just below half (10.0000), 10.00005 is exactly half
        (up to 10.0001), 10.000051 is just above (10.0001); the negatives mirror them: -10.000049 gives -10.0,
        -10.00005 gives -10.0001, -10.000051 gives -10.0001 (half away from zero).
        """
        text = csv_text(
            '2434,EGLL,large_airport,London Heathrow Airport,GB,London,yes,LHR,51.470748,-0.459909',
            '4185,LFPG,large_airport,Charles de Gaulle International Airport,FR,Paris,yes,CDG,49.00896,2.554117',
            '4461,LPPT,large_airport,Lisbon Humberto Delgado Airport,PT,Lisbon,yes,LIS,38.7813,-9.13592',
        )
        (lhr,) = r.uk_airports(text)
        self.assertEqual((lhr["lat"], lhr["lon"]), (51.4707, -0.4599))
        by_code = {row["iata"]: row for row in r.elsewhere(text)}
        self.assertEqual((by_code["CDG"]["lat"], by_code["CDG"]["lon"]), (49.0090, 2.5541))
        self.assertEqual((by_code["LIS"]["lat"], by_code["LIS"]["lon"]), (38.7813, -9.1359))
        for raw, expected in [
            ("10.000049", 10.0), ("10.00005", 10.0001), ("10.000051", 10.0001),
            ("-10.000049", -10.0), ("-10.00005", -10.0001), ("-10.000051", -10.0001),
        ]:
            rounded = r.uk_airports(csv_text(f"1,A,small_airport,A,GB,A,yes,AAA,{raw},1.5"))[0]["lat"]
            self.assertEqual(rounded, expected, raw)

    def test_invalid_positions_are_dropped(self) -> None:
        """A position of 0, 0, outside 90 / 180, empty or not a number is never written: the airport stays,
        with no `lat` and `lon`. 0 on one axis alone is real (the equator): 0, 32.4 stays.
        Source: the contract's GeoPoint refuses 0, 0 (decision 0011, rule 4); WGS84 ranges are -90 to 90 and
        -180 to 180."""
        rows = [
            "1,A,small_airport,A,GB,A,yes,ZER,0,0",
            "2,B,small_airport,B,GB,B,yes,ROU,0.00001,-0.00001",
            "3,C,small_airport,C,GB,C,yes,NOR,90.1,10",
            "4,D,small_airport,D,GB,D,yes,EAS,10,180.1",
            "5,E,small_airport,E,GB,E,yes,EMP,,",
            "6,F,small_airport,F,GB,F,yes,TXT,north,west",
            "7,G,small_airport,G,GB,G,yes,EQU,0,32.4",
            "8,H,small_airport,H,GB,H,yes,NAN,nan,10",
            "9,I,small_airport,I,FR,I,yes,FRZ,0,0",
        ]
        found = {a["iata"]: a for a in r.uk_airports(csv_text(*rows))}
        for code in ("ZER", "NOR", "EAS", "EMP", "TXT", "NAN"):
            self.assertIn(code, found)
            self.assertNotIn("lat", found[code], code)
            self.assertNotIn("lon", found[code], code)
        # 0.00001 and -0.00001 round to 0.0 and -0.0 together: that is 0, 0, so no position.
        self.assertNotIn("lat", found["ROU"])
        self.assertEqual((found["EQU"]["lat"], found["EQU"]["lon"]), (0.0, 32.4))
        # -0.00004 rounds to zero: it is written as 0.0, never -0.0.
        (small,) = r.uk_airports(csv_text("1,A,small_airport,A,GB,A,yes,NEG,-0.00004,32.4"))
        self.assertEqual(str(small["lat"]), "0.0")
        (elsewhere,) = r.elsewhere(csv_text(*rows))
        self.assertEqual(elsewhere, {"iata": "FRZ", "municipality": "I", "country": "FR"})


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
