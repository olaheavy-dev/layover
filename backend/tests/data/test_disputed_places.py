"""Places in disputed areas (#287; owner, 24 Dec 2026: "Follow GOV.UK").

Expected countries come from the GOV.UK travel advice page that covers each place, as recorded
row by row, with a quote and the date read, in `tools/data/disputed-places.json` (24 Dec 2026).
"""

import json
from datetime import date
from pathlib import Path

import pytest

from app.sources.country_codes import country_code_for
from app.sources.currency import currencies_at, currency_for
from app.sources.holidays import national_holidays
from app.tools.place_match import (
    NoPlace,
    OnePlace,
    PlaceAsk,
    SeveralPlaces,
    listed_place,
    match,
    places,
)
from app.tools.search_query import SearchQuery, build_query


def _listed(place_id: str) -> list[str]:
    return [place.country for place in places() if place.id == place_id]


@pytest.mark.parametrize(
    ("place_id", "country"),
    [
        ("Q128499", "Ukraine"),  # Yalta: gov.uk/foreign-travel-advice/ukraine
        ("Q7525", "Ukraine"),  # Sevastopol
        ("Q134279", "Ukraine"),  # Luhansk
        ("Q842810", "Western Sahara"),  # Smara: the Western Sahara page names it
        ("Q3544425", "Western Sahara"),  # El Marsa
        ("Q6400104", "Palestine"),  # Khan Yunis Camp
        ("Q3079750", "Palestine"),  # Maghazi Camp
        ("Q2918829", "Palestine"),  # Nuseirat Camp
        ("Q2037471", "Palestine"),  # Rafah Camp
        ("Q178168", "Kosovo"),  # Mitrovica
        ("Q105433", "Russia"),  # Donetsk in Rostov Oblast, a Russian town: unchanged
        ("Q43070", "Ukraine"),  # Donetsk in Ukraine: unchanged
    ],
)
def test_a_place_is_listed_once_under_the_country_whose_advice_covers_it(
    place_id: str, country: str
) -> None:
    assert _listed(place_id) == [country]


def test_the_russian_claimed_crimea_region_is_not_a_second_crimea() -> None:
    assert _listed("Q15966495") == []
    matched = match([PlaceAsk(name="Yalta")])
    assert isinstance(matched, OnePlace)
    assert (matched.place.id, matched.place.country) == ("Q128499", "Ukraine")


def test_western_sahara_is_a_country_with_a_code_and_a_currency() -> None:
    """Working: Wikidata gives Q6250 the code EH (P297) and one currency, the Moroccan dirham
    (P38), read 24 Dec 2026."""
    entries = [p for p in places() if p.country == "Western Sahara" and p.kind == "country"]
    assert [p.id for p in entries] == ["Q6250"]
    for place_id in ("Q842810", "Q3544425", "Q47837", "Q6250"):
        assert country_code_for(place_id, "Western Sahara") == "EH"
    currency = currency_for("Q6250")
    assert currency is not None
    assert currency.code == "MAD"


@pytest.mark.parametrize("month", [1, 5, 11])
def test_western_sahara_holidays_are_not_known(month: int) -> None:
    """Owner, 24 Dec 2026: "Not known". The `holidays` library's only EH calendar is the Sahrawi
    Republic's, and gov.uk/foreign-travel-advice/western-sahara/safety-and-security says "Most of
    Western Sahara is under administration of Morocco" (read 24 Dec 2026). In May 2027 that
    calendar has holidays and in others none; neither is shown."""
    card = national_holidays("EH", 2027, month, place="Laayoune")
    assert card.state == "not_known"
    assert card.missing == "No holiday list for this country"
    assert card.place == "Laayoune"
    assert not card.holidays
    assert [s.status for s in card.sources] == ["unavailable"]


def test_the_western_sahara_currency_is_dated_the_day_its_file_was_read() -> None:
    """Its rows were once read on 24 Dec 2026, after the rest of each file. Both files were read
    whole on 26 Dec 2026, so no row carries a date of its own."""
    currency = currency_for("Q6250")
    assert currency is not None
    assert currency.source.data_date == date(2026, 12, 26)
    area = currencies_at("EH")
    assert area is not None
    assert area.source.data_date == date(2026, 12, 26)
    codes = json.loads(
        (Path(__file__).resolve().parents[2] / "src/app/data/country_codes.json").read_text("utf-8")
    )
    assert "read" not in codes


@pytest.mark.parametrize(
    ("name", "former", "place_id", "country"),
    [
        ("Dakhla", "Morocco", "Q345204", "Western Sahara"),
        ("Laayoune", "Morocco", "Q47837", "Western Sahara"),
        ("Peja", "Serbia", "Q112657", "Kosovo"),
        ("Yalta", "Russia", "Q128499", "Ukraine"),
        ("Crimea", "Russia", "Q756294", "Ukraine"),
        ("Gilo", "Israel", "Q1524664", "Palestine"),
    ],
)
def test_a_place_named_with_its_former_country_is_still_found(
    name: str, former: str, place_id: str, country: str
) -> None:
    ask = PlaceAsk(name=name, country=former)
    matched = match([ask])
    assert isinstance(matched, OnePlace), matched
    assert (matched.place.id, matched.place.country) == (place_id, country)
    query = build_query([ask], "taxis")
    assert isinstance(query, SearchQuery), query
    assert (query.place.id, query.place.country) == (place_id, country)
    # A card or a slug saved with the former country reads as today's listing.
    listed = listed_place(place_id, former)
    assert listed is not None
    assert listed.country == country


def test_a_country_that_never_listed_the_place_is_not_a_former_one() -> None:
    matched = match([PlaceAsk(name="Dakhla", country="France")])
    assert isinstance(matched, NoPlace)
    assert matched.reason == "unknown"


def test_jerusalem_is_a_choice_between_its_two_listings() -> None:
    """Owner, 24 Dec 2026: "Both, and ask"."""
    matched = match([PlaceAsk(name="Jerusalem")])
    assert isinstance(matched, SeveralPlaces)
    assert [(p.id, p.country) for p in matched.places] == [
        ("Q1218", "Israel"),
        ("Q1218", "Palestine"),
    ]
    query = build_query([PlaceAsk(name="Jerusalem")], "taxis")
    assert not isinstance(query, SearchQuery)
    assert query.reason == "which_country"


@pytest.mark.parametrize(("country", "code"), [("Israel", "IL"), ("Palestine", "PS")])
def test_jerusalem_named_with_a_country_follows_that_country(country: str, code: str) -> None:
    matched = match([PlaceAsk(name="Jerusalem", country=country)])
    assert isinstance(matched, OnePlace)
    assert matched.place.country == country
    listed = listed_place("Q1218", country)
    assert listed is not None
    assert (listed.country, listed.country_code) == (country, code)


@pytest.mark.parametrize(
    "place_id", ["Q1524664", "Q2920377", "Q2918013", "Q2369607", "Q502272", "Q168140"]
)
def test_the_west_bank_and_east_jerusalem_places_are_palestine_s_only(place_id: str) -> None:
    """Owner, 24 Dec 2026: "Palestine"."""
    assert _listed(place_id) == ["Palestine"]


def test_junagadh_and_manavadar_is_under_india() -> None:
    """Wikidata Q19807103 gives India as its country (P17), read 24 Dec 2026."""
    assert _listed("Q19807103") == ["India"]


@pytest.mark.parametrize(
    "place_id", ["Q513200", "Q1452368", "Q124725", "Q2017517", "Q2510536", "Q201085"]
)
def test_an_area_listed_under_another_entry_is_left_out(place_id: str) -> None:
    assert _listed(place_id) == []


def test_western_sahara_does_not_take_one_side_s_name_for_itself() -> None:
    matched = match([PlaceAsk(name="Southern Provinces")])
    assert not (isinstance(matched, OnePlace) and matched.place.id == "Q6250")


def test_a_web_search_for_a_western_sahara_place_names_western_sahara() -> None:
    query = build_query([PlaceAsk(name="Smara")], "taxis")
    assert isinstance(query, SearchQuery)
    assert query.text.startswith("Smara, Western Sahara ")


def test_every_table_row_quotes_a_place_in_the_list() -> None:
    table = json.loads(
        (Path(__file__).resolve().parents[3] / "tools/data/disputed-places.json").read_text("utf-8")
    )
    for row in table["places"]:
        assert _listed(row["wikidata"]) == ([row["take"]] if row["take"] else []), row["name"]


@pytest.mark.parametrize(
    ("place_id", "name", "country", "wrong"),
    [
        ("Q958144", "Didim", "Turkey", "Greece"),
        ("Q642083", "Arnedo", "Spain", "Argentina"),
        ("Q55614362", "Imvepi Refugee Settlement", "Uganda", "South Sudan"),
        ("Q2298534", "Tel Sheva", "Israel", "Jordan"),
        ("Q2298534", "Tel Sheva", "Israel", "Palestine"),
    ],
)
def test_a_wrong_extra_country_in_wikidata_is_gone(
    place_id: str, name: str, country: str, wrong: str
) -> None:
    """Owner, 24 Dec 2026: "Correct the four". Each item's own description and position on
    Wikidata (read 24 Dec 2026) puts it in `country`; `wrong` was never right, so it is not a
    former country."""
    assert _listed(place_id) == [country]
    matched = match([PlaceAsk(name=name)])
    assert isinstance(matched, OnePlace)
    assert matched.place.country == country
    named = match([PlaceAsk(name=name, country=wrong)])
    assert isinstance(named, NoPlace)
    assert named.reason == "unknown"


def test_yakasse_feyasse_is_under_ivory_coast() -> None:
    """Wikidata's only country statement is "Paris"; its description and position put it in
    Ivory Coast (read 26 Dec 2026; owner, 26 Dec 2026: "Move it, keep old trips")."""
    assert _listed("Q3571353") == ["Ivory Coast"]
    matched = match([PlaceAsk(name="Yakassé-Feyassé")])
    assert isinstance(matched, OnePlace)
    assert matched.place.country == "Ivory Coast"
    named = match([PlaceAsk(name="Yakassé-Feyassé", country="France")])
    assert isinstance(named, NoPlace)
