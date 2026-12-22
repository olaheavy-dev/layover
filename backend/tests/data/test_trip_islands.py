"""The reviewed island list (`app/data/trip_islands.json`, step 3 design, section 11).

The file is made by `tools/refresh_trip_islands.py`; no position or name in it is typed.
"""

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.recorded_check import Recording, find_secrets, load_recording

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
DATA = BACKEND / "src/app/data"


def _json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


ISLANDS = _json(DATA / "trip_islands.json")["islands"]
ENTRIES = {e[0]: e for es in _json(DATA / "places.json")["places"].values() for e in es}


def test_every_island_is_in_the_place_list() -> None:
    reviewed = _json(REPO / "tools/data/trip-islands.json")["islands"]
    assert [(row["island_id"], row["town_id"]) for row in ISLANDS] == [
        (row["island_id"], row["town_id"]) for row in reviewed
    ]
    assert len(ISLANDS) == 22  # spec section 11: 20 islands and 2 city-states
    for row in ISLANDS:
        assert row["island_id"] in ENTRIES


def test_every_island_and_its_town_have_a_position() -> None:
    for row in ISLANDS:
        for lat, lon in (row["island_position"], row["town_position"]):
            assert -90 <= lat <= 90, row
            assert -180 <= lon <= 180, row
            assert (lat, lon) != (0, 0), row
        assert row["town_name"], row
        assert row["source"] == "Wikidata (CC0)"
        date.fromisoformat(row["retrieved"])


def test_a_city_state_uses_its_own_position() -> None:
    states = [row for row in ISLANDS if row["town_id"] is None]
    assert [row["town_name"] for row in states] == ["Singapore", "Monaco"]
    for row in states:
        assert row["town_position"] == row["island_position"]


def _refresh_tool() -> ModuleType:
    tools = REPO / "tools"
    sys.path.insert(0, str(tools))
    try:
        spec = importlib.util.spec_from_file_location(
            "refresh_trip_islands", tools / "refresh_trip_islands.py"
        )
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(tools))


def test_the_recording_is_what_the_live_test_asks_for() -> None:
    tool = _refresh_tool()
    recording = load_recording("wikidata", "trip-islands")
    positions, names = tool.needed(_json(tool.DEFAULT_LIST)["islands"], _json(tool.DEFAULT_PLACES))
    assert recording.request["positions"] == positions
    assert recording.request["names"] == names


@pytest.mark.live
def test_live_wikidata_rewrites_the_recording() -> None:
    """Calls Wikidata's API (never in make check) and rewrites the recording, dated today.

    Run by hand: `uv run pytest tests/data/test_trip_islands.py -m live`.
    """
    tool = _refresh_tool()
    positions, names = tool.needed(_json(tool.DEFAULT_LIST)["islands"], _json(tool.DEFAULT_PLACES))
    claims, labels = tool.fetch(positions, names)
    recording = {
        "provider": "wikidata",
        "captured_at": date.today().isoformat(),
        "source": tool.API_URL,
        "request": {"method": "GET", "url": tool.API_URL, "positions": positions, "names": names},
        "response": {"claims": claims, "labels": labels},
    }
    assert find_secrets(recording) == []
    Recording.model_validate(recording)
    path = BACKEND / "tests/recorded/wikidata/trip-islands.json"
    path.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", "utf-8")
    assert claims
