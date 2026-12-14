"""Places to eat near a place: OpenStreetMap venues plus UK hygiene ratings (issue #304).

Venues come from `osm_dining` (Overpass). Ratings come from `fsa_ratings` and are joined only
through OpenStreetMap's own `fhrs:id` tag: no name or position matching. The FSA is called only
for a UK place (country Q145, the United Kingdom's Wikidata ID); elsewhere every venue is
`not_in_scheme`. Decision 0011: every value carries its label, and a missing rating is never
shown as a rating or as 0.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.contract.common import SourceLabel
from app.contract.dining import FSA_SOURCE, OSM_SOURCE, DiningResult, DiningVenue, HygieneRating
from app.contract.widgets._parts import GeoPoint
from app.sources import fsa_ratings, osm_dining
from app.sources.errors import SourceFailed
from app.sources.osm_dining import OsmVenue

UK_QID = "Q145"  # https://www.wikidata.org/wiki/Q145


def _venue(venue: OsmVenue, status: str, rating: HygieneRating | None) -> DiningVenue:
    return DiningVenue(
        osm_id=venue.osm_id,
        name=venue.name,
        venue_type=venue.venue_type,
        position=venue.position,
        cuisine=venue.cuisine,
        diet=venue.diet,
        opening_hours=venue.opening_hours,
        opening_hours_checked=venue.opening_hours_checked,
        website=venue.website,
        hygiene_status=status,
        hygiene=rating,
    )


async def dining_for(
    place: str, position: GeoPoint, country_qid: str, *, client: httpx.AsyncClient
) -> DiningResult:
    """Venues near `position` with their hygiene ratings where the UK scheme covers them."""
    now = datetime.now(UTC)
    try:
        found = await osm_dining.venues_near(position, client=client)
    except SourceFailed:
        down = SourceLabel(status="unavailable", source=OSM_SOURCE)
        return DiningResult(place=place, state="error", venues=[], sources=[down])
    osm = SourceLabel(
        status="live",
        source=OSM_SOURCE,
        source_url="https://www.openstreetmap.org/copyright",
        captured_at=now,
    )
    if not found:
        return DiningResult(place=place, state="empty", venues=[], sources=[osm])

    if country_qid != UK_QID:
        venues = [_venue(v, "not_in_scheme", None) for v in found]
        return DiningResult(place=place, state="filled", venues=venues, sources=[osm])

    if not any(v.fhrs_id is not None for v in found):
        # No venue carries the link, so the FSA could not rate any of them: no call, no FSA label.
        venues = [_venue(v, "not_known", None) for v in found]
        return DiningResult(place=place, state="filled", venues=venues, sources=[osm])

    try:
        ratings = await fsa_ratings.ratings_near(position, client=client)
    except SourceFailed:
        venues = [_venue(v, "unavailable", None) for v in found]
        down = SourceLabel(status="unavailable", source=FSA_SOURCE)
        return DiningResult(place=place, state="filled", venues=venues, sources=[osm, down])
    venues = []
    for v in found:
        rating = ratings.get(v.fhrs_id) if v.fhrs_id is not None else None
        venues.append(_venue(v, "rated" if rating else "not_known", rating))
    fsa = next((r.source for r in ratings.values()), None) or SourceLabel(
        status="live",
        source=FSA_SOURCE,
        source_url="https://ratings.food.gov.uk/",
        captured_at=now,
    )
    return DiningResult(place=place, state="filled", venues=venues, sources=[osm, fsa])
