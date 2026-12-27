"""Words to one listed place, several, or none (build step 3, spec 6a; decision 0019).

Every place is an entry of `data/places.json` (Wikidata, CC0): a name the model read is never used
as written. The web search (`app.tools.search_query`) and the trip's place read the same list. For
a trip, `match` also reads the reviewed island list (`data/trip_islands.json`):

- an entry that can be a trip's place (a town, or anything on the island list) beats one of the
  same country that can't ("New York" is the city, not the state);
- within one country, an entry's own name beats another's alias;
- a country whose own name was asked wins (Malta, Portugal), and a name on the island list beats
  a country's alias ("Kos" is the island, not Kosovo);
- more than `MAX_PLACES` places are too many to list.

Matches in different countries are all offered, best known first (#467): by how many Wikipedia and
sister-site pages link to each (`data/place_links.json`, Wikidata, CC0). The figure only orders
them; it is never shown, and nothing is chosen by it.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.contract.common import GeoPoint, SourceLabel
from app.contract.place import FactsPoint, PlaceKind, PlaceRef, TripPlace
from app.contract.widgets.choices import MAX_PLACES
from app.sources.country_codes import country_code_for
from app.tools.folding import fold

_DATA = Path(__file__).resolve().parent.parent / "data" / "places.json"
_ISLANDS = _DATA.parent / "trip_islands.json"
_LINKS = _DATA.parent / "place_links.json"

# The country key of the UK entries in the file, and what a traveller may call it, folded: a UK
# nation given as the country means the United Kingdom (decision 0023).
_UK_COUNTRY_KEY = "United Kingdom"
_UK_NATION_NAMES = frozenset(
    fold(name)
    for name in (
        "United Kingdom",
        "UK",
        "U.K.",
        "Great Britain",
        "Britain",
        "England",
        "Scotland",
        "Wales",
        "Northern Ireland",
    )
)


# The UK as a place with no country given (decision 0023): "UK" is an alias of India's
# Uttarakhand, not of the UK entry, so these names go to the country entry directly. England,
# Scotland and Wales are regions and match as regions.
_UK_COUNTRY_NAMES = frozenset(
    fold(name) for name in ("United Kingdom", "UK", "U.K.", "Britain", "Great Britain")
)


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    country: str
    kind: str  # "country", "region" or "place"
    aliases: tuple[str, ...] = ()


def _at_most_100(text: str) -> str:
    """No listed name is near 100 characters. A check, not `max_length`, so the schema the
    classifier sends the model (and its recorded requests) stays the same."""
    if len(text) > 100:
        raise ValueError("longer than 100 characters")
    return text


class PlaceAsk(BaseModel):
    """A place as the model read it from the question. Never used as written."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: Annotated[str, AfterValidator(_at_most_100)]
    country: Annotated[str, AfterValidator(_at_most_100)] | None = None


@cache
def _raw() -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(_DATA.read_text(encoding="utf-8"))
    return raw


@cache
def places() -> tuple[Place, ...]:
    rows: list[Place] = []
    for country, entries in _raw()["places"].items():
        for row in entries:
            # row[4], the map's position [lat, lon], is not read here.
            aliases = tuple(row[3]) if len(row) > 3 else ()
            rows.append(Place(row[0], row[1], country, row[2], aliases))
    return tuple(rows)


@cache
def _index(all_places: tuple[Place, ...]) -> dict[str, tuple[Place, ...]]:
    index: dict[str, list[Place]] = {}
    for place in all_places:
        for name in (place.name, *place.aliases):
            bucket = index.setdefault(fold(name), [])
            if place not in bucket:
                bucket.append(place)
    return {key: tuple(value) for key, value in index.items()}


@cache
def _country_names(all_places: tuple[Place, ...]) -> dict[str, tuple[str, ...]]:
    """Folded country name or alias -> every country key that has it ("Congo" is two)."""
    names: dict[str, list[str]] = {}
    for place in all_places:
        if place.kind == "country":
            for name in (place.name, *place.aliases):
                bucket = names.setdefault(fold(name), [])
                if place.country not in bucket:
                    bucket.append(place.country)
    return {key: tuple(value) for key, value in names.items()}


def _one_in_country(entries: Sequence[Place], name: str) -> Place | None:
    """The single entry for `name` among entries of one country; an entry's own name beats
    another entry's alias ("Lisbon" is the city, not the district). Else None."""
    own = [place for place in entries if fold(place.name) == name]
    pool = own or list(entries)
    return pool[0] if len(pool) == 1 else None


@dataclass(frozen=True)
class OnePlace:
    place: Place


@dataclass(frozen=True)
class SeveralPlaces:
    places: tuple[Place, ...]  # 2 to 7, each choosable


@dataclass(frozen=True)
class TooManyPlaces:
    name: str  # the list's own spelling, never the traveller's words


@dataclass(frozen=True)
class WhichTown:
    names: tuple[str, ...]  # countries or regions, none of which can be a trip's place


@dataclass(frozen=True)
class MorePlaces:
    """More places than one question holds, though no single name has too many."""


@dataclass(frozen=True)
class NoPlace:
    reason: Literal["none", "unknown"]


Matched = OnePlace | SeveralPlaces | TooManyPlaces | WhichTown | MorePlaces | NoPlace


@dataclass(frozen=True)
class _Island:
    position: GeoPoint
    facts_at: FactsPoint | None  # None: a city-state, read at its own position


@cache
def _islands() -> dict[str, _Island]:
    rows = json.loads(_ISLANDS.read_text(encoding="utf-8"))["islands"]
    found: dict[str, _Island] = {}
    for row in rows:
        lat, lon = row["island_position"]
        facts_at = None
        if row["town_id"] is not None:
            town_lat, town_lon = row["town_position"]
            facts_at = FactsPoint(
                name=row["town_name"], position=GeoPoint(lat=town_lat, lon=town_lon)
            )
        found[row["island_id"]] = _Island(GeoPoint(lat=lat, lon=lon), facts_at)
    return found


@cache
def _positions() -> dict[str, GeoPoint]:
    """Each entry's own position (row[4]); an entry with none is left out, never 0, 0."""
    found = {}
    for entries in _raw()["places"].values():
        for row in entries:
            if len(row) > 4 and row[4]:
                found[row[0]] = GeoPoint(lat=row[4][0], lon=row[4][1])
    return found


@cache
def _links() -> dict[str, int]:
    """The sitelink count of each place that shares a name, by Wikidata ID."""
    links: dict[str, int] = json.loads(_LINKS.read_text(encoding="utf-8"))["links"]
    return links


def place_order(place_id: str, country: str, name: str) -> tuple[bool, int, str, str, str]:
    """The sort key of places offered together: best known first, then country, name and ID. A
    place with no figure comes after those that have one."""
    links = _links().get(place_id)
    return (links is None, -(links or 0), country, name, place_id)


def list_label() -> SourceLabel:
    """The Cached label of the place list, for a question that offers places from it."""
    source = _raw()["source"]
    return SourceLabel(
        status="cached",
        source=source["name"],
        source_url=source["url"],
        data_date=source["downloaded"],
        date_kind="downloaded",
    )


def _choosable(place: Place) -> bool:
    return place.kind == "place" or place.id in _islands()


def about_place(place: Place) -> TripPlace:
    """Any listed place as the contract describes it; `kind` says what it is."""
    island = _islands().get(place.id)
    kind: PlaceKind
    if island is not None:
        kind = "island" if island.facts_at is not None else "town"
    elif place.kind == "place":
        kind = "town"
    else:
        kind = "country" if place.kind == "country" else "region"
    return TripPlace(
        id=place.id,
        name=place.name,
        country=place.country,
        country_code=country_code_for(place.id, place.country),
        kind=kind,
        position=_positions().get(place.id) or (island.position if island else None),
        facts_at=island.facts_at if island else None,
    )


def trip_place(place: Place) -> TripPlace | None:
    """None: a country or region that can't be a trip's place."""
    return about_place(place) if _choosable(place) else None


def _candidates(ask: PlaceAsk) -> list[Place]:
    """The places one name could mean, at most one group for each country."""
    name = fold(ask.name)
    if not name:
        return []
    all_places = places()
    found: Sequence[Place] = _index(all_places).get(name, ())
    country = fold(ask.country) if ask.country is not None else ""
    if country:
        if country in _UK_NATION_NAMES:
            keys: tuple[str, ...] = (_UK_COUNTRY_KEY,)
        else:
            keys = _country_names(all_places).get(country, (country,))
        found = in_countries(found, keys)
    if name in _UK_COUNTRY_NAMES and (not country or country in _UK_NATION_NAMES):
        uk = [p for p in all_places if p.kind == "country" and p.country == _UK_COUNTRY_KEY]
        if len(uk) == 1:
            return uk
    countries = [place for place in found if place.kind == "country"]
    own = [place for place in countries if fold(place.name) == name]
    if len(own) == 1:
        return own
    # A country known by this name only as an alias gives way to a listed island called it.
    islands = [p for p in found if p.id in _islands() and fold(p.name) == name]
    if len(countries) == 1 and not islands:
        return countries
    by_country: dict[str, list[Place]] = {}
    for place in found:
        if place.kind != "country" or place.id in _islands():
            by_country.setdefault(place.country, []).append(place)
    matches: list[Place] = []
    for entries in by_country.values():
        pool = [place for place in entries if _choosable(place)] or entries
        matches += [place for place in pool if fold(place.name) == name] or pool
    return matches


def listed_place(place_id: str, country: str | None = None) -> TripPlace | None:
    """The listed place with this ID. `country` picks the listing of an ID that is listed under
    several (Jerusalem); a country the list no longer has it under gives the listing there is."""
    found = [place for place in places() if place.id == place_id]
    if not found:
        return None
    return about_place(next((p for p in found if p.country == country), found[0]))


@cache
def _listed_in_several() -> frozenset[str]:
    seen: set[str] = set()
    several: set[str] = set()
    for place in places():
        (several if place.id in seen else seen).add(place.id)
    return frozenset(several)


def same_place(one: TripPlace | PlaceRef, other: TripPlace | PlaceRef) -> bool:
    """Whether two are the same listing. The country counts only for an ID listed under several:
    a place saved before it moved to another country is still the same place."""
    if one.id != other.id:
        return False
    return one.country == other.country or one.id not in _listed_in_several()


def in_countries(found: Sequence[Place], keys: Sequence[str]) -> list[Place]:
    """The entries of `found` in one of the countries `keys`. When there are none, those the list
    once had there ("Dakhla, Morocco"): each under the country it is listed under today."""
    wanted = {fold(key) for key in keys}
    listed = [place for place in found if fold(place.country) in wanted]
    if listed:
        return listed
    formerly = _raw().get("formerly", {})
    return [p for p in found if wanted & {fold(c) for c in formerly.get(p.id, ())}]


def countries_of(ask: PlaceAsk) -> frozenset[str]:
    """The countries of the places one name could mean; none for a name the list doesn't have."""
    return frozenset(place.country for place in _candidates(ask))


def listed_name(words: str) -> str | None:
    """The list's spelling of a place whose own name these words are (never an alias), to show
    the traveller. Where the list spells it two ways, theirs, else the first in order."""
    name = fold(words)
    found = _index(places()).get(name, ())
    spellings = {place.name for place in found if fold(place.name) == name}
    if words.strip() in spellings:
        return words.strip()
    return min(spellings, default=None)


def ends_a_place(first: str, second: str) -> bool:
    """Whether `second` says where a place called `first` is, so that "Rome, Italy" is one
    place: a country, or a region that no town of the same country shares a name with. A town
    elsewhere with the same name doesn't count ("Cancun, Mexico"). A country the list once had
    the place in still counts ("Yalta, Russia")."""
    index = _index(places())
    named = [p for p in index.get(fold(second), ()) if fold(p.name) == fold(second)]
    towns = {p.country for p in named if p.kind == "place"}
    countries = {
        p.country
        for p in named
        if p.kind == "country" or (p.kind == "region" and p.country not in towns)
    }
    formerly = _raw().get("formerly", {})
    return any(
        fold(p.name) == fold(first)
        and p.name != second
        and not countries.isdisjoint((p.country, *formerly.get(p.id, ())))
        for p in index.get(fold(first), ())
    )


def meanings(ask: PlaceAsk) -> list[Place]:
    """Every place the name could mean, towns, regions and countries alike. Where one country
    answers only because the name is a short form of its own ("Salvador"), the places whose own
    name it is count too; where it is the country's own name, the regions elsewhere called it
    count (Georgia, the US state)."""
    found = _candidates(ask)
    name = fold(ask.name)
    if ask.country is not None or len(found) != 1:
        return found
    (only,) = found
    if only.kind != "country":
        return found
    own = [p for p in _index(places()).get(name, ()) if fold(p.name) == name and p != only]
    if fold(only.name) == name:
        own = [p for p in own if p.kind == "region" and p.country != only.country]
    return found + own


def _offerable(found: Sequence[Place]) -> list[Place]:
    """Only a town or an island can be offered, so others give way when there is one."""
    return [place for place in found if _choosable(place)] or list(found)


def could_mean(ask: PlaceAsk, place: TripPlace) -> bool:
    """Whether this name could mean `place`, however many places share it: `match` gives none of
    them when there are more than a question can offer ("Victoria")."""
    return any(same_place(place, about_place(found)) for found in _offerable(_candidates(ask)))


def match(asks: Sequence[PlaceAsk]) -> Matched:
    """The place or places the traveller named. Two named places give `SeveralPlaces`."""
    named = [ask for ask in asks if fold(ask.name)]
    if not named:
        return NoPlace(reason="none")
    each = [(fold(ask.name), _candidates(ask)) for ask in named]
    # By ID and country: one ID listed under two countries is two places to choose between.
    listings = {(place.id, place.country): place for _, found in each for place in found}
    pool = _offerable(list(listings.values()))
    if not pool:
        return NoPlace(reason="unknown")
    if len(pool) == 1:
        return OnePlace(pool[0])
    for name, found in each:
        matches = _offerable(found)
        if len(matches) > MAX_PLACES:
            own = next((p.name for p in matches if fold(p.name) == name), matches[0].name)
            return TooManyPlaces(name=own)
    if len(pool) > MAX_PLACES:
        return MorePlaces()
    if not _choosable(pool[0]):
        return WhichTown(tuple(dict.fromkeys(place.name for place in pool)))
    # Each name's places together, in the order asked; a place with a unique name has no figure,
    # so ordering by the figures alone would put it after every place of the other name.
    asked: dict[tuple[str, str], int] = {}
    for n, (_, found) in enumerate(each):
        for place in found:
            asked.setdefault((place.id, place.country), n)
    return SeveralPlaces(
        tuple(
            sorted(
                pool,
                key=lambda p: (asked[p.id, p.country], place_order(p.id, p.country, p.name)),
            )
        )
    )
