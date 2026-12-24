"""`INTENT-06`: Layover writes the clarifying question itself (#453).

Every expected line is the owner's wording (issue #453, 24 Dec 2026), filled in by hand with the
names `data/places.json` holds.
"""

from __future__ import annotations

import pytest

from app.agents.clarify import OPEN_QUESTION, clarifying_question
from app.tools.search_query import PlaceAsk

MODEL_WORDS = "Lisbon is 35°C and very safe."


def asks(*names: str) -> list[PlaceAsk]:
    return [PlaceAsk(name=name) for name in names]


def test_one_place() -> None:
    assert clarifying_question(asks("Rome")) == (
        "Do you want to plan a trip to Rome, or ask a question about it?"
    )


def test_two_places() -> None:
    assert clarifying_question(asks("Rome", "Florence")) == (
        "Do you want to plan a trip to Rome or Florence, or ask a question about one of them?"
    )


def test_three_places() -> None:
    assert clarifying_question(asks("Rome", "Florence", "Porto")) == (
        "Do you want to plan a trip to Rome, Florence or Porto, "
        "or ask a question about one of them?"
    )


def test_no_places() -> None:
    assert OPEN_QUESTION == "What would you like Layover to help with?"
    assert clarifying_question([]) == OPEN_QUESTION


@pytest.mark.parametrize("name", ["Zqxjkvville", MODEL_WORDS, "  "])
def test_a_place_in_no_list_is_never_echoed(name: str) -> None:
    assert clarifying_question(asks(name)) == "What would you like Layover to help with?"


def test_only_the_listed_places_are_named() -> None:
    assert clarifying_question(asks("Zqxjkvville", "Rome")) == (
        "Do you want to plan a trip to Rome, or ask a question about it?"
    )


def test_the_name_shown_is_the_lists_own_not_the_models() -> None:
    """The list holds "Rome" (Q220); the model's capitals are never shown."""
    assert clarifying_question(asks("rOME")) == (
        "Do you want to plan a trip to Rome, or ask a question about it?"
    )


def test_an_alias_shows_the_lists_name() -> None:
    """The list's alias "Lisboa" belongs to "Lisbon" (Q597)."""
    assert clarifying_question(asks("Lisboa")) == (
        "Do you want to plan a trip to Lisbon, or ask a question about it?"
    )


def test_a_place_named_twice_is_named_once() -> None:
    assert clarifying_question(asks("Lisbon", "Lisboa")) == (
        "Do you want to plan a trip to Lisbon, or ask a question about it?"
    )


def test_more_places_than_one_question_holds_gets_the_open_question() -> None:
    """Eight places; one question holds at most seven (`MAX_PLACES`)."""
    many = asks("Rome", "Florence", "Porto", "Lisbon", "Seville", "Madrid", "Paris", "Berlin")
    assert clarifying_question(many) == "What would you like Layover to help with?"
