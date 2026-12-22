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

from tests.recorded_check import Recording, find_secrets, load_recording

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
DATA = BACKEND / "src/app/data"
# A few countries, enough to show each rule: Portugal, the United Kingdom, the Kingdom of Denmark
# (the code of the part that shares its capital), Singapore and two with no code.
RECORDED_COUNTRIES = ["Q45", "Q145", "Q756617", "Q334", "Q37362", "Q165783"]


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
    rows = tool.parse_results(load_recording("wikidata", "country-codes").response)
    document = _json(DATA / "country_codes.json")
    found = tool.resolve(rows, RECORDED_COUNTRIES, date.today())
    assert found == {q: document["codes"][q] for q in RECORDED_COUNTRIES if q in document["codes"]}
    assert found["Q145"] == "GB"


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


@pytest.mark.live
def test_live_wikidata_rewrites_the_recording() -> None:
    """Calls the real query service (never in make check) and rewrites the recording, dated today.

    Run by hand: `uv run pytest tests/data/test_country_codes.py -m live`.
    """
    import httpx

    tool = _refresh_tool()
    query = tool.build_query(RECORDED_COUNTRIES)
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
    recording = {
        "provider": "wikidata",
        "captured_at": date.today().isoformat(),
        "source": tool.SPARQL_URL,
        "request": {"method": "POST", "url": tool.SPARQL_URL, "query": query},
        "response": answer.json(),
    }
    assert find_secrets(recording) == []
    Recording.model_validate(recording)
    path = BACKEND / "tests/recorded/wikidata/country-codes.json"
    path.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", "utf-8")
    assert recording["response"]
