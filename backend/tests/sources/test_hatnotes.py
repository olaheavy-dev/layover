"""Hatnotes: the notes at the top of a guide that point to another page (app.sources.hatnotes).

The examples are Wikivoyage's own, as TextExtracts gave them as the first line of `extract` on
26 Dec 2026, with the page's wikitext beside each (revisions: Tasmania 5446944, Kristiansand
5426132, Kristiansund 5407635, Barcelona 5471596, Faro 5451799, Anyang 5469287, Prince Edward
County 5437885). The extract keeps no markup: the italics and the leading colon are gone.
"""

from __future__ import annotations

import pytest

from app.guides.split import split
from app.sources.hatnotes import is_hatnote

# (the line of the extract, the line of the wikitext)
REAL = [
    (
        '"TAS" redirects here. For other users, see Tas. For the airport, see Tashkent#By plane.',
        ":''\"TAS\" redirects here. For other users, see [[Tas]]. For the airport, see "
        "[[Tashkent#By plane]].''",
    ),
    (
        "Not to be confused with Kristiansund in West Norway or Kristianstad in Sweden.",
        ": ''Not to be confused with [[Kristiansund]] in West Norway or [[Kristianstad]] in "
        "Sweden.''",
    ),
    (
        "Not to be confused with Kristiansand in Southern Norway, the difference is one letter, "
        "spelled with an a instead of u, or Kristianstad in Sweden.",
        ": ''Not to be confused with [[Kristiansand]] in Southern Norway, the difference is one "
        "letter, spelled with an a instead of u, or [[Kristianstad]] in Sweden. ''",
    ),
    (
        "For Barcelona of the Philippines, see Barcelona (Sorsogon).",
        ": ''For Barcelona of the Philippines, see [[Barcelona (Sorsogon)]].''",
    ),
    (
        "For the island in Sweden, see Fårö. For the ancient lighthouse, see Alexandria.",
        ": ''For the island in Sweden, see [[Fårö]]. For the ancient lighthouse, see "
        "[[Alexandria]].''",
    ),
    (
        "For the city in South Korea, see Anyang (Gyeonggi).",
        "''For the city in South Korea, see [[Anyang (Gyeonggi)]]''.",
    ),
    (
        "For the county in Virginia, please see the Central Virginia article.",
        ":''For the county in Virginia, please see the [[Central Virginia]] article.''",
    ),
    (
        "For other places by the name, see Pilar (disambiguation).",
        ":''For other places by the name, see [[Pilar (disambiguation)]].''",
    ),
]
# More first lines of real extracts, read the same day.
MORE_REAL = [
    '"AM" redirects here. For the Brazilian state, see Amazonas.',
    '"FL" redirects here; for the microstate with the same international vehicle registration '
    "code, see Liechtenstein.",
    "For the municipality in the Philippines, see San Felipe (Zambales).",
    "For the city in South Korea, see Anyang (Gyeonggi).",
    "For other places by the name, see Pilar (disambiguation).",
    "For the Sydney suburb, see Sydney/Sydney Olympic Park",
    "For other places with the same name, see St. Albans.",
    "For other places with the same or similar names, see Moron (disambiguation).",
    "For the municipality in the Philippines, see Labrador (Pangasinan)",
    "For the town in France, see Limay (Yvelines)",
]
# Sentences a guide may open with.
OPENINGS = [
    "Kristiansand is the capital of Vest-Agder County, Norway.",
    "For centuries, visitors have come to see the cathedral.",
    "For a taste of Italy, see the old town.",
    "For the best views, see Calton Hill.",
    "For the city at its best, see it after dark.",
    "For many, Venice is the city to see.",
    "Not to be missed is the old harbour.",
    "For the island's best beaches, see Elafonisi. The west coast is quieter, with small "
    "villages and tavernas.",
    "For the city skyline, see Calton Hill.",
    "Not to be confused with Kristiansund. Kristiansand is the capital of Agder, with 93,000 "
    "people.",
]


@pytest.mark.parametrize("line", [plain for plain, _ in REAL])
def test_a_hatnote_is_known_in_the_extracts_plain_text(line: str) -> None:
    assert is_hatnote(line)


@pytest.mark.parametrize("line", MORE_REAL)
def test_the_other_real_hatnotes_are_still_known(line: str) -> None:
    assert is_hatnote(line)


@pytest.mark.parametrize("line", OPENINGS)
def test_an_opening_sentence_is_never_taken_for_a_hatnote(line: str) -> None:
    assert not is_hatnote(line)


@pytest.mark.parametrize("wikitext", [wikitext for _, wikitext in REAL])
def test_split_stores_no_leading_hatnote(wikitext: str) -> None:
    page = f"{{{{pagebanner|A.jpg}}}}\n{{{{otheruses}}}}\n{wikitext}\n\nThe town.\n"
    assert split(page) == [("", "", "The town.")]


def test_split_stores_no_hatnote_that_runs_into_the_opening_paragraph() -> None:
    assert split(f"{REAL[1][1]}\nThe town.\n") == [("", "", "The town.")]


@pytest.mark.parametrize(
    ("wikitext", "kept"),
    [
        ("''The town is closed to visitors after the flood.''", "after the flood."),
        ("For the island in Sweden, see [[Fårö]].", "see Fårö."),
        ("The town.\n\n''For the island in Sweden, see [[Fårö]].''", "see Fårö."),
        ("==Get in==\n''For the island in Sweden, see [[Fårö]].''", "see Fårö."),
    ],
    ids=["another italic note", "not in italics", "after the opening", "in a section"],
)
def test_split_keeps_what_is_not_a_leading_hatnote(wikitext: str, kept: str) -> None:
    assert split(wikitext)[-1][2].endswith(kept)
