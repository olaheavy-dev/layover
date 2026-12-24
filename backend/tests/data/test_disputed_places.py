"""Places in disputed areas (#287; owner, 24 Dec 2026: "Follow GOV.UK").

Expected countries come from the GOV.UK travel advice page that covers each place, as recorded
row by row, with a quote and the date read, in `tools/data/disputed-places.json` (24 Dec 2026).
"""

import json
from pathlib import Path

import pytest

from app.sources.country_codes import country_code_for
from app.sources.currency import currency_for
from app.sources.holidays import national_holidays
from app.tools.place_match import OnePlace, PlaceAsk, match, places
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


def test_western_sahara_is_a_country_with_a_code_a_currency_and_holidays() -> None:
    """Working: Wikidata gives Q6250 the code EH (P297) and one currency, the Moroccan dirham
    (P38), read 24 Dec 2026. The `holidays` library has its own EH calendar."""
    entries = [p for p in places() if p.country == "Western Sahara" and p.kind == "country"]
    assert [p.id for p in entries] == ["Q6250"]
    for place_id in ("Q842810", "Q3544425", "Q47837", "Q6250"):
        assert country_code_for(place_id, "Western Sahara") == "EH"
    currency = currency_for("Q6250")
    assert currency is not None
    assert currency.code == "MAD"
    card = national_holidays("EH", 2027, 1)
    assert card.state in ("filled", "empty")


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
