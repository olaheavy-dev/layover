"""Words to one listed place, several, or none (build step 3, spec 6a). These read the real
committed place list and island list on purpose: the cases are the ones a traveller types."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.contract.place import TripPlace
from app.tools import place_match
from app.tools.place_match import (
    MorePlaces,
    NoPlace,
    OnePlace,
    PlaceAsk,
    SeveralPlaces,
    TooManyPlaces,
    WhichTown,
    about_place,
    match,
    trip_place,
)

_DATA = Path(place_match.__file__).parent.parent / "data"
ISLANDS = json.loads((_DATA / "trip_islands.json").read_text(encoding="utf-8"))["islands"]


def ask(name: str, country: str | None = None) -> list[PlaceAsk]:
    return [PlaceAsk(name=name, country=country)]


def one(name: str, country: str | None = None) -> place_match.Place:
    found = match(ask(name, country))
    assert isinstance(found, OnePlace), found
    return found.place


def several(*asks: PlaceAsk) -> list[tuple[str, str]]:
    found = match(list(asks))
    assert isinstance(found, SeveralPlaces), found
    return [(p.name, p.country) for p in found.places]


def test_a_name_with_its_country_is_one_place() -> None:
    assert (one("Lisbon", "Portugal").name, one("Lisbon", "Portugal").id) == ("Lisbon", "Q597")


def test_a_town_beats_the_district_that_has_its_name_as_an_alias() -> None:
    assert one("Lisbon").id == "Q597"


def test_barcelona_is_three_places() -> None:
    assert sorted(several(PlaceAsk(name="Barcelona"))) == [
        ("Barcelona", "Philippines"),
        ("Barcelona", "Spain"),
        ("Barcelona", "Venezuela"),
    ]


def test_two_named_places_are_both_offered() -> None:
    assert several(PlaceAsk(name="Lisbon"), PlaceAsk(name="Porto")) == [
        ("Lisbon", "Portugal"),
        ("Porto", "Portugal"),
    ]


def test_two_named_places_keep_the_order_they_were_asked_in() -> None:
    """Each name's places stay together, and only those that share a name are ordered by how
    well known they are."""
    balis = several(PlaceAsk(name="Bali"))
    assert several(PlaceAsk(name="Tenerife"), PlaceAsk(name="Bali")) == [
        ("Tenerife", "Spain"),
        *balis,
    ]
    assert several(PlaceAsk(name="Bali"), PlaceAsk(name="Tenerife")) == [
        *balis,
        ("Tenerife", "Spain"),
    ]


@pytest.mark.parametrize("code", ["DC", "D.C."])
def test_dc_offers_washington_first(code: str) -> None:
    assert several(PlaceAsk(name=code))[0] == ("Washington, D.C.", "United States")


@pytest.mark.parametrize("name", ["Ferizaj", "Uroševac"])
def test_a_kept_name_is_shown_and_wikidatas_still_finds_it(name: str) -> None:
    """Owner, 27 Dec 2026, "Keep Ferizaj"."""
    assert (one(name).id, one(name).name) == ("Q738901", "Ferizaj")


def test_pointe_a_pitre_stays_on_the_list() -> None:
    """Owner, 27 Dec 2026, "Keep it by name"."""
    assert one("Pointe-à-Pitre").id == "Q335322"


def test_a_video_game_name_is_not_miami() -> None:
    assert isinstance(match(ask("Vice City")), NoPlace)


def test_the_same_place_named_twice_is_one() -> None:
    found = match([PlaceAsk(name="Lisbon"), PlaceAsk(name="Lisbon", country="Portugal")])
    assert isinstance(found, OnePlace)


def test_new_york_is_the_city_because_the_state_cannot_be_chosen() -> None:
    assert one("New York").id == "Q60"


def test_bali_lists_indonesias_bali_once() -> None:
    countries = [country for _, country in several(PlaceAsk(name="Bali"))]
    assert countries.count("Indonesia") == 1
    found = match(ask("Bali", "Indonesia"))
    assert isinstance(found, OnePlace)
    assert found.place.id == "Q3125978"


def test_kos_is_the_island_and_not_kosovo() -> None:
    assert one("Kos").id == "Q187027"
    assert one("Kosovo").id == "Q1246"


@pytest.mark.parametrize("row", ISLANDS, ids=[r["island_id"] for r in ISLANDS])
def test_every_listed_island_matches_by_its_bare_name_or_is_among_the_choices(
    row: dict[str, str],
) -> None:
    name = next(p.name for p in place_match.places() if p.id == row["island_id"])
    found = match(ask(name))
    if isinstance(found, OnePlace):
        assert found.place.id == row["island_id"]
    else:
        assert isinstance(found, SeveralPlaces), found
        assert row["island_id"] in [p.id for p in found.places]


def test_victoria_has_too_many_matches_to_list() -> None:
    assert match(ask("Victoria")) == TooManyPlaces(name="Victoria")


def test_an_unlisted_place_is_unknown_and_no_ask_is_none() -> None:
    assert match(ask("Positano")) == NoPlace(reason="unknown")
    assert match([]) == NoPlace(reason="none")
    assert match(ask("  ")) == NoPlace(reason="none")


@pytest.mark.parametrize(("name", "kind"), [("Tuscany", "region"), ("Portugal", "country")])
def test_a_country_or_region_matches_but_cannot_be_a_trips_place(name: str, kind: str) -> None:
    place = one(name)
    assert trip_place(place) is None
    assert about_place(place).kind == kind


def chosen(name: str) -> TripPlace:
    place = trip_place(one(name))
    assert place is not None
    return place


@pytest.mark.parametrize(("name", "town"), [("Madeira", "Funchal"), ("Malta", "Valletta")])
def test_an_island_is_read_at_its_named_town(name: str, town: str) -> None:
    place = chosen(name)
    assert place.kind == "island"
    assert place.facts_at is not None
    assert place.facts_at.name == town


def test_a_city_state_is_a_town_at_its_own_position() -> None:
    place = chosen("Singapore")
    assert (place.kind, place.facts_at) == ("town", None)
    assert place.position is not None


def test_a_trip_place_carries_the_lists_country_name_and_its_code() -> None:
    place = chosen("Lisbon")
    assert (place.id, place.name, place.country, place.country_code, place.kind) == (
        "Q597",
        "Lisbon",
        "Portugal",
        "PT",
        "town",
    )
    assert place.position is not None
    assert (place.position.lat, place.position.lon) == (38.708, -9.139)


def test_an_island_the_list_gives_no_position_takes_the_island_lists() -> None:
    place = chosen("Kos")
    assert place.position is not None
    assert (place.position.lat, place.position.lon) == (36.8153, 27.1103)


def test_several_countries_ask_which_town_and_are_not_one_name() -> None:
    found = match([PlaceAsk(name="Spain"), PlaceAsk(name="Portugal")])
    assert found == WhichTown(("Spain", "Portugal"))


def test_more_places_than_one_question_holds_asks_for_one() -> None:
    names = ("Lisbon", "Barcelona", "Rome", "Paris")
    assert match([PlaceAsk(name=n) for n in names]) == MorePlaces()


def test_one_name_with_eight_matches_is_still_said_by_name() -> None:
    assert match([PlaceAsk(name="Porto"), PlaceAsk(name="Victoria")]) == TooManyPlaces("Victoria")


# The capitals named as their country is (#418), and the three islands (#491).
@pytest.mark.parametrize("name", ["San Marino", "Luxembourg"])
def test_a_country_s_name_alone_still_means_the_country(name: str) -> None:
    found = one(name)
    assert (found.kind, found.name) == ("country", name)
    assert trip_place(found) is None


@pytest.mark.parametrize(
    ("name", "place_id"),
    [
        ("City of San Marino", "Q1848"),
        ("Luxembourg City", "Q1842"),
        ("Djibouti City", "Q3604"),
    ],
)
def test_a_capital_named_as_its_country_is_its_own_place(name: str, place_id: str) -> None:
    assert one(name).id == place_id


@pytest.mark.parametrize("name", ["Rarotonga", "Aitutaki", "Niue"])
def test_a_trip_can_be_about_each_of_the_three_islands(name: str) -> None:
    place = trip_place(one(name))
    assert place is not None
    assert place.kind == "island"
    assert place.facts_at is not None


def test_a_trip_to_the_cook_islands_asks_for_a_town_that_has_an_answer() -> None:
    """The country can't be a trip's place, so a town or island is asked for; one answers."""
    assert trip_place(one("Cook Islands")) is None
    assert one("Rarotonga", "Cook Islands").country == "Cook Islands"


def test_the_three_bring_no_other_town_and_nassau_still_needs_no_question() -> None:
    listed = {
        (p.name, p.country)
        for p in place_match.places()
        if p.country in ("Cook Islands", "Niue", "Tokelau")
    }
    assert listed == {
        ("Aitutaki", "Cook Islands"),
        ("Cook Islands", "Cook Islands"),
        ("Niue", "Niue"),
        ("Rarotonga", "Cook Islands"),
        ("Tokelau", "Tokelau"),
    }
    assert one("Nassau").country == "The Bahamas"
