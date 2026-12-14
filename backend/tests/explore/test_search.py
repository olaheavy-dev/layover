"""Place search: prefix of a name or alias, accents and case folded (issue #326, P6a)."""

from app.explore import places


def names(query: str) -> list[str]:
    return [p.name for p in places.search(query)]


def test_a_short_query_gives_nothing() -> None:
    assert places.search("") == []
    assert places.search("l") == []
    assert places.search(" l ") == []


def test_prefix_of_a_name_finds_it_first_when_exact() -> None:
    found = places.search("Lisbon")
    assert found[0].qid == "Q597"


def test_accents_and_case_are_folded() -> None:
    """The list spells "São Paulo" with its accents (Q174, Brazil). Source: places.json."""
    assert names("sao pau")[0] == "São Paulo"
    assert names("SÃO PAU") == names("sao pau")
    assert names("malaga")[0] == "Málaga"


def test_an_alias_prefix_finds_the_place() -> None:
    """Wikidata lists "Asad Abad" as an alias of Asadabad (Q685808, Afghanistan)."""
    assert "Q685808" in [p.qid for p in places.search("asad ab")]


def test_at_most_eight() -> None:
    assert len(places.search("san")) == 8


def test_no_match_is_an_empty_list() -> None:
    assert places.search("zzzzqqqq") == []
