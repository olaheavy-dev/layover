"""Places for the fact tests. IDs and positions are the entries in `app/data/places.json`
(Wikidata, CC0) and, for Tenerife, `app/data/trip_islands.json`."""

from __future__ import annotations

from datetime import date

from app.brief.travel_time import TravelTime
from app.contract.common import GeoPoint
from app.contract.place import FactsPoint, TripPlace


def _place(place_id: str, name: str, country: str, code: str, lat: float, lon: float) -> TripPlace:
    return TripPlace(
        id=place_id,
        name=name,
        country=country,
        country_code=code,
        kind="town",
        position=GeoPoint(lat=lat, lon=lon),
        facts_at=None,
    )


LISBON = _place("Q597", "Lisbon", "Portugal", "PT", 38.708, -9.139)
TROMSO = _place("Q42328401", "Tromsø", "Norway", "NO", 69.6517, 18.9556)
AUCKLAND = _place("Q37100", "Auckland", "New Zealand", "NZ", -36.8492, 174.7653)
NEW_YORK = _place("Q60", "New York City", "United States", "US", 40.7128, -74.0061)
KATHMANDU = _place("Q3037", "Kathmandu", "Nepal", "NP", 27.71, 85.32)
REYKJAVIK = _place("Q1764", "Reykjavík", "Iceland", "IS", 64.1475, -21.935)
LONDON = _place("Q84", "London", "United Kingdom", "GB", 51.5072, -0.1275)
URUMQI = _place("Q16959", "Ürümqi", "China", "CN", 43.8225, 87.6125)
WINNIPEG = _place("Q2135", "Winnipeg", "Canada", "CA", 49.8956, -97.1386)
ROME = _place("Q220", "Rome", "Italy", "IT", 41.8931, 12.4828)
HAVANA = _place("Q1563", "Havana", "Cuba", "CU", 23.1367, -82.3589)
# Inuvik is not in the place list: the town's position, under a made-up ID, for its zone's rules.
INUVIK = _place("Q0", "Inuvik", "Canada", "CA", 68.3607, -133.723)
# Vardø is not in the place list either: the town's position, under a made-up ID.
VARDO = _place("Q0", "Vardø", "Norway", "NO", 70.3706, 31.1107)
NOWHERE = LISBON.model_copy(update={"position": None})
TENERIFE = TripPlace(
    id="Q40846",
    name="Tenerife",
    country="Spain",
    country_code="ES",
    kind="island",
    position=GeoPoint(lat=28.2686, lon=-16.6056),
    facts_at=FactsPoint(name="Santa Cruz de Tenerife", position=GeoPoint(lat=28.4667, lon=-16.25)),
)


def month(year: int, month_number: int) -> TravelTime:
    """A month with no days: the 15th, `dates_set` False."""
    return TravelTime(year, month_number, date(year, month_number, 15), None, False)


def days(first: date, last: date | None = None) -> TravelTime:
    return TravelTime(first.year, first.month, first, last, True)
