"""The only way to make a web-search query (design 2026-12-04, "Building the query").

Web search keeps every query for good (data sources), so nothing the traveller typed may reach
it. A model reads the question and answers with a place and a topic ID; code never trusts
either. `build_query` accepts the answer only when the topic is on the fixed list
(`search_topics.TOPICS`) and the place is one entry of `data/places.json`, then writes the query
from those two entries alone: `"<name>, <country> <topic words>"`, or `"<name> <topic words>"`
for a country. The query holds list words only, so it cannot hold a name, date, number, airport,
email or health detail.

Rules, in order: the topic, then how many places were asked, then the match.
- A country given is matched by name and country; a country's own name wins (Luxembourg).
- A UK nation or "UK" given as the country means the country entry "United Kingdom" ("Cardiff,
  Wales"). UK places are entries like any other (decision 0023, 13 Dec 2026), so a UK-only name is
  searched and a name in the UK and abroad asks which country. The departure is not checked: a
  departure city the traveller asks about is searched like any place (owner: "Allow it").
- With no country, or with the UK or a UK nation as the country, "UK", "U.K.", "United Kingdom",
  "Britain" and "Great Britain" mean the UK country entry: "UK" is also an alias of India's
  Uttarakhand, which must not win (an explicit India still finds it).
- Within one country, an entry's own name beats another entry's alias. Matches in different
  countries are never ranked.
- A name that several entries share, in more than one country, also asks which country; the
  question names an entry whose own name is the one asked, when there is one.

`SearchQuery` checks itself when it is made: its topic must be on the list and its place one
entry of the file, so no other code can make a query from its own words. The file is read and
parsed once per process, at start-up (`warm`, called from the app's lifespan).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from app.tools.folding import fold
from app.tools.search_topics import TOPICS

_DATA = Path(__file__).resolve().parent.parent / "data" / "places.json"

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


class NotSearchable(BaseModel):
    """Why nothing was searched. `name` is set only for `which_country`."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["not_searchable"] = "not_searchable"
    reason: Literal["no_topic", "no_place", "two_places", "which_country"]
    name: str | None = None


@dataclass(frozen=True)
class SearchQuery:
    """A query made only of list words. Refused when made with anything else."""

    place: Place
    topic: str

    def __post_init__(self) -> None:
        if self.topic not in TOPICS:
            raise ValueError("the topic is not on the topic list")
        if self.place not in _listed(places()):
            raise ValueError("the place is not on the place list")

    @property
    def _place_part(self) -> str:
        if self.place.kind == "country":
            return self.place.name
        return f"{self.place.name}, {self.place.country}"

    @property
    def text(self) -> str:
        """The query sent: list words only."""
        return f"{self._place_part} {TOPICS[self.topic]}"

    @property
    def label(self) -> str:
        """What the traveller sees, so they know exactly what was searched."""
        return f"{self._place_part} · {TOPICS[self.topic]}"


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
def _listed(all_places: tuple[Place, ...]) -> frozenset[Place]:
    return frozenset(all_places)


def warm() -> None:
    """Read and index the file now, so no request waits about a second for it."""
    all_places = places()
    _listed(all_places)
    _index(all_places)
    _country_names(all_places)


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


def build_query(asks: Sequence[PlaceAsk], topic: str | None) -> SearchQuery | NotSearchable:
    if topic is None or topic not in TOPICS:
        return NotSearchable(reason="no_topic")
    if len(asks) > 1:
        return NotSearchable(reason="two_places")
    if not asks:
        return NotSearchable(reason="no_place")
    ask = asks[0]
    name = fold(ask.name)
    if not name:
        return NotSearchable(reason="no_place")
    all_places = places()
    found = _index(all_places).get(name, ())

    if ask.country is not None and fold(ask.country):
        country = fold(ask.country)
        # An asked country can match several ("Congo"): try each, never pick by file order. A UK
        # nation means the United Kingdom.
        if country in _UK_NATION_NAMES:
            keys: tuple[str, ...] = (_UK_COUNTRY_KEY,)
        else:
            keys = _country_names(all_places).get(country, (country,))
        if _UK_COUNTRY_KEY in keys and name in _UK_COUNTRY_NAMES:
            uk = [p for p in all_places if p.kind == "country" and p.country == _UK_COUNTRY_KEY]
            if len(uk) == 1:
                return SearchQuery(place=uk[0], topic=topic)
        matches: list[Place] = []
        for key in keys:
            in_country = [place for place in found if fold(place.country) == fold(key)]
            countries = [place for place in in_country if place.kind == "country"]
            match = _one_in_country(countries or in_country, name)
            if match is not None:
                matches.append(match)
        if not matches:
            return NotSearchable(reason="no_place")
        if len(matches) > 1:
            named = next(
                (place.name for place in matches if fold(place.name) == name), ask.name.strip()
            )
            return NotSearchable(reason="which_country", name=named)
        return SearchQuery(place=matches[0], topic=topic)

    if name in _UK_COUNTRY_NAMES:
        uk = [p for p in all_places if p.kind == "country" and p.country == _UK_COUNTRY_KEY]
        if len(uk) == 1:
            return SearchQuery(place=uk[0], topic=topic)
    countries = [place for place in found if place.kind == "country"]
    if len(countries) == 1:
        return SearchQuery(place=countries[0], topic=topic)
    if not found:
        return NotSearchable(reason="no_place")
    by_country: dict[str, list[Place]] = {}
    for place in found:
        by_country.setdefault(place.country, []).append(place)
    if len(by_country) > 1:
        # Matches in different countries are never ranked: always ask, naming an entry called
        # what was asked ("Bali", not "Bali District", which has "Bali" only as an alias).
        named = next((place.name for place in found if fold(place.name) == name), ask.name.strip())
        return NotSearchable(reason="which_country", name=named)
    match = _one_in_country(found, name)
    if match is None:
        return NotSearchable(reason="no_place")
    return SearchQuery(place=match, topic=topic)
