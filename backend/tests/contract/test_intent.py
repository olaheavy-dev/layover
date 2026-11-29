"""Tests for the intent result and the departure (contract/intent.py).

Expected failure before the module exists: `app.contract.intent` cannot be imported.
"""

import pytest
from pydantic import ValidationError

from app.contract.intent import Departure, IntentResult


def test_confident_result_names_an_intent() -> None:
    result = IntentResult(intent="plan_trip", confident=True)
    assert result.clarifying_question is None
    with pytest.raises(ValidationError):
        IntentResult(intent=None, confident=True)


def test_unsure_result_needs_a_question() -> None:
    result = IntentResult(intent=None, confident=False, clarifying_question="Which place?")
    assert result.intent is None
    with pytest.raises(ValidationError):
        IntentResult(intent=None, confident=False)
    with pytest.raises(ValidationError):
        IntentResult(intent=None, confident=False, clarifying_question="  ")
    # An unsure result names no intent: it would be a guess.
    with pytest.raises(ValidationError):
        IntentResult(intent="plan_trip", confident=False, clarifying_question="Which place?")


def test_unknown_intent_rejected() -> None:
    with pytest.raises(ValidationError):
        IntentResult.model_validate({"intent": "book_a_taxi", "confident": True})


def test_airport_departure_has_one_code() -> None:
    Departure(kind="airport", codes=["MAN"], label="Manchester (MAN)")
    with pytest.raises(ValidationError):
        Departure(kind="airport", codes=["LHR", "LGW"], label="London")
    with pytest.raises(ValidationError):
        Departure(kind="airport", codes=[], label="Manchester")


def test_city_group_has_two_or_more_codes() -> None:
    group = Departure(kind="city_group", codes=["LHR", "LGW", "STN"], label="Any London airport")
    assert group.codes == ["LHR", "LGW", "STN"]
    with pytest.raises(ValidationError):
        Departure(kind="city_group", codes=["LHR"], label="Any London airport")
    with pytest.raises(ValidationError):
        Departure(kind="city_group", codes=[], label="Any London airport")


def test_codes_are_iata_shaped() -> None:
    with pytest.raises(ValidationError):
        Departure(kind="airport", codes=["man"], label="Manchester")
    with pytest.raises(ValidationError):
        Departure(kind="airport", codes=["MANC"], label="Manchester")
