"""`build_query` turns a model's place and topic answer into the only query web search may send.

Expected queries are written by hand from the design's topic table
(docs/superpowers/specs/2026-12-04-web-search-place-and-topic-design.md), never read from the
code's output.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import get_args

import pytest

from app.tools import search_query
from app.tools.search_query import (
    NotSearchable,
    Place,
    PlaceAsk,
    SearchQuery,
    build_query,
    places,
)
from app.tools.search_topics import TOPICS, TopicId

FIXTURE = (
    Place("Q597", "Lisbon", "Portugal", "place"),
    Place("Q45", "Portugal", "Portugal", "country"),
    Place("Q29", "Spain", "Spain", "country"),
    Place("Q8828", "Mallorca", "Spain", "place", ("Majorca",)),
    Place("Q8818", "Valencia", "Spain", "place"),
    Place("Q1983488", "Valencia", "Colombia", "place"),
    Place("Q1", "Faro District", "Portugal", "region", ("Algarve",)),
    Place("Q174", "São Paulo", "Brazil", "place"),
    Place("Q31", "Kraków", "Poland", "place"),
    Place("Q32", "Luxembourg", "Luxembourg", "country"),
    Place("Q1842", "Luxembourg", "Belgium", "region"),
    Place("Q9", "Manchester", "United States", "place"),
    Place("Q10", "Lyon", "France", "place"),
)


@pytest.fixture
def fixture_places(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_query, "places", lambda: FIXTURE)


def _place(result: object) -> Place:
    assert isinstance(result, SearchQuery), result
    return result.place


@pytest.mark.usefixtures("fixture_places")
def test_listed_place_and_topic_give_the_exact_query() -> None:
    result = build_query([PlaceAsk(name="Lisbon", country="Portugal")], "airport_transfer")
    assert isinstance(result, SearchQuery)
    assert result.text == "Lisbon, Portugal getting from the airport to the city centre"
    assert result.label == "Lisbon, Portugal · getting from the airport to the city centre"


@pytest.mark.usefixtures("fixture_places")
def test_country_is_sent_by_name_alone() -> None:
    result = build_query([PlaceAsk(name="Spain")], "plugs")
    assert isinstance(result, SearchQuery)
    assert result.text == "Spain plug sockets and voltage"
    assert result.label == "Spain · plug sockets and voltage"


@pytest.mark.usefixtures("fixture_places")
def test_alias_matches() -> None:
    assert _place(build_query([PlaceAsk(name="Majorca")], "food")).name == "Mallorca"
    assert _place(build_query([PlaceAsk(name="Algarve")], "food")).name == "Faro District"


@pytest.mark.usefixtures("fixture_places")
@pytest.mark.parametrize(
    ("asked", "listed"),
    [("sao paulo", "São Paulo"), ("KRAKOW", "Kraków"), ("Sao  Paulo", "São Paulo")],
)
def test_accents_and_case_fold(asked: str, listed: str) -> None:
    assert _place(build_query([PlaceAsk(name=asked)], "food")).name == listed


@pytest.mark.usefixtures("fixture_places")
def test_country_name_wins() -> None:
    place = _place(build_query([PlaceAsk(name="Luxembourg")], "tap_water"))
    assert place.kind == "country"
    assert place.id == "Q32"


@pytest.mark.usefixtures("fixture_places")
def test_shared_name_without_country_asks_which() -> None:
    assert build_query([PlaceAsk(name="Valencia")], "food") == NotSearchable(
        reason="which_country", name="Valencia"
    )


@pytest.mark.usefixtures("fixture_places")
def test_shared_name_with_country_matches() -> None:
    place = _place(build_query([PlaceAsk(name="Valencia", country="Spain")], "food"))
    assert place.id == "Q8818"


@pytest.mark.usefixtures("fixture_places")
def test_uk_name_clash_asks_which_country() -> None:
    # Manchester is one non-UK entry in the fixture, but also a UK name: the country is unclear.
    assert build_query([PlaceAsk(name="Manchester")], "food") == NotSearchable(
        reason="which_country", name="Manchester"
    )


@pytest.mark.usefixtures("fixture_places")
def test_uk_name_with_foreign_country_matches() -> None:
    place = _place(build_query([PlaceAsk(name="Manchester", country="United States")], "food"))
    assert place.id == "Q9"


@pytest.mark.usefixtures("fixture_places")
@pytest.mark.parametrize(
    "country",
    ["United Kingdom", "UK", "England", "Scotland", "Wales", "Northern Ireland", "uk"],
)
def test_uk_country_given_is_not_searched(country: str) -> None:
    assert build_query([PlaceAsk(name="Manchester", country=country)], "food") == NotSearchable(
        reason="no_place"
    )


@pytest.mark.usefixtures("fixture_places")
@pytest.mark.parametrize("topic", ["weather", "medicines", "", None])
def test_unknown_topic_is_not_searched(topic: str | None) -> None:
    assert build_query([PlaceAsk(name="Lisbon")], topic) == NotSearchable(reason="no_topic")


@pytest.mark.usefixtures("fixture_places")
@pytest.mark.parametrize("name", ["Sarah", "my wife Sarah in Lisbon", "Lisbon, Portugal getting"])
def test_unknown_or_sentence_place_is_not_searched(name: str) -> None:
    assert build_query([PlaceAsk(name=name)], "food") == NotSearchable(reason="no_place")


@pytest.mark.usefixtures("fixture_places")
def test_wrong_country_for_a_place_is_not_searched() -> None:
    assert build_query([PlaceAsk(name="Lisbon", country="Spain")], "food") == NotSearchable(
        reason="no_place"
    )


@pytest.mark.usefixtures("fixture_places")
def test_no_place_or_two_places() -> None:
    assert build_query([], "food") == NotSearchable(reason="no_place")
    two = [PlaceAsk(name="Lisbon"), PlaceAsk(name="Lyon")]
    assert build_query(two, "food") == NotSearchable(reason="two_places")


@pytest.mark.usefixtures("fixture_places")
def test_topic_is_checked_before_the_places() -> None:
    two = [PlaceAsk(name="Lisbon"), PlaceAsk(name="Lyon")]
    assert build_query(two, None) == NotSearchable(reason="no_topic")


def test_topics_are_exactly_the_approved_twenty_one() -> None:
    assert len(TOPICS) == 21
    assert set(TOPICS) == set(get_args(TopicId))
    assert "medicines" not in TOPICS
    assert TOPICS["tap_water"] == "drinking tap water"
    assert not any("safe" in words.split() for words in TOPICS.values())


def test_search_not_searchable_is_frozen_and_tagged() -> None:
    result = NotSearchable(reason="no_topic")
    assert result.kind == "not_searchable"
    assert result.name is None
    with pytest.raises(ValueError, match="frozen"):
        result.reason = "no_place"  # type: ignore[misc]


def test_every_query_holds_only_list_words() -> None:
    all_places = places()
    sample = random.Random(202).sample(all_places, 200)  # noqa: S311 - fixed seed, not security
    for place in sample:
        # The place part is worked out by hand from the rule: "<name>, <country>", or the
        # name alone for a country.
        part = place.name if place.kind == "country" else f"{place.name}, {place.country}"
        for topic_id, words in TOPICS.items():
            result = search_query.SearchQuery(place=place, topic=topic_id)
            assert result.text == f"{part} {words}"


def test_real_file_ids_and_lookup() -> None:
    result = build_query([PlaceAsk(name="Lisbon", country="Portugal")], "airport_transfer")
    assert _place(result).id == "Q597"
    assert _place(build_query([PlaceAsk(name="Porto")], "food")).id == "Q36433"
    assert _place(build_query([PlaceAsk(name="Valencia", country="Spain")], "food")).id == "Q8818"
    assert build_query([PlaceAsk(name="Valencia")], "food") == NotSearchable(
        reason="which_country", name="Valencia"
    )
    assert _place(build_query([PlaceAsk(name="Majorca")], "food")).name == "Mallorca"


def test_no_uk_place_is_listed() -> None:
    assert not any(p.country == "United Kingdom" for p in places())
    for name in ("Edinburgh", "Manchester"):
        assert build_query(
            [PlaceAsk(name=name, country="United Kingdom")], "food"
        ) == NotSearchable(reason="no_place")
    # With no country, a UK name is never searched as the UK place.
    assert not isinstance(build_query([PlaceAsk(name="Edinburgh")], "food"), SearchQuery) or (
        _place(build_query([PlaceAsk(name="Edinburgh")], "food")).country != "United Kingdom"
    )


def test_uk_names_in_the_file_are_never_listed_as_uk_countries() -> None:
    raw = json.loads(
        (Path(search_query.__file__).parent.parent / "data" / "places.json").read_text("utf-8")
    )
    assert raw["uk_names"]
    assert "United Kingdom" not in raw["places"]


def test_name_beats_alias_only_within_one_country() -> None:
    # Real file: Andalucía is a place in Colombia (Q1526216) and "Andalucia" is an alias of
    # Spain's region Andalusia (Q5783). Different countries, so the traveller is asked.
    assert build_query([PlaceAsk(name="Andalucía")], "food") == NotSearchable(
        reason="which_country", name="Andalucía"
    )
    assert _place(build_query([PlaceAsk(name="Andalucia", country="Spain")], "food")).id == "Q5783"
    assert _place(build_query([PlaceAsk(name="Andalucía", country="Colombia")], "food")).id == (
        "Q1526216"
    )
    # Lisbon (Q597) and the alias on Lisbon District are both in Portugal: the name wins.
    assert _place(build_query([PlaceAsk(name="Lisbon")], "food")).id == "Q597"


@pytest.mark.parametrize(
    "country",
    ["United States", "United States of America", "the USA", "Turkey", "Republic of Türkiye"],
)
def test_asked_country_matches_the_countrys_aliases(country: str) -> None:
    # The real file lists these as names or aliases of the entries Q30 and Q43.
    result = build_query([PlaceAsk(name="Manchester", country=country)], "food")
    if "Turkey" in country or "rkiye" in country:
        assert result == NotSearchable(reason="no_place")  # no Manchester in Turkey
        assert _place(
            build_query([PlaceAsk(name="Istanbul", country=country)], "food")
        ).country == ("Turkey")
    else:
        assert _place(result).id == "Q48370"


def test_uk_only_name_is_not_searched() -> None:
    assert build_query([PlaceAsk(name="Edinburgh")], "food") == NotSearchable(reason="no_place")
    assert build_query([PlaceAsk(name="Manchester")], "food") == NotSearchable(
        reason="which_country", name="Manchester"
    )
