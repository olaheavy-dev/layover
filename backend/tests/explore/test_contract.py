"""The place list as Explore reads it (issue #326, P6a).

Working (counted on 26 Dec 2026 in backend/src/app/data/places.json, Wikidata, CC0): 1,769 of the
38,448 entries have no position, for example Dibër Municipality (Q13037427) and Akrotiri and
Dhekelia (Q37362). A place with no position is `None`, never 0, 0.
"""

from app.explore import places


def test_a_place_may_have_no_position() -> None:
    """Working: 1,771 on 21 Dec 2026, less 3 by the table of disputed places (#287). Five entries
    with no position went (the second copies of Feodosiia, Q158491, and Lipjan, Q994730; Peć
    District, Q2510536, left out; El Marsa, Q3544425, under Morocco; Junagadh and Manavadar,
    Q19807103, under Pakistan) and two came (the last two under Western Sahara and India): 1,768.
    The refresh of 26 Dec 2026 added Suhl (Q14891), which lost its one position on Wikidata:
    1,769."""
    by_qid = {e.place.qid: e for e in places.all_places()}
    for qid in ("Q13037427", "Q37362"):
        assert by_qid[qid].place.position is None
    assert sum(1 for e in places.all_places() if e.place.position is None) == 1769


def test_positions_are_read_as_lat_lon() -> None:
    """Lisbon (Q597) is listed at [38.708, -9.139]: latitude first. Source: places.json."""
    lisbon = next(e for e in places.all_places() if e.place.qid == "Q597")
    assert lisbon.place.position is not None
    assert (lisbon.place.position.lat, lisbon.place.position.lon) == (38.708, -9.139)
    assert lisbon.place.country == "Portugal"
    assert lisbon.country_qid == "Q45"


def test_the_uk_places_know_the_uk_qid() -> None:
    york = next(e for e in places.all_places() if e.place.qid == "Q42462")
    assert york.country_qid == "Q145"
