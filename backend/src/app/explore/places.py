"""The place list as Explore reads it: slugs, lookup and search (issue #326).

The list is `app/data/places.json` (Wikidata, CC0). A slug is the lower-case ASCII of the name
(the standard library's `unicodedata`); a name shared across countries adds "-{country}"; a slug
still shared inside one country adds "-{qid}" in lower case to every member of that group, so a
slug stays the same when the list is refreshed. A place with no position keeps `position=None`,
never 0, 0 (decision 0011, rule 4).

Search matches the start of a name or alias with case, accents and punctuation folded by the
chat's `fold` (`app/tools/folding.py`). The file is read once per process (`warm`).
"""

from __future__ import annotations

import bisect
import json
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.contract.explore import ExplorePlace
from app.contract.widgets._parts import GeoPoint
from app.sources.osm_dining import distance_metres
from app.tools.folding import fold
from app.tools.place_match import place_order

_DATA = Path(__file__).resolve().parent.parent / "data" / "places.json"
MAX_RESULTS = 8
MIN_QUERY = 2
_MAX_SCANNED = 600  # the longest run of matches ranked for one query


@dataclass(frozen=True)
class Entry:
    """A listed place, its aliases and the country's Wikidata ID (None if the list has none)."""

    place: ExplorePlace
    aliases: tuple[str, ...]
    country_qid: str | None
    kind: str  # "country", "region" or "place"


def slug_stem(name: str) -> str:
    """Lower-case ASCII words joined by "-". Accents fold away ("Zürich" is "zurich"); a name
    with no ASCII letters or digits gives "" (the caller then uses the QID)."""
    folded = fold(name)
    decomposed = unicodedata.normalize("NFKD", folded)
    ascii_text = decomposed.encode("ascii", "ignore").decode("ascii")
    return "-".join(ascii_text.split())


def _position(raw: Any) -> GeoPoint | None:
    if not isinstance(raw, list) or len(raw) != 2:
        return None
    try:
        return GeoPoint(lat=raw[0], lon=raw[1])
    except (ValidationError, TypeError):
        return None


@cache
def all_places() -> tuple[Entry, ...]:
    raw: dict[str, Any] = json.loads(_DATA.read_text(encoding="utf-8"))["places"]
    rows: list[tuple[str, list[Any]]] = [(c, r) for c, entries in raw.items() for r in entries]
    country_qids = {c: r[0] for c, r in rows if r[2] == "country"}

    stems = [slug_stem(r[1]) or r[0].lower() for _, r in rows]
    countries_of: dict[str, set[str]] = defaultdict(set)
    for (country, _), stem in zip(rows, stems, strict=True):
        countries_of[stem].add(country)
    slugs = [
        f"{stem}-{slug_stem(country) or 'country'}" if len(countries_of[stem]) > 1 else stem
        for (country, _), stem in zip(rows, stems, strict=True)
    ]
    # A slug still shared (one country, or two stems that met): every member adds its QID.
    sharing: dict[str, int] = defaultdict(int)
    for slug in slugs:
        sharing[slug] += 1
    slugs = [
        f"{slug}-{r[0].lower()}" if sharing[slug] > 1 else slug
        for slug, (_, r) in zip(slugs, rows, strict=True)
    ]
    entries = [
        Entry(
            place=ExplorePlace(
                qid=r[0],
                name=r[1],
                country=country,
                slug=slug,
                position=_position(r[4] if len(r) > 4 else None),
            ),
            aliases=tuple(r[3]) if len(r) > 3 else (),
            country_qid=country_qids.get(country),
            kind=r[2],
        )
        for slug, (country, r) in zip(slugs, rows, strict=True)
    ]
    return tuple(entries)


@cache
def _by_slug() -> dict[str, Entry]:
    return {e.place.slug: e for e in all_places()}


@cache
def _shared_names() -> dict[str, tuple[Entry, ...]]:
    """A stem or "stem-country" that more than one place shares -> those places. A request for
    such a name is not a place: it asks which one ("Which country is York in?")."""
    groups: dict[str, list[Entry]] = defaultdict(list)
    for entry in all_places():
        stem = slug_stem(entry.place.name)
        if not stem:
            continue
        if entry.kind != "place":
            continue  # Explore opens towns and cities only
        groups[stem].append(entry)
        groups[f"{stem}-{slug_stem(entry.place.country)}"].append(entry)
    return {k: tuple(v) for k, v in groups.items() if len(v) > 1 and k not in _by_slug()}


@cache
def _former() -> dict[str, list[str]]:
    """Each place's ID and the countries the disputed-places table took it from."""
    former: dict[str, list[str]] = json.loads(_DATA.read_text(encoding="utf-8")).get("formerly", {})
    return former


@cache
def _town_names() -> dict[str, tuple[Entry, ...]]:
    """A stem or "stem-country" -> every town or city with that name, however many. A bare name
    is not always a slug: a region or country elsewhere can take it (Paraná, Argentina, takes
    "parana" from the town in Brazil), and then the town's own slug is "parana-brazil"."""
    groups: dict[str, list[Entry]] = defaultdict(list)
    for entry in all_places():
        stem = slug_stem(entry.place.name)
        if not stem or entry.kind != "place":
            continue
        groups[stem].append(entry)
        groups[f"{stem}-{slug_stem(entry.place.country)}"].append(entry)
    # A link saved with a former country ("yalta-russia") still opens the place, unless a town
    # listed there today takes that name.
    moved: dict[str, list[Entry]] = defaultdict(list)
    for entry in all_places():
        stem = slug_stem(entry.place.name)
        if not stem or entry.kind != "place":
            continue
        for country in _former().get(entry.place.qid, ()):
            moved[f"{stem}-{slug_stem(country)}"].append(entry)
    for name, entries in moved.items():
        if name not in groups:
            groups[name] = entries
    return {k: tuple(v) for k, v in groups.items()}


def find(slug: str) -> Entry | None:
    return _by_slug().get(slug)


def resolve(slug: str) -> Entry | None:
    """The place a slug means: an exact slug, else the one town or city of that name (or name and
    country) when exactly one has it. None when there is none, or several (see `choices`)."""
    exact = _by_slug().get(slug)
    if exact is not None:
        return exact
    named = _town_names().get(slug, ())
    return named[0] if len(named) == 1 else None


def towns_for(entry: Entry, limit: int = MAX_RESULTS) -> tuple[Entry, ...]:
    """The towns and cities to offer for a country or region, which Explore does not open
    (owner, 14 Dec 2026: "Towns and cities only (Recommended)"). The list holds no population,
    so "largest" is not known: these are the `limit` places of the same country nearest the
    country's or region's own listed position, nearest first; by name when it has no position."""
    towns = [
        e for e in all_places() if e.kind == "place" and e.place.country == entry.place.country
    ]
    centre = entry.place.position
    if centre is None:
        towns.sort(key=lambda e: (e.place.name, e.place.qid))
    else:
        far = float("inf")
        towns.sort(
            key=lambda e: (
                distance_metres(centre, e.place.position) if e.place.position else far,
                e.place.qid,
            )
        )
    return tuple(towns[:limit])


def _order(entry: Entry) -> tuple[bool, int, str, str, str]:
    return place_order(entry.place.qid, entry.place.country, entry.place.name)


def choices(slug: str) -> tuple[Entry, ...]:
    """The places a shared name could mean, best known first; () when the slug is not one."""
    return tuple(sorted(_shared_names().get(slug, ()), key=_order))


@cache
def _index() -> tuple[list[str], list[tuple[Entry, bool]]]:
    """(sorted folded keys, parallel (entry, is_alias)) for prefix search with `bisect`."""
    pairs: list[tuple[str, int, Entry, bool]] = []
    for position, entry in enumerate(all_places()):
        if entry.kind != "place":
            continue  # towns and cities only (owner, 14 Dec 2026)
        names = [(entry.place.name, False), *((alias, True) for alias in entry.aliases)]
        seen: set[str] = set()
        for name, is_alias in names:
            key = fold(name)
            if key and key not in seen:
                seen.add(key)
                pairs.append((key, position, entry, is_alias))
    pairs.sort(key=lambda p: (p[0], p[1]))
    return [p[0] for p in pairs], [(p[2], p[3]) for p in pairs]


def search(query: str) -> list[ExplorePlace]:
    """At most 8 places whose name or alias starts with `query`; a query under 2 characters gives
    []. An exact name comes first, then a name before an alias, then the shorter name; places of
    one name come best known first."""
    needle = fold(query)
    if len(needle) < MIN_QUERY:
        return []
    keys, rows = _index()
    start = bisect.bisect_left(keys, needle)
    ranked: dict[str, tuple[tuple[Any, ...], Entry]] = {}
    for i in range(start, min(start + _MAX_SCANNED, len(keys))):
        if not keys[i].startswith(needle):
            break
        entry, is_alias = rows[i]
        rank = (keys[i] != needle, is_alias, len(keys[i]), keys[i], _order(entry))
        known = ranked.get(entry.place.slug)
        if known is None or rank < known[0]:
            ranked[entry.place.slug] = (rank, entry)
    best = sorted(ranked.values(), key=lambda pair: pair[0])
    return [entry.place for _, entry in best[:MAX_RESULTS]]


def warm() -> None:
    """Read and index the file now, so no request waits for it."""
    all_places()
    _by_slug()
    _shared_names()
    _town_names()
    _index()
