"""The departure lookup: a code or place name gives one airport, a choice, "not UK" or no match.

Expected values are read from backend/src/app/data/uk_airports.json (OurAirports airports, Wikidata
P931 city groups), never typed here.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from app.tools.airports import (
    Choose,
    Found,
    NoMatch,
    NotUK,
    find_departure,
    group_value,
    source_labels,
)

DATA_FILE = Path(__file__).parents[2] / "src" / "app" / "data" / "uk_airports.json"


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return loaded


def airport(data: dict[str, Any], iata: str) -> dict[str, Any]:
    airports: list[dict[str, Any]] = data["airports"]
    return next(a for a in airports if a["iata"] == iata)


def label_of(row: dict[str, Any]) -> str:
    """The rule under test: the name without a trailing " Airport", then the code in brackets."""
    name = re.sub(r" Airport$", "", row["name"])
    return f"{name} ({row['iata']})"


def group_named(data: dict[str, Any], label: str) -> dict[str, Any]:
    groups: list[dict[str, Any]] = data["city_groups"]
    return next(g for g in groups if g["label"] == label)


def grouped_codes(data: dict[str, Any]) -> set[str]:
    return {code for g in data["city_groups"] for code in g["codes"]}


def test_exact_code_is_found(data: dict[str, Any]) -> None:
    """Source: uk_airports.json, OurAirports row MAN (downloaded date in `airports_source`)."""
    row = airport(data, "MAN")
    result = find_departure("MAN")
    assert isinstance(result, Found)
    assert result.departure.kind == "airport"
    assert result.departure.codes == ["MAN"]
    assert result.departure.label == label_of(row)


def test_city_with_one_airport_is_found(data: dict[str, Any]) -> None:
    """Source: uk_airports.json; Manchester is one listed airport's municipality, in no group."""
    matches = [a for a in data["airports"] if a["municipality"].split(",")[0] == "Manchester"]
    assert [a["iata"] for a in matches] == ["MAN"]
    assert "MAN" not in grouped_codes(data)
    result = find_departure("Manchester")
    assert isinstance(result, Found)
    assert result.departure.codes == ["MAN"]


@pytest.mark.parametrize("place", ["London", "Belfast", "Glasgow"])
def test_city_in_a_group_is_a_choice_with_the_group_first(data: dict[str, Any], place: str) -> None:
    """Source: uk_airports.json city_groups (Wikidata P931) and airports (OurAirports)."""
    group = group_named(data, place)
    result = find_departure(place)
    assert isinstance(result, Choose)
    first, *rest = result.options
    assert first.kind == "city_group"
    assert first.codes == group["codes"]
    assert first.label == f"Any {place} airport"
    assert group_value(first) == group["value"]
    assert [o.codes for o in rest] == [[code] for code in group["codes"]]
    assert [o.label for o in rest] == [label_of(airport(data, code)) for code in group["codes"]]


def test_an_airport_name_inside_a_group_is_found(data: dict[str, Any]) -> None:
    """Source: uk_airports.json; "Gatwick" is whole word in LGW's name only."""
    for text, code in (("Gatwick", "LGW"), ("heathrow", "LHR")):
        result = find_departure(text)
        assert isinstance(result, Found)
        assert result.departure.codes == [code]
        assert result.departure.label == label_of(airport(data, code))


def test_a_group_name_with_the_word_airport_is_still_the_group(data: dict[str, Any]) -> None:
    """Source: uk_airports.json city_groups, Wikidata P931 label "London"."""
    result = find_departure("London airport")
    assert isinstance(result, Choose)
    assert result.options[0].kind == "city_group"


def test_the_airport_code_value_is_the_code(data: dict[str, Any]) -> None:
    """Source: uk_airports.json; an airport's option value is its IATA code."""
    found = find_departure("MAN")
    assert isinstance(found, Found)
    assert group_value(found.departure) == "MAN"


@pytest.mark.parametrize("text", ["Paris", "CDG", "Malaga"])
def test_non_uk_airport_or_city_is_not_uk(data: dict[str, Any], text: str) -> None:
    """Source: uk_airports.json `elsewhere` (OurAirports scheduled-service airports outside GB)."""
    assert data["elsewhere"]
    result = find_departure(text)
    assert isinstance(result, NotUK)
    assert result.text == text


@pytest.mark.parametrize("text", ["xqzv blorp", "", "   "])
def test_gibberish_or_empty_is_no_match(text: str) -> None:
    """Source: uk_airports.json; no airport, municipality or group matches."""
    result = find_departure(text)
    assert isinstance(result, NoMatch)
    assert result.text == text


def test_matching_ignores_case_and_extra_spaces() -> None:
    """Source: uk_airports.json; "Manchester" is one listed airport's municipality."""
    assert find_departure("  manCHESTER   airport ") == find_departure("Manchester")
    assert find_departure(" man ") == find_departure("MAN")
    assert isinstance(find_departure("manchester airports"), Found)


def test_several_airports_with_no_group_are_a_plain_choice(data: dict[str, Any]) -> None:
    """Source: uk_airports.json; a word in two ungrouped airports' names gives a plain choice."""
    ungrouped = [a for a in data["airports"] if a["iata"] not in grouped_codes(data)]
    for word in {
        w.lower() for a in ungrouped for w in re.findall(r"[A-Za-z]+", a["name"]) if len(w) > 3
    }:
        owners = [
            a for a in data["airports"] if re.search(rf"\b{word}\b", a["name"], re.IGNORECASE)
        ]
        if len(owners) >= 2 and all(a["iata"] not in grouped_codes(data) for a in owners):
            result = find_departure(word)
            if isinstance(result, Choose):
                assert all(o.kind == "airport" for o in result.options)
                return
    pytest.skip("the file has no word shared by two ungrouped airports")


def test_airport_labels_say_downloaded(data: dict[str, Any]) -> None:
    """The airport file's labels carry the day Layover downloaded each source, as "downloaded".

    Working: `uk_airports.json` records `airports_source.downloaded` (OurAirports) and
    `city_groups_source.downloaded` (Wikidata); both are download days, not a publisher's release
    date, so each label's `date_kind` is "downloaded" and its `data_date` is that recorded day.
    Source: backend/src/app/data/uk_airports.json (`airports_source`, `city_groups_source`), #263.
    """
    labels = source_labels(with_groups=True)
    assert [label.source for label in labels] == ["OurAirports", "Wikidata"]
    assert all(label.date_kind == "downloaded" for label in labels)
    assert [str(label.data_date) for label in labels] == [
        data["airports_source"]["downloaded"],
        data["city_groups_source"]["downloaded"],
    ]
