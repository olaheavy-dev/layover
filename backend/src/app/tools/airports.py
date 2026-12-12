"""Find where the traveller flies from: a UK airport, a city's airports, or a clear "no".

The data is `data/uk_airports.json`: UK airports with scheduled service (OurAirports), city groups
(Wikidata "place served by transport hub", P931) and a short list of airports elsewhere, so a
foreign city can be told "not a UK airport". Nothing here is typed by hand: labels come from the
file. Each airport's `lat` and `lon` (the map's arc, #240) are not read here.

Labels. An airport is "<OurAirports name without a trailing ' Airport'> (<IATA>)", for example
"London Heathrow (LHR)" from "London Heathrow Airport". A name with no trailing "Airport" is kept
whole ("Colonsay Airstrip (CSA)"). A group is "Any <Wikidata label> airport", for example
"Any London airport" (approved wording).

Option values for the brief's `choices` widget: an airport's IATA code, or a group's `value`
(such as `any-london`); `group_value` gives either.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.contract.common import SourceLabel
from app.contract.intent import Departure

_DATA = Path(__file__).resolve().parent.parent / "data" / "uk_airports.json"


@dataclass(frozen=True)
class Found:
    """One departure matched."""

    departure: Departure


@dataclass(frozen=True)
class Choose:
    """Several fit: the traveller picks. A city group, when there is one, comes first."""

    options: list[Departure]


@dataclass(frozen=True)
class NotUK:
    """The text names an airport or city outside the UK."""

    text: str


@dataclass(frozen=True)
class NoMatch:
    """Nothing in the data fits the text."""

    text: str


DepartureMatch = Found | Choose | NotUK | NoMatch


def _normalise(text: str) -> str:
    """Lower case, no accents, one space between words, so "Málaga" and " malaga " match."""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", folded.casefold()).split())


def _pieces(municipality: str) -> tuple[str, ...]:
    """Split a municipality into places: "Paris (Orly, Val-de-Marne)" gives three."""
    return tuple(p for p in (_normalise(part) for part in re.split(r"[,()]", municipality)) if p)


def _strip_airport_word(text: str) -> str:
    return re.sub(r"( airports?)+$", "", text)


def _has_phrase(haystack: str, phrase: str) -> bool:
    """The phrase appears in the haystack as whole words."""
    return f" {phrase} " in f" {haystack} "


@dataclass(frozen=True)
class _Airport:
    code: str
    name_words: str
    places: tuple[str, ...]
    departure: Departure


@dataclass(frozen=True)
class _Group:
    label_words: str
    value: str
    codes: tuple[str, ...]
    departure: Departure


@dataclass(frozen=True)
class _Data:
    labels: tuple[SourceLabel, SourceLabel]
    airports: tuple[_Airport, ...]
    groups: tuple[_Group, ...]
    elsewhere_codes: frozenset[str]
    elsewhere_places: frozenset[str]


def _airport_label(row: dict[str, Any]) -> str:
    return f"{re.sub(r' Airport$', '', row['name'])} ({row['iata']})"


@cache
def _load() -> _Data:
    """Read the data file once."""
    raw = json.loads(_DATA.read_text(encoding="utf-8"))
    airports = tuple(
        _Airport(
            code=row["iata"],
            name_words=_normalise(row["name"]),
            places=_pieces(row["municipality"]),
            departure=Departure(kind="airport", codes=[row["iata"]], label=_airport_label(row)),
        )
        for row in raw["airports"]
    )
    groups = tuple(
        _Group(
            label_words=_normalise(row["label"]),
            value=row["value"],
            codes=tuple(row["codes"]),
            departure=Departure(
                kind="city_group", codes=list(row["codes"]), label=f"Any {row['label']} airport"
            ),
        )
        for row in raw["city_groups"]
    )
    return _Data(
        labels=(_label(raw["airports_source"]), _label(raw["city_groups_source"])),
        airports=airports,
        groups=groups,
        elsewhere_codes=frozenset(row["iata"] for row in raw["elsewhere"]),
        elsewhere_places=frozenset(
            p for row in raw["elsewhere"] for p in _pieces(row["municipality"])
        ),
    )


def _label(source: dict[str, Any]) -> SourceLabel:
    """A dataset's Cached label: its name, page and the day the file was downloaded."""
    return SourceLabel(
        status="cached",
        source=source["name"],
        source_url=source["page"],
        data_date=source["downloaded"],
        date_kind="downloaded",
    )


def source_labels(with_groups: bool) -> list[SourceLabel]:
    """The labels for options from this file: OurAirports, and Wikidata when a group is offered
    (decision 0011, rule 2: a cached value shows its age)."""
    airports, groups = _load().labels
    return [airports, groups] if with_groups else [airports]


def group_value(departure: Departure) -> str:
    """The `choices` option value: the IATA code, or the group's `value` such as "any-london"."""
    if departure.kind == "airport":
        return departure.codes[0]
    for group in _load().groups:
        if list(group.codes) == departure.codes:
            return group.value
    raise ValueError(f"no city group has the codes {departure.codes}")


def _choose_for(group: _Group) -> Choose:
    by_code = {a.code: a.departure for a in _load().airports}
    return Choose([group.departure, *(by_code[code] for code in group.codes)])


def find_departure(text: str) -> DepartureMatch:
    """Match what the traveller typed to a UK airport, a choice, a non-UK place, or nothing.

    Case, accents, repeated spaces and a trailing "airport" or "airports" are ignored. An exact
    code of a listed airport is found at once. A place name is matched, as whole words, against
    group labels, airport names and airport municipalities.
    """
    words = _strip_airport_word(_normalise(text))
    if not words:
        return NoMatch(text)
    data = _load()

    for airport in data.airports:
        if words == airport.code.lower():
            return Found(airport.departure)

    wanted = words.removeprefix("any ")
    for group in data.groups:
        if wanted == group.label_words:
            return _choose_for(group)

    matched = [
        a
        for a in data.airports
        if _has_phrase(a.name_words, words) or any(_has_phrase(p, words) for p in a.places)
    ]
    if len(matched) == 1:
        return Found(matched[0].departure)
    if matched:
        codes = {a.code for a in matched}
        for group in data.groups:
            if codes <= set(group.codes):
                return _choose_for(group)
        return Choose([a.departure for a in matched])

    if text.strip().upper() in data.elsewhere_codes or words in data.elsewhere_places:
        return NotUK(text)
    return NoMatch(text)


class DepartureAnswer(BaseModel):
    """`find_departure`'s answer as data, for an MCP client: one airport or group (`found`), the
    options to choose from (`choose`), a place outside the UK (`not_uk`), or nothing (`no_match`).
    Every option comes from the data file."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    result: Literal["found", "choose", "not_uk", "no_match"]
    options: list[Departure] = []


def departure_answer(text: str) -> DepartureAnswer:
    """`find_departure` for an MCP client (Layover's MCP server serves this)."""
    match find_departure(text):
        case Found(departure):
            return DepartureAnswer(result="found", options=[departure])
        case Choose(options):
            return DepartureAnswer(result="choose", options=options)
        case NotUK():
            return DepartureAnswer(result="not_uk")
        case NoMatch():
            return DepartureAnswer(result="no_match")
