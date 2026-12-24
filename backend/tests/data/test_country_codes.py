"""ISO 3166-1 alpha-2 codes by Wikidata country ID (`app/data/country_codes.json`).

The file is made by `tools/refresh_country_codes.py`; no code in it is typed.
"""

import importlib.util
import json
import re
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from app.sources.country_codes import country_code_for
from tests.recorded_check import Recording, find_secrets, load_recording

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
DATA = BACKEND / "src/app/data"
# A few countries, enough to show each rule: Portugal, the United Kingdom, the Kingdom of Denmark
# (the code of the part that shares its capital), Singapore and two with no code.
RECORDED_COUNTRIES = ["Q45", "Q145", "Q756617", "Q334", "Q37362", "Q165783"]
# Places asked about for the territory they lie in: Puerto Rico's island, San Juan and Lisbon.
RECORDED_PLACES = ["Q2076337", "Q41211", "Q597"]


def _json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def test_every_country_has_a_code_or_is_listed_as_without() -> None:
    document = _json(DATA / "country_codes.json")
    countries = {
        e[0]
        for es in _json(DATA / "places.json")["places"].values()
        for e in es
        if e[2] == "country"
    }
    without = {row["wikidata"] for row in document["without"]}
    assert set(document["codes"]) | without == countries
    assert not set(document["codes"]) & without
    for code in document["codes"].values():
        assert re.fullmatch(r"[A-Z]{2}", code)


def test_the_codes_the_tool_reads_from_the_recording_are_in_the_file() -> None:
    tool = _refresh_tool()
    rows = tool.parse_results(load_recording("wikidata", "country-codes").response["codes"])
    document = _json(DATA / "country_codes.json")
    found = tool.resolve(rows, RECORDED_COUNTRIES, date.today())
    assert found == {q: document["codes"][q] for q in RECORDED_COUNTRIES if q in document["codes"]}
    assert found["Q145"] == "GB"


@pytest.mark.parametrize(
    ("place_id", "country", "code"),
    [
        ("Q8646", "China", "HK"),  # Hong Kong
        ("Q2076337", "United States", "PR"),  # Puerto Rico, the island
        ("Q41211", "United States", "PR"),  # San Juan, in Puerto Rico
        ("Q25279", "Netherlands", "CW"),  # Curaçao
        ("Q223", "Denmark", "GL"),  # Greenland
        ("Q597", "Portugal", "PT"),  # Lisbon takes its country's
        ("Q45", "Portugal", "PT"),
        ("Q37362", "Akrotiri and Dhekelia", None),
    ],
)
def test_a_place_takes_its_own_code_first(place_id: str, country: str, code: str | None) -> None:
    """Source: Wikidata P297 (CC0), in country_codes.json; pre-push review of #429, finding 6."""
    assert country_code_for(place_id, country) == code


@pytest.mark.parametrize(
    ("place_id", "country", "code"),
    [
        ("Q944273", "Denmark", "FO"),  # Tórshavn Municipality
        ("Q192540", "Denmark", "FO"),  # Streymoy
        ("Q25396", "Netherlands", "BQ"),  # Bonaire
        ("Q25528", "Netherlands", "BQ"),  # Saba
        ("Q26180", "Netherlands", "BQ"),  # Sint Eustatius
        ("Q25231", "Norway", "SJ"),  # Svalbard
        ("Q14056", "Norway", "SJ"),  # Jan Mayen
    ],
)
def test_a_reviewed_override_gives_the_code(place_id: str, country: str, code: str) -> None:
    """Source: tools/data/country-code-overrides.json, each with its Wikidata item (P297)."""
    assert country_code_for(place_id, country) == code


@pytest.mark.parametrize(
    ("place_id", "country", "code"),
    [
        ("Q3405693", "Guernsey", "GG"),  # Sark: CQ is reserved
        ("Q184851", "British Indian Ocean Territory", "IO"),  # Diego Garcia: DG is reserved
        ("Q161258", "France", "FR"),  # Clipperton: CP is reserved
    ],
)
def test_a_reserved_code_is_not_used(place_id: str, country: str, code: str) -> None:
    """These codes are reserved, not official ISO 3166-1 ones: they have no numeric code (P299)."""
    assert country_code_for(place_id, country) == code


@pytest.mark.parametrize(
    "place_id",
    ["Q3544425", "Q47837", "Q345204", "Q842810", "Q599897"],
    ids=["El Marsa", "Laayoune", "Dakhla", "Smara", "Boujdour"],
)
def test_places_in_western_sahara_take_its_code(place_id: str) -> None:
    """Owner, 24 Dec 2026 (#287: "Follow GOV.UK"): each is listed under Western Sahara, whose GOV.UK
    page covers it, and takes its code, EH (Wikidata Q6250, P297, read 24 Dec 2026)."""
    assert country_code_for(place_id, "Western Sahara") == "EH"


def test_every_override_is_a_listed_place_with_a_source() -> None:
    listed = {e[0]: e[1] for es in _json(DATA / "places.json")["places"].values() for e in es}
    overrides = _json(REPO / "tools/data/country-code-overrides.json")["overrides"]
    for row in overrides:
        assert listed[row["wikidata"]] == row["name"]
        assert row["source"].startswith("https://")
        assert row["code"] is None or re.fullmatch(r"[A-Z]{2}", row["code"])
        assert row["code"] is not None or row["reason"]


def test_a_place_in_no_listed_country_has_no_code() -> None:
    assert country_code_for("Q0", "Nowhere") is None


def _country_qids() -> list[str]:
    tool = _refresh_tool()
    return list(tool.countries(_json(DATA / "places.json")))


def _refresh_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "refresh_country_codes", REPO / "tools/refresh_country_codes.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(module)
    return module


def test_the_recording_is_what_the_live_test_asks_for() -> None:
    tool = _refresh_tool()
    recording = load_recording("wikidata", "country-codes")
    assert recording.request["query"] == tool.build_query(RECORDED_COUNTRIES)
    territories = tool.territories(
        tool.parse_results(recording.response["codes"]), _country_qids(), date.today()
    )
    assert recording.request["located_query"] == tool.build_located_query(
        list(territories), RECORDED_PLACES
    )


@pytest.mark.live
def test_live_wikidata_rewrites_the_recording() -> None:
    """Calls the real query service (never in make check) and rewrites the recording, dated today.

    Run by hand: `uv run pytest tests/data/test_country_codes.py -m live`.
    """
    import httpx

    tool = _refresh_tool()

    def ask(query: str) -> Any:
        answer = httpx.post(
            tool.SPARQL_URL,
            data={"query": query},
            headers={
                "User-Agent": tool.DEFAULT_USER_AGENT,
                "Accept": "application/sparql-results+json",
            },
            timeout=tool.TIMEOUT_SECONDS,
        )
        answer.raise_for_status()
        return answer.json()

    query = tool.build_query(RECORDED_COUNTRIES)
    codes = ask(query)
    territories = tool.territories(tool.parse_results(codes), _country_qids(), date.today())
    located_query = tool.build_located_query(list(territories), RECORDED_PLACES)
    recording = {
        "provider": "wikidata",
        "captured_at": date.today().isoformat(),
        "source": tool.SPARQL_URL,
        "request": {
            "method": "POST",
            "url": tool.SPARQL_URL,
            "query": query,
            "located_query": located_query,
        },
        "response": {"codes": codes, "located": ask(located_query)},
    }
    assert find_secrets(recording) == []
    Recording.model_validate(recording)
    path = BACKEND / "tests/recorded/wikidata/country-codes.json"
    path.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", "utf-8")
    assert recording["response"]
