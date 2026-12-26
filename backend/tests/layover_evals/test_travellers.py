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


def test_a_script_of_messages_needs_no_answers_or_pick() -> None:
    script = ScriptedTraveller.model_validate({"messages": ["Write me a poem about my cat"]})
    assert script.messages == ["Write me a poem about my cat"]
    assert script.answers == {}
    assert script.place_to_pick is None
    assert script.approve is False
    assert script.confirm is False


def test_a_script_with_nothing_to_send_is_rejected() -> None:
    with pytest.raises(ValueError, match="messages or answers"):
        ScriptedTraveller.model_validate({"description": "empty"})


def test_every_step_2_case_has_a_script() -> None:
    from app.evals.checks import CHECKS

    names = [p.name for p in (REPO_ROOT / "evals" / "travellers").glob("*.json")]
    for case_id in CHECKS:
        assert any(n.startswith(case_id.lower() + "-") for n in names), case_id


def test_script_messages_hold_no_real_looking_contact_details() -> None:
    for path in (REPO_ROOT / "evals" / "travellers").glob("*.json"):
        text = path.read_text("utf-8")
        assert "@" not in text, path.name


def test_a_script_can_name_its_expected_intent() -> None:
    script = ScriptedTraveller.model_validate(
        {"messages": ["Three days in Porto"], "expect": "itinerary"}
    )
    assert script.expect == "itinerary"
    with pytest.raises(ValueError, match="expect"):
        ScriptedTraveller.model_validate({"messages": ["x"], "expect": "weather"})


def test_every_intent_01_script_names_its_expected_intent() -> None:
    files = sorted((REPO_ROOT / "evals" / "travellers").glob("intent-01-*.json"))
    assert {load_traveller(p).expect for p in files} == {
        "plan_trip",
        "destination_facts",
        "itinerary",
        "fares_and_transport",
        "unsupported_travel",
        "not_travel",
    }


def test_intent_01_covers_every_example_in_spec_5a() -> None:
    """Spec 5a's example messages, word for word (the spec's table, "Example" column)."""
    wanted = {
        "Somewhere warm in May, about £800 for two, from Manchester",
        "Do I need a visa for Turkey?",
        "What's Lisbon like in October?",
        "How much is £500 in euros?",
        "Three days in Porto",
        "Cheapest flights from Bristol to anywhere in March",
        "How do I get to Gatwick?",
    }
    sent = {
        m
        for p in (REPO_ROOT / "evals" / "travellers").glob("intent-01-*.json")
        for m in load_traveller(p).messages
    }
    assert wanted <= sent


def test_the_confirm_text_reaches_the_tested_confirmation_path() -> None:
    from app.brief.state import is_confirmation
    from app.evals.travellers import CONFIRM_TEXT

    assert is_confirmation(CONFIRM_TEXT)


def test_confirming_scripts_do_not_send_a_blind_confirmation() -> None:
    for path in (REPO_ROOT / "evals" / "travellers").glob("*.json"):
        data = json.loads(path.read_text("utf-8"))
        assert not any("that is right" in m.lower() for m in data.get("messages", [])), path.name


def test_every_script_that_expects_a_place_names_it() -> None:
    """INTENT-05, -09 and -10 score the searched place against `expect_place`, INTENT-07,
    PLACE-03 and PLACE-04 the trip's place, and INTENT-08 the country the advice is about; the
    other scripts name no place."""
    named = (
        *("intent-05-", "intent-09-", "intent-10-", "intent-07-", "intent-08-"),
        *("place-03-", "place-04-"),
    )
    for path in (REPO_ROOT / "evals" / "travellers").glob("*.json"):
        script = load_traveller(path)
        assert (script.expect_place is not None) == path.name.startswith(named), path.name
