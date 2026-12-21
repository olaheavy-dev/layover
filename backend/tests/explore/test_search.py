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


def test_countries_and_regions_are_left_out() -> None:
    """Owner, 14 Dec 2026, "Towns and cities only (Recommended)": Explore opens for towns and
    cities, so the search lists none of the 214 countries or 3,337 regions (counted in
    places.json, 14 Dec 2026). Portugal is Q45 (country) and Scotland Q22 (region)."""
    assert "Q45" not in [p.qid for p in places.search("portugal")]
    assert "Q22" not in [p.qid for p in places.search("scotland")]
    kinds = {e.place.qid: e.kind for e in places.all_places()}
    for query in ("por", "sco", "ang", "united"):
        assert {kinds[p.qid] for p in places.search(query)} <= {"place"}


def test_towns_near_a_country_or_region_are_its_choices() -> None:
    """The list has no population, so "largest" cannot be known. The eight places nearest the
    country's or region's own listed position are offered instead. Working: for Scotland (Q22,
    listed at 57.0, -5.0) every choice is a place in the United Kingdom, nearest first."""
    from app.sources.osm_dining import distance_metres

    scotland = next(e for e in places.all_places() if e.place.qid == "Q22")
    assert scotland.place.position is not None
    found = places.towns_for(scotland)
    assert len(found) == 8
    assert all(e.kind == "place" and e.place.country == "United Kingdom" for e in found)
    positions = [e.place.position for e in found]
    assert None not in positions
    distances = [distance_metres(scotland.place.position, p) for p in positions if p]
    assert distances == sorted(distances)


def test_a_country_with_no_towns_has_no_choices() -> None:
    """Vatican City lists no place of its own (counted in places.json, 21 Dec 2026).

    Liechtenstein had none until national capitals were kept (decision 0026): Vaduz is now a place."""
    entry = next(e for e in places.all_places() if e.place.country == "Vatican City")
    assert places.towns_for(entry) == ()


def test_no_match_is_an_empty_list() -> None:
    assert places.search("zzzzqqqq") == []
