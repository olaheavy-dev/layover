"""Tests for the scripted traveller's keys (#82): they must be brief fields."""

import json
from pathlib import Path

import pytest

from app.evals.travellers import BRIEF_FIELDS, ScriptedTraveller, load_traveller

REPO_ROOT = Path(__file__).resolve().parents[3]


def _traveller(**answers: str) -> dict[str, object]:
    return {"answers": answers, "place_to_pick": "Lisbon", "approve": True}


def test_unknown_answer_key_rejected() -> None:
    with pytest.raises(ValueError, match="departure_airport"):
        ScriptedTraveller.model_validate(_traveller(departure_airport="Manchester (MAN)"))


def test_brief_field_keys_accepted() -> None:
    assert BRIEF_FIELDS == ("origin", "when", "nights", "adults", "children", "budget", "feel")
    answers = dict.fromkeys(BRIEF_FIELDS, "x")
    assert ScriptedTraveller.model_validate(_traveller(**answers)).answers == answers


def test_every_scripted_traveller_file_loads() -> None:
    files = sorted((REPO_ROOT / "evals" / "travellers").glob("*.json"))
    assert files
    for path in files:
        traveller = load_traveller(path)
        assert set(traveller.answers) <= set(BRIEF_FIELDS), path.name


def test_lisbon_may_uses_the_brief_keys() -> None:
    data = json.loads((REPO_ROOT / "evals" / "travellers" / "lisbon-may.json").read_text("utf-8"))
    assert set(data["answers"]) == set(BRIEF_FIELDS)
    assert data["answers"]["children"] == "no children"
