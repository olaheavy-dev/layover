"""`build_query` turns a model's place and topic answer into the only query web search may send.

Expected queries are written by hand from the design's topic table
(docs/superpowers/specs/2026-12-04-web-search-place-and-topic-design.md), never read from the
code's output.
"""

from __future__ import annotations

import json
import random
import re
from datetime import date
from pathlib import Path
from typing import get_args

import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from app.tools import search_query
from app.tools.folding import fold
from app.tools.search_query import (
    NotSearchable,
    Place,
    PlaceAsk,
    SearchQuery,
    build_query,
    places,
)
from app.tools.search_topics import TOPICS, TopicId
from tests.app_start import app_started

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
    # The United Kingdom as the refresh now lists it (decision 0023): a country entry and its
    # places.
    Place(
        "Q145",
        "United Kingdom",
        "United Kingdom",
        "country",
        ("Britain", "G B", "Great Britain", "U K", "the UK", "the United Kingdom"),
    ),
    # "UK" is an alias of India's Uttarakhand here, and not of the UK entry. The refresh of 14 Dec
    # 2026 had this alias; Wikidata dropped it by 21 Dec 2026, so the fixture keeps it.
    Place("Q1499", "Uttarakhand", "India", "region", ("UK",)),
    Place("Q18125", "Manchester", "United Kingdom", "place"),
    Place("Q23436", "Edinburgh", "United Kingdom", "place"),
    Place("Q10690", "Cardiff", "United Kingdom", "place"),
    Place("Q25", "Wales", "United Kingdom", "region"),
    Place("Q10", "Lyon", "France", "place"),
    # As in the real file: "Bali" is an alias of Taiwan's Bali District, which comes first in file
    # order, and the own name of Indonesia's region.
    Place("Q11", "Bali District", "Taiwan", "region", ("Bali",)),
    Place("Q12", "Bali", "Indonesia", "region"),
)


@pytest.fixture
def fixture_places(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fixture places (#211): a refresh of the real file cannot change these tests.

    Tests without this fixture read the real file on purpose (the "real file" tests below).
    """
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
def test_uk_and_us_manchester_asks_which_country() -> None:
    # Decision 0023, owner: "Ask which country (Recommended)": Manchester is listed in the UK
    # and in the US.
    assert build_query([PlaceAsk(name="Manchester")], "food") == NotSearchable(
        reason="which_country", name="Manchester"
    )


@pytest.mark.usefixtures("fixture_places")
def test_a_uk_only_name_is_searched_in_the_uk() -> None:
    result = build_query([PlaceAsk(name="Edinburgh")], "food")
    assert isinstance(result, SearchQuery)
    assert result.place.id == "Q23436"
    assert result.text == "Edinburgh, United Kingdom local food specialities"


@pytest.mark.usefixtures("fixture_places")
def test_uk_name_with_foreign_country_matches() -> None:
    place = _place(build_query([PlaceAsk(name="Manchester", country="United States")], "food"))
    assert place.id == "Q9"


@pytest.mark.usefixtures("fixture_places")
@pytest.mark.parametrize(
    "country",
    [
        "United Kingdom",
        "UK",
        "England",
        "Scotland",
        "Wales",
        "Northern Ireland",
        "uk",
        "Great Britain",
    ],
)
def test_uk_nation_given_as_country_finds_the_uk_place(country: str) -> None:
    # "Cardiff, Wales", "Edinburgh, Scotland": a traveller who names a UK nation means the
    # United Kingdom.
    for name, place_id in (("Cardiff", "Q10690"), ("Manchester", "Q18125")):
        assert _place(build_query([PlaceAsk(name=name, country=country)], "food")).id == place_id


@pytest.mark.usefixtures("fixture_places")
def test_a_uk_nation_as_the_name_is_searched_as_a_region() -> None:
    assert _place(build_query([PlaceAsk(name="Wales")], "food")).id == "Q25"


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
        # name alone for a country. Each query goes through build_query, asked with the
        # entry's own name and country.
        part = place.name if place.kind == "country" else f"{place.name}, {place.country}"
        for topic_id, words in TOPICS.items():
            result = build_query([PlaceAsk(name=place.name, country=place.country)], topic_id)
            if isinstance(result, NotSearchable):
                continue  # two entries share the name in one country: nothing is sent
            assert result.place in all_places
            if result.place == place:  # else a same-named entry won (a country's own name)
                assert result.text == f"{part} {words}"


ADVERSARIAL_NAMES = [
    "a@b.com",
    "my email is a@b.com",
    "+44 7700 900123",
    "Sarah",
    "I'm Sarah, diabetic",
    "my wife Sarah in Lisbon",
    "Is Lisbon rainy in May for 2 of us flying from Manchester?",
    "Lisbon in May",
    "Lisbon, Portugal getting from the airport",
    "LHR",
    "insulin",
    "",
    "   ",
]
ADVERSARIAL_TOPICS = [*TOPICS, "taxis in Lisbon for Sarah", "insulin", "weather", "", None]


@pytest.mark.parametrize("name", ADVERSARIAL_NAMES)
@pytest.mark.parametrize("country", [None, "Portugal", "Sarah", "a@b.com"])
def test_build_query_returns_a_list_entry_or_nothing_for_any_input(
    name: str, country: str | None
) -> None:
    """Whatever the model returns, a query is a list entry plus a listed topic, or nothing."""
    all_places = set(places())
    for topic in ADVERSARIAL_TOPICS:
        result = build_query([PlaceAsk(name=name, country=country)], topic)
        if isinstance(result, NotSearchable):
            continue
        assert result.place in all_places
        assert result.topic in TOPICS
        assert "@" not in result.text
        assert "Sarah" not in result.text


@pytest.mark.usefixtures("fixture_places")
def test_a_hand_made_query_with_an_unlisted_place_is_refused() -> None:
    sneaky = Place("Q597", "I'm Sarah, diabetic", "Lisbon", "place")
    with pytest.raises(ValueError, match="not on the place list"):
        SearchQuery(place=sneaky, topic="taxis")


@pytest.mark.usefixtures("fixture_places")
def test_a_hand_made_query_with_an_unlisted_topic_is_refused() -> None:
    with pytest.raises(ValueError, match="not on the topic list"):
        SearchQuery(place=FIXTURE[0], topic="taxis for Sarah")


@pytest.mark.usefixtures("fixture_places")
def test_a_listed_place_and_topic_can_be_made_directly() -> None:
    made = SearchQuery(place=FIXTURE[0], topic="taxis")
    assert made.text == "Lisbon, Portugal taxis and ride apps"


@pytest.mark.usefixtures("fixture_places")
def test_which_country_names_the_entry_called_that_not_the_first_alias_match() -> None:
    # Bali District (Taiwan) only has "Bali" as an alias; Bali (Indonesia) is called "Bali".
    assert build_query([PlaceAsk(name="bali")], "food") == NotSearchable(
        reason="which_country", name="Bali"
    )


@pytest.mark.parametrize("field", ["name", "country"])
def test_place_ask_fields_are_at_most_100_characters(field: str) -> None:
    fields = {"name": "Lisbon", field: "x" * 100}
    assert getattr(PlaceAsk(**fields), field) == "x" * 100
    with pytest.raises(ValidationError):
        PlaceAsk(**{**fields, field: "x" * 101})


def test_the_committed_file_records_its_source() -> None:
    raw = json.loads(
        (Path(search_query.__file__).parent.parent / "data" / "places.json").read_text("utf-8")
    )
    source = raw["source"]
    assert source["name"] == "Wikidata"
    assert source["url"] == "https://query-next.wikidata.org/sparql"
    assert source["licence"] == "CC0"
    assert date.fromisoformat(source["downloaded"]) <= date.today()
    for name in ("# countries", "# regions", "# settlements", "# islands"):
        assert name in source["query"]
    assert "SELECT" in source["query"]


def test_the_file_is_read_once() -> None:
    assert search_query._raw() is search_query._raw()


@pytest.mark.anyio
async def test_the_place_list_is_loaded_at_start_up(app: FastAPI) -> None:
    for cached in (places, search_query._raw):
        cached.cache_clear()
    async with app_started(app):
        assert places.cache_info().currsize == 1


def test_real_file_ids_and_lookup() -> None:
    result = build_query([PlaceAsk(name="Lisbon", country="Portugal")], "airport_transfer")
    assert _place(result).id == "Q597"
    assert _place(build_query([PlaceAsk(name="Porto")], "food")).id == "Q36433"
    assert _place(build_query([PlaceAsk(name="Valencia", country="Spain")], "food")).id == "Q8818"
    assert build_query([PlaceAsk(name="Valencia")], "food") == NotSearchable(
        reason="which_country", name="Valencia"
    )
    assert _place(build_query([PlaceAsk(name="Majorca")], "food")).name == "Mallorca"


def test_a_uk_alias_clash_asks_which_country() -> None:
    # Real file: "Londonderry" is an alias of Derry (a UK entry) and a Londonderry exists
    # abroad, so it is not guessed. Derry is now a UK entry in the file itself, not a name kept
    # on the side.
    assert build_query([PlaceAsk(name="Londonderry")], "taxis") == NotSearchable(
        reason="which_country", name="Londonderry"
    )
    assert any(p.name == "Derry" and p.country == "United Kingdom" for p in places())


def test_a_shared_country_alias_is_never_picked_by_file_order() -> None:
    # Real file: "Congo" is an alias of both the Republic of the Congo (Q971) and the Democratic
    # Republic of the Congo (Q974). Brazzaville is in the first only, Kinshasa in the second only.
    assert _place(
        build_query([PlaceAsk(name="Brazzaville", country="Congo")], "taxis")
    ).country == ("Republic of the Congo")
    assert _place(build_query([PlaceAsk(name="Kinshasa", country="Congo")], "taxis")).country == (
        "Democratic Republic of the Congo"
    )
    # The asked place is the shared alias itself: two countries match, so the traveller is asked.
    assert build_query([PlaceAsk(name="Congo", country="Congo")], "taxis") == NotSearchable(
        reason="which_country", name="Congo"
    )
    assert build_query([PlaceAsk(name="Congo")], "taxis") == NotSearchable(
        reason="which_country", name="Congo"
    )
    # A name in neither country, with the shared alias as its country, is still no place.
    assert build_query([PlaceAsk(name="Lisbon", country="Congo")], "taxis") == NotSearchable(
        reason="no_place"
    )


def test_uk_and_abroad_same_name_asks_which_country() -> None:
    # Real file, chosen from it: "Plymouth" is listed in the United Kingdom (Q43382), in
    # Montserrat and in the United States. Decision 0023, owner: "Ask which country
    # (Recommended)".
    countries = {p.country for p in places() if p.name == "Plymouth"}
    assert {"United Kingdom", "Montserrat", "United States"} <= countries
    assert build_query([PlaceAsk(name="Plymouth")], "food") == NotSearchable(
        reason="which_country", name="Plymouth"
    )
    assert (
        _place(build_query([PlaceAsk(name="Plymouth", country="England")], "food")).id == "Q43382"
    )
    assert _place(
        build_query([PlaceAsk(name="Plymouth", country="Montserrat")], "food")
    ).country == ("Montserrat")


def test_a_uk_nation_given_as_the_country_finds_the_real_uk_place() -> None:
    for name, country, place_id in (
        ("Cardiff", "Wales", "Q10690"),
        ("Edinburgh", "Scotland", "Q23436"),
        ("Belfast", "Northern Ireland", "Q10686"),
        ("Manchester", "England", "Q18125"),
    ):
        assert _place(build_query([PlaceAsk(name=name, country=country)], "food")).id == place_id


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


def test_a_uk_only_name_is_searched_in_the_uk_real_file() -> None:
    # Real file. "Edinburgh" is also an alias of Edinburgh of the Seven Seas (Tristan da Cunha),
    # but the refresh drops an alias that is a UK entry's name (0020, now checked against the UK
    # entries), so it is UK-only and is searched. "Wolverhampton" is a second UK-only name.
    edinburgh = build_query([PlaceAsk(name="Edinburgh")], "food")
    assert isinstance(edinburgh, SearchQuery)
    assert edinburgh.text == "Edinburgh, United Kingdom local food specialities"
    assert _place(build_query([PlaceAsk(name="Wolverhampton")], "food")).country == "United Kingdom"
    assert build_query([PlaceAsk(name="Manchester")], "food") == NotSearchable(
        reason="which_country", name="Manchester"
    )


def test_no_committed_alias_is_shorter_than_three_characters() -> None:
    """#226: an alias folds (as the web search folds it) to 3+ characters without spaces.

    The one exception is 2 ASCII capitals, a code like "DC".
    """
    path = Path(search_query.__file__).parent.parent / "data" / "places.json"
    raw = json.loads(path.read_text("utf-8"))
    assert raw["fields"] == ["id", "name", "kind", "aliases", "position"]
    bad = []
    for country, rows in raw["places"].items():
        for row in rows:
            for alias in row[3] if len(row) > 3 else []:
                letters = re.sub(r"[\W_]+", "", alias)
                code = re.fullmatch(r"[A-Z]{2}", letters) is not None and not any(
                    c.isdigit() for c in alias
                )
                if len(fold(alias).replace(" ", "")) < 3 and not code:
                    bad.append((country, row[1], alias))
    assert not bad, bad[:10]


def test_the_committed_positions_are_valid_and_the_matcher_ignores_them() -> None:
    """#240: a place's fifth field is `[lat, lon]` to 4 places, never 0, 0 or out of range.

    The place list the matcher builds has the same entries with or without it.
    Source: places.json, Wikidata P625 (CC0); the contract's GeoPoint refuses 0, 0 (decision 0011).
    """
    path = Path(search_query.__file__).parent.parent / "data" / "places.json"
    raw = json.loads(path.read_text("utf-8"))
    entries = [row for rows in raw["places"].values() for row in rows]
    with_position = 0
    for row in entries:
        if len(row) > 4:
            with_position += 1
            assert isinstance(row[3], list), row  # the aliases keep their place, even when empty
            lat, lon = row[4]
            assert -90 <= lat <= 90, row
            assert -180 <= lon <= 180, row
            assert (lat, lon) != (0, 0), row
            assert round(lat, 4) == lat, row
            assert round(lon, 4) == lon, row
    assert with_position > 0.9 * len(entries)  # Wikidata has P625 for nearly every listed place
    assert len(search_query.places()) == len(entries)
    assert all(isinstance(p.aliases, tuple) for p in search_query.places())


@pytest.mark.parametrize(
    "name", ["UK", "U.K.", "United Kingdom", "Britain", "Great Britain", "uk", "the UK"]
)
def test_the_uk_given_as_the_place_finds_the_uk_country_entry(name: str) -> None:
    # Real file: "UK" is not an alias of any entry since 21 Dec 2026 (Wikidata dropped it from
    # India's Uttarakhand, Q1499, which had it on 14 Dec 2026). The UK rule is still tested against
    # the fixture, which keeps the alias: without it "What's on in the UK?" searched Uttarakhand.
    result = build_query([PlaceAsk(name=name)], "food")
    assert _place(result).id == "Q145"


@pytest.mark.usefixtures("fixture_places")
def test_uk_as_the_place_is_the_uk_not_uttarakhand_in_the_fixture() -> None:
    assert _place(build_query([PlaceAsk(name="UK")], "food")).id == "Q145"


@pytest.mark.parametrize("country", ["United Kingdom", "UK", "England", "Scotland"])
@pytest.mark.parametrize("name", ["UK", "U.K.", "Britain"])
def test_the_uk_as_the_place_with_a_uk_country_finds_the_uk(name: str, country: str) -> None:
    # Codex on #312: with a country given, the country branch ran first and found only
    # Uttarakhand ("UK" was its alias), which is not in the UK, so nothing was searched.
    result = build_query([PlaceAsk(name=name, country=country)], "food")
    assert _place(result).id == "Q145"


@pytest.mark.usefixtures("fixture_places")
def test_uk_with_india_as_the_country_is_uttarakhand_in_the_fixture() -> None:
    # The fixture keeps the alias "UK" on Uttarakhand (the 14 Dec 2026 list), so this still proves
    # the country branch: an explicit India keeps Uttarakhand when the traveller types "UK".
    assert _place(build_query([PlaceAsk(name="UK", country="India")], "food")).id == "Q1499"


def test_uk_with_india_as_the_country_is_still_uttarakhand() -> None:
    # Real file: an explicit India keeps Uttarakhand through its alias "IN-UK" (its ISO code).
    # Wikidata dropped the alias "UK" from Uttarakhand between 14 and 21 Dec 2026, so "UK" no
    # longer finds it.
    assert _place(build_query([PlaceAsk(name="IN-UK", country="India")], "food")).id == "Q1499"


def test_frankfurt_is_only_in_germany() -> None:
    # Real file. Wikidata also reached Frankfurt (Q1794) through a dissolved country and the refresh
    # listed it under France too, so "Frankfurt" asked "which country?" (#309). Read 14 Dec 2026.
    place = _place(build_query([PlaceAsk(name="Frankfurt")], "food"))
    assert place.id == "Q1794"
    assert place.country == "Germany"


# The recorded alias list (#308, tools/data/place-aliases.json). Real file, chosen from it.


def test_us_means_the_united_states() -> None:
    # Wikidata has "US" only as a two-letter mul alias, which the refresh skips;
    # the recorded list adds it.
    found = _place(build_query([PlaceAsk(name="US")], "food"))
    assert (found.id, found.name) == ("Q30", "United States")


def test_newcastle_asks_and_newcastle_uk_finds_newcastle_upon_tyne() -> None:
    # Newcastle (Australia) is named "Newcastle"; Q1425428 (UK) now has the alias.
    # Neuchatel's and the South African alias "Newcastle" go by the UK alias rule.
    assert build_query([PlaceAsk(name="Newcastle")], "food") == NotSearchable(
        reason="which_country", name="Newcastle"
    )
    assert _place(build_query([PlaceAsk(name="Newcastle", country="UK")], "food")).id == "Q1425428"
    assert (
        _place(build_query([PlaceAsk(name="Newcastle", country="England")], "food")).id
        == "Q1425428"
    )
    assert (
        _place(build_query([PlaceAsk(name="Newcastle", country="Australia")], "food")).id
        == "Q57278"
    )


def test_westminster_asks_which_country() -> None:
    # Westminster, Colorado (Q948129) and the City of Westminster (Q179351, UK, alias added).
    assert build_query([PlaceAsk(name="Westminster")], "food") == NotSearchable(
        reason="which_country", name="Westminster"
    )
    assert (
        _place(build_query([PlaceAsk(name="Westminster", country="England")], "food")).id
        == "Q179351"
    )


def test_city_of_london_is_never_london_canada() -> None:
    # Canada's London (Q92561) had the alias "City of London"; the list moves it to Q84.
    found = _place(build_query([PlaceAsk(name="City of London")], "food"))
    assert (found.id, found.country) == ("Q84", "United Kingdom")


def test_newcastle_with_south_africa_finds_nothing_a_known_trade_off() -> None:
    # The UK alias rule took "Newcastle" off Q1983450 (South Africa), so a traveller who
    # names that country gets no place. Noticed in the #308 review (#358).
    ask = PlaceAsk(name="Newcastle", country="South Africa")
    assert build_query([ask], "food") == NotSearchable(reason="no_place")
