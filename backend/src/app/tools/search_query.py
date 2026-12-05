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
- A name that is also a UK place name (`uk_names` in the file) and has no country is not guessed:
  the traveller is asked which country. UK places are never searchable.
- An entry's own name beats another entry's alias.
- A name that several entries share, in more than one country, also asks which country.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.tools.folding import fold
from app.tools.search_topics import TOPICS

_DATA = Path(__file__).resolve().parent.parent / "data" / "places.json"

# What a traveller may call the United Kingdom, folded. Layover never searches these.
_UK_COUNTRY_NAMES = frozenset(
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


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    country: str
    kind: str  # "country", "region" or "place"
    aliases: tuple[str, ...] = ()


class PlaceAsk(BaseModel):
    """A place as the model read it from the question. Never used as written."""

    model_config = ConfigDict(frozen=True)

    name: str
    country: str | None = None


class NotSearchable(BaseModel):
    """Why nothing was searched. `name` is set only for `which_country`."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["not_searchable"] = "not_searchable"
    reason: Literal["no_topic", "no_place", "two_places", "which_country"]
    name: str | None = None


@dataclass(frozen=True)
class SearchQuery:
    place: Place
    topic: str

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


def _raw() -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(_DATA.read_text(encoding="utf-8"))
    return raw


@cache
def places() -> tuple[Place, ...]:
    rows: list[Place] = []
    for country, entries in _raw()["places"].items():
        for row in entries:
            aliases = tuple(row[3]) if len(row) > 3 else ()
            rows.append(Place(row[0], row[1], country, row[2], aliases))
    return tuple(rows)


@cache
def _uk_names() -> dict[str, str]:
    """Folded UK place name -> the name as the file writes it."""
    return {fold(name): name for name in _raw()["uk_names"]}


@cache
def _index(all_places: tuple[Place, ...]) -> dict[str, tuple[Place, ...]]:
    index: dict[str, list[Place]] = {}
    for place in all_places:
        for name in (place.name, *place.aliases):
            bucket = index.setdefault(fold(name), [])
            if place not in bucket:
                bucket.append(place)
    return {key: tuple(value) for key, value in index.items()}


def _country_matches(place: Place, asked_country: str) -> bool:
    return fold(place.country) == asked_country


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
    found = _index(places()).get(name, ())
    # An entry's own name beats another entry's alias ("Lisbon" is the city, not the district).
    by_name = tuple(place for place in found if fold(place.name) == name)
    found = by_name or found

    if ask.country is not None and fold(ask.country):
        country = fold(ask.country)
        if country in _UK_COUNTRY_NAMES:
            return NotSearchable(reason="no_place")
        in_country = [place for place in found if _country_matches(place, country)]
        if len(in_country) > 1:
            in_country = [place for place in in_country if place.kind == "country"]
        if len(in_country) == 1:
            return SearchQuery(place=in_country[0], topic=topic)
        return NotSearchable(reason="no_place")

    countries = [place for place in found if place.kind == "country"]
    if len(countries) == 1:
        return SearchQuery(place=countries[0], topic=topic)
    uk_name = _uk_names().get(name)
    if uk_name is not None:
        return NotSearchable(reason="which_country", name=uk_name)
    if len(found) == 1:
        return SearchQuery(place=found[0], topic=topic)
    if len({place.country for place in found}) > 1:
        return NotSearchable(reason="which_country", name=found[0].name)
    return NotSearchable(reason="no_place")
