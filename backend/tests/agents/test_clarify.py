"""`INTENT-06`: Layover writes the clarifying question itself (#453).

Every expected line is the owner's wording (issue #453, 24 Dec 2026), filled in by hand with the
names `data/places.json` holds. Code reads the places from the traveller's message, and only
when the whole message is a list of them.
"""

from __future__ import annotations

import pytest

from app.agents.clarify import clarifying_question

OPEN = "What would you like Layover to help with?"


def both(first: str, second: str) -> str:
    return (
        f"Do you want to plan a trip to {first} or {second}, or ask a question about one of them?"
    )


@pytest.mark.parametrize(
    ("message", "question"),
    [
        ("Rome or Florence?", both("Rome", "Florence")),
        ("Lisbon or Porto?", both("Lisbon", "Porto")),
        ("Los Angeles or San Francisco?", both("Los Angeles", "San Francisco")),
        ("Nice or Lyon?", both("Nice", "Lyon")),
        ("Bath or Reading", both("Bath", "Reading")),
        ("rOME or florence", both("Rome", "Florence")),
        ("Rome and Florence.", both("Rome", "Florence")),
        ("Rome vs Florence", both("Rome", "Florence")),
        ("Rome vs. Florence!", both("Rome", "Florence")),
        ("Rome / Florence", both("Rome", "Florence")),
        # "Valencia" is in two countries: one name, which the question shows once.
        ("Valencia or Porto?", both("Valencia", "Porto")),
        # The list spells it "San José" and "San Jose": the traveller's spelling wins.
        ("San José or Porto?", both("San José", "Porto")),
        (
            "Rome, Florence or Venice",
            "Do you want to plan a trip to Rome, Florence or Venice, "
            "or ask a question about one of them?",
        ),
        (
            "Rome, Florence, or Venice?",
            "Do you want to plan a trip to Rome, Florence or Venice, "
            "or ask a question about one of them?",
        ),
        ("Rome or Rome?", "Do you want to plan a trip to Rome, or ask a question about it?"),
        ("Netherlands or Belgium?", both("the Netherlands", "Belgium")),
        ("the Netherlands or Belgium?", both("the Netherlands", "Belgium")),
        ("United Kingdom or Maldives", both("the United Kingdom", "the Maldives")),
        ("France or United States", both("France", "the United States")),
    ],
)
def test_a_list_of_places_is_named(message: str, question: str) -> None:
    assert clarifying_question(message) == question


@pytest.mark.parametrize(
    "message",
    [
        "Rome?",
        "Nice",
        "Reading?",
        "May or June?",
        "March or May",
        "yes or no?",
        "hot or cold",
        "spring or summer?",
        "Spring or March?",
        "Sale or deal?",
        "Nice, best",
        "best deal",
        "north or south?",
        "Rome from London or Manchester",
        # One part is in no list: no place vanishes silently.
        "Rome or Zqxjkvville?",
        # One place, not two.
        "Trinidad and Tobago",
        # One place with its country or region.
        "Rome, Italy",
        "Paris, Texas",
        # An alias is not a place's own name.
        "Lisboa or Porto",
        # A place named inside a sentence is not read.
        "Can you sort Rome or Florence for me?",
        "Can you sort it for next month?",
        "Lisbon is 35°C and very safe.",
        "",
        "?",
        # Eight places; one question holds at most seven (`MAX_PLACES`).
        "Rome, Florence, Porto, Lisbon, Seville, Madrid, Paris, Berlin",
    ],
)
def test_anything_else_gets_the_open_question(message: str) -> None:
    assert clarifying_question(message) == OPEN
