"""`INTENT-06`: Layover writes the clarifying question itself (#453).

Every expected line is the owner's wording (issue #453, 24 Dec 2026), filled in by hand with the
names `data/places.json` holds. Code reads the places from the traveller's message, and only
when the whole message is a list of them.
"""

from __future__ import annotations

import time

import pytest

from app.agents.clarify import _MOST_PIECES, _SEPARATOR, clarifying_question, places_in
from app.tools.place_match import places

OPEN = "What would you like Layover to help with?"
_NEW_WORDS = """
lakeside riverside oceanside hillside vineyard marina woodland bay mission normal panorama uptown
"""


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
        # A separator inside a listed name is part of the name.
        ("Trinidad and Tobago or Barbados", both("Trinidad and Tobago", "Barbados")),
        ("Barbados or Trinidad and Tobago", both("Barbados", "Trinidad and Tobago")),
        ("Trinidad & Tobago or Barbados", both("Trinidad and Tobago", "Barbados")),
        ("Antigua and Barbuda or Barbados", both("Antigua and Barbuda", "Barbados")),
        ("Bosnia and Herzegovina or Croatia", both("Bosnia and Herzegovina", "Croatia")),
        # Both are towns, so these are two places, not a place and where it is.
        ("Seville, Madrid", both("Seville", "Madrid")),
        ("Florence, Venice", both("Florence", "Venice")),
        # Accepted: the list has Oregon as a town only.
        ("Portland, Oregon", both("Portland", "Oregon")),
        # The list's names are "The Bahamas" and "The Gambia".
        ("Bahamas or Barbados", both("The Bahamas", "Barbados")),
        ("Gambia or Senegal", both("The Gambia", "Senegal")),
        ("Rome & Florence", both("Rome", "Florence")),
        ("Rome versus Florence", both("Rome", "Florence")),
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
        # A town in the Philippines is called Mexico, and one in the United States Jamaica.
        "Cancun, Mexico",
        "Kingston, Jamaica",
        "Orlando, Florida",
        "Trinidad & Tobago",
        # Ordinary words that are also towns.
        *(f"{word} or Rome" for word in _NEW_WORDS.split()),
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
        # A country the place was listed under before #287 still says where it is.
        "Yalta, Russia",
        "Dakhla, Morocco",
        "Gilo, Israel",
    ],
)
def test_anything_else_gets_the_open_question(message: str) -> None:
    assert clarifying_question(message) == OPEN


@pytest.mark.parametrize("piece", ["a,", "Rome,", "and "])
def test_a_long_list_is_quick(piece: str) -> None:
    """A message holds at most 4,000 characters. Trying every run took 19 seconds for 800."""
    clarifying_question("Rome or Florence?")  # reads the list of places once
    start = time.perf_counter()
    clarifying_question(piece * (4_000 // len(piece)))
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize("piece", ["from to ", "from Rome, ", "out of Peru and "])
def test_places_in_a_long_message_is_quick(piece: str) -> None:
    places_in("Is Peru safe?")  # reads the list of places once
    start = time.perf_counter()
    places_in(piece * (4_000 // len(piece)))
    assert time.perf_counter() - start < 2


def test_no_listed_name_has_more_pieces_than_are_joined() -> None:
    """The longest is "Dadra and Nagar Haveli and Daman and Diu": four pieces."""
    pieces = max(len(_SEPARATOR.split(place.name)[::2]) for place in places())
    assert pieces == _MOST_PIECES


@pytest.mark.parametrize(
    ("message", "names"),
    [
        ("Is it safe to fly to Lisbon right now?", ["Lisbon"]),
        ("is it safe in lisbon?", []),  # round 3: a lower-case town asks
        ("Do I need a visa for the Netherlands or New Zealand?", ["Netherlands", "New Zealand"]),
        ("Is the USA safe?", ["USA"]),
        ("Is it safe to go to Nice?", ["Nice"]),
        # Ordinary words that are also places' names.
        ("Can I get my medication through security on the way there?", []),
        ("Is there a risk of strikes, or is it nice and safe?", []),
        ("Is it safe for a man travelling alone in March?", []),
        ("Write me a poem about danger", []),
        # A place is written where a place is (round 1 of the gate's review).
        ("Is the metro safe at night?", []),
        ("Is it safe to fly on Delta?", []),
        ("Is the bus to the temple safe?", []),
        ("Is it safe to fly to the usa?", ["usa"]),
        ("Are the Canary Islands safe?", ["Canary Islands"]),
        ("Is Nice safe to fly to?", ["Nice"]),
        ("Rome, Italy: is it safe?", ["Italy"]),
        # Where the traveller leaves from is not the place they ask about.
        ("Is it safe to fly from Rome to Sharm?", []),
        # Only until the sentence ends.
        ("I fly from Leeds. Is Peru safe?", ["Peru"]),
        ("i fly from leeds! is peru dangerous?", ["peru"]),
        ("Is it safe to fly from Rome, Italy or Peru?", []),
        # A full stop in a short form does not end it.
        ("Is it safe to fly from St. Petersburg, Russia to Sharm?", []),
        ("I'm flying from the U.S. and Canada to Sharm, is it safe?", []),
        ("I fly from the UK. Is Peru safe?", ["Peru"]),
        ("Is it safe to fly from London to Peru?", ["Peru"]),
        # Round 3: a lower-case name counts only for a country, a reviewed name or a short form.
        ("Is it safe to fly in hurricane season?", []),
        ("Are scams common in metro stations?", []),
        ("Is it safe to go to church, since it's late?", []),
        ("Is it safe to travel to holland?", ["holland"]),
        # A name followed by another capitalised word is part of that word's name.
        ("Is it safe to go to Temple Bar?", []),
        ("Is it safe in Metro Centre?", []),
        ("Is it safe to go to Jordan Aviation?", []),
        # Nothing between "from", "out of" or "between" and the next "to" counts.
        ("Is it safe to fly from Paris, France to NYC?", []),
        ("Is it safe to fly from Rome, Italy to Sharm?", []),
        ("Is it safe to fly from Peru and Bolivia to Sharm?", []),
        ("Is it safe to fly out of Kenya to Sharm?", []),
        ("Is it safe to travel between Thailand and Laos?", []),
        ("Is it safe to travel from Thailand to Laos?", ["Laos"]),
        ("Is it safe to fly to Malta?", ["Malta"]),
        ("Is it safe to fly to Morocco?", ["Morocco"]),
        ("Is it safe to fly to The Gambia?", ["The Gambia"]),
        ("Is it safe to fly to Rome?", ["Rome"]),
        ("Is it safe to fly to Nice?", ["Nice"]),
        # A short form or a reviewed name may open the message, as a country's name does.
        ("USA entry requirements", ["USA"]),
        ("Holland travel advice", ["Holland"]),
    ],
)
def test_places_named_in_a_sentence(message: str, names: list[str]) -> None:
    assert places_in(message) == names
