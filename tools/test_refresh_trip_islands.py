"""Tests for tools/refresh_trip_islands.py: the pure rules, on a recorded Wikidata answer, no network.

The recording is backend/tests/recorded/wikidata/trip-islands.json, written by the `live` test in
backend/tests/data/test_trip_islands.py. Wikidata data is CC0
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
import refresh_trip_islands as r  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RECORDING = ROOT / "backend" / "tests" / "recorded" / "wikidata" / "trip-islands.json"


def point(lat: float, lon: float, rank: str = "normal") -> dict:
    return {"rank": rank, "mainsnak": {"datavalue": {"value": {"latitude": lat, "longitude": lon, "globe": r.EARTH}}}}


PLACES = {
    "source": {"downloaded": "2026-12-21"},
    "places": {"Greece": [["Q1", "Isle", "place", [], [37.5, 25.5]], ["Q2", "Port", "place", []]]},
}


class Position(unittest.TestCase):
    def test_the_first_statement_of_the_best_rank_is_used_never_an_average(self) -> None:
        self.assertEqual(r.first_position([point(37.0, 25.0), point(38.0, 26.0)]), [37.0, 25.0])
        preferred = point(38.0, 26.0, "preferred")
        self.assertEqual(r.first_position([point(37.0, 25.0), preferred]), [38.0, 26.0])

    def test_a_deprecated_or_bad_statement_is_no_position(self) -> None:
        self.assertIsNone(r.first_position([point(37.0, 25.0, "deprecated")]))
        self.assertIsNone(r.first_position([point(0, 0)]))
        self.assertIsNone(r.first_position([]))

    def test_recorded_kos_gives_the_island_not_the_town(self) -> None:
        """Wikidata Q187027 has two normal positions, the island's centre first (36.8153, 27.1103),
        then the town's (36.8959, 27.2905); read in the recorded answer."""
        claims = json.loads(RECORDING.read_text(encoding="utf-8"))["response"]["claims"]
        self.assertEqual(r.first_position(claims["Q187027"]), [36.8153, 27.1103])


class Rows(unittest.TestCase):
    def test_a_listed_position_wins_and_the_rest_come_from_wikidata(self) -> None:
        rows = r.build_rows(
            [{"island_id": "Q1", "town_id": "Q2"}], PLACES, {"Q2": [point(37.1, 25.1)]}, {}, date(2026, 12, 22)
        )
        self.assertEqual(
            rows,
            [
                {
                    "island_id": "Q1",
                    "island_position": [37.5, 25.5],
                    "town_id": "Q2",
                    "town_name": "Port",
                    "town_position": [37.1, 25.1],
                    "source": "Wikidata (CC0)",
                    "island_retrieved": "2026-12-21",
                    "town_retrieved": "2026-12-22",
                }
            ],
        )

    def test_a_town_outside_the_place_list_takes_its_wikidata_name(self) -> None:
        [row] = r.build_rows(
            [{"island_id": "Q1", "town_id": "Q9"}], PLACES, {"Q9": [point(37.1, 25.1)]}, {"Q9": "Town"}, date(2026, 12, 22)
        )
        self.assertEqual(row["town_name"], "Town")

    def test_a_reviewed_town_name_wins_over_the_sources(self) -> None:
        island = {"island_id": "Q1", "town_id": "Q2", "town_name": "Port Town"}
        [row] = r.build_rows([island], PLACES, {"Q2": [point(37.1, 25.1)]}, {}, date(2026, 12, 22))
        self.assertEqual(row["town_name"], "Port Town")

    def test_the_reviewed_list_keeps_ibiza_town(self) -> None:
        islands = json.loads(r.DEFAULT_LIST.read_text(encoding="utf-8"))["islands"]
        [ibiza] = [i for i in islands if i["island_id"] == "Q52631"]
        self.assertEqual(ibiza["town_name"], "Ibiza Town")

    def test_a_city_state_is_its_own_town(self) -> None:
        [row] = r.build_rows([{"island_id": "Q1", "town_id": None}], PLACES, {}, {}, date(2026, 12, 22))
        self.assertEqual((row["town_id"], row["town_name"], row["town_position"]), (None, "Isle", [37.5, 25.5]))

    def test_an_island_not_in_the_list_or_a_missing_position_stops_the_tool(self) -> None:
        for islands in ([{"island_id": "Q9", "town_id": None}], [{"island_id": "Q1", "town_id": "Q2"}]):
            with self.assertRaises(ValueError):
                r.build_rows(islands, PLACES, {}, {}, date(2026, 12, 22))


if __name__ == "__main__":
    unittest.main()
