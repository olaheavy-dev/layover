"""Slugs for the place list (issue #326, P6a): unique, readable, stable.

Expected failure before `app.explore.places` exists: the import fails.

Working (counted on 26 Dec 2026 in backend/src/app/data/places.json, Wikidata, CC0): the file lists
38,448 entries; 13 Wikidata IDs appear under more than one country (for example Q1218, Jerusalem,
under Israel and Palestine), so an entry is a (country, QID) pair. A slug is the lower-case ASCII
of the name; a name shared across countries adds "-{country}"; a slug still shared inside one
country adds "-{qid}" in lower case.
"""

import json
from pathlib import Path

import pytest

from app.explore import places
from app.explore.places import slug_stem

DATA = Path(__file__).parents[2] / "src" / "app" / "data" / "places.json"


def test_slugs_are_unique() -> None:
    entries = places.all_places()
    slugs = [e.place.slug for e in entries]
    assert len(slugs) == len(set(slugs))
    raw = json.loads(DATA.read_text(encoding="utf-8"))["places"]
    assert len(entries) == sum(len(rows) for rows in raw.values())  # none dropped


def test_shared_names_carry_the_country() -> None:
    """York, England (Q42462) and York, Pennsylvania (Q821105) are two places named York in two
    countries, so both slugs name their country. Lisbon (Q597) is the only Lisbon: no suffix.
    Source: places.json, read 14 Dec 2026."""
    by_qid = {e.place.qid: e.place for e in places.all_places()}
    assert by_qid["Q42462"].slug == "york-united-kingdom"
    assert by_qid["Q821105"].slug == "york-united-states"
    assert by_qid["Q597"].slug == "lisbon"


def test_lohne_and_loehne_get_their_wikidata_ids() -> None:
    """Lohne (Q539693) and Löhne (Q14863) are both "lohne" once accents are folded, and both are
    in Germany, so each adds its own QID in lower case. Aracoiaba (Q2289917) and Araçoiaba
    (Q2010873) in Brazil do the same. Source: places.json, read 14 Dec 2026."""
    found = {e.place.qid: e.place.slug for e in places.all_places()}
    assert found["Q539693"] == "lohne-q539693"
    assert found["Q14863"] == "lohne-q14863"
    assert found["Q2289917"] == "aracoiaba-q2289917"
    assert found["Q2010873"] == "aracoiaba-q2010873"


def test_a_slug_is_lower_case_ascii() -> None:
    for entry in places.all_places():
        slug = entry.place.slug
        assert slug, entry.place.qid
        assert slug.isascii(), entry.place.qid
        assert slug == slug.lower(), entry.place.qid


def test_stem_folds_accents_and_punctuation() -> None:
    assert slug_stem("São Paulo") == "sao-paulo"
    assert slug_stem("Zürich") == "zurich"
    assert slug_stem("Côte d'Ivoire") == "cote-d-ivoire"
    assert slug_stem("Łódź") == "lodz"


def test_a_name_with_no_ascii_letters_has_no_stem() -> None:
    """A name that folds to nothing gives "", and the place then uses its QID as its slug."""
    assert slug_stem("東京") == ""
    tokyo = [e for e in places.all_places() if e.place.name == "東京"]
    assert all(e.place.slug == e.place.qid.lower() for e in tokyo)


def test_valletta_is_on_the_list_as_malta_s_capital() -> None:
    """Valletta (Q23800) has 5,197 people (Wikidata P1082, 31 Dec 2021, read 20 Dec 2026).

    That is under the 15,000 floor, and Valletta is the capital of Malta (P1376, Q233), so
    decision 0026 keeps it (#395). Source: places.json, the refresh of 21 Dec 2026. Without the
    capital rule `resolve` gives None."""
    found = places.resolve("valletta")
    assert found is not None
    assert (found.place.qid, found.place.country, found.kind) == ("Q23800", "Malta", "place")
    assert found.place.position is not None


def test_every_quick_place_on_the_explore_landing_resolves() -> None:
    """The four slugs in QUICK_PLACES (frontend/src/lib/explore.ts, 21 Dec 2026) must open a page.
    Source: places.json, the refresh of 21 Dec 2026."""
    for slug in ("lisbon", "edinburgh", "valencia-spain", "valletta"):
        assert places.resolve(slug) is not None, slug


def test_a_slug_with_the_former_country_opens_today_s_entry() -> None:
    """Yalta was listed under Russia and Ukraine before 24 Dec 2026 (#287), so links such as
    "yalta-russia" are saved."""
    found = places.resolve("yalta-russia")
    assert found is not None
    assert (found.place.qid, found.place.country) == ("Q128499", "Ukraine")


@pytest.mark.parametrize(
    ("country", "capital"),
    [("san-marino", "City of San Marino"), ("luxembourg", "Luxembourg City")],
)
def test_a_country_offers_its_capital_named_as_it_is(country: str, capital: str) -> None:
    """#418: the capital was hidden behind the country entry of the same name."""
    entry = places.find(country)
    assert entry is not None
    assert entry.kind == "country"
    assert capital in [town.place.name for town in places.towns_for(entry, limit=1000)]
