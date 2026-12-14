"""Sights near a place: OpenStreetMap sights plus Wikivoyage "See" text (issue #326, P6a).

Sights come from `osm_sights` (Overpass). A Wikivoyage listing's text joins a sight only through
the sight's own `wikidata` tag and the listing's Wikidata ID: no name or position matching. The
guide is asked for only when a sight carries a Wikidata ID. Decision 0011: every value carries its
label; a source that cannot answer is the error state (Overpass) or an Unavailable label
(Wikivoyage), never an empty list or a missing text shown as nothing.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.contract.common import SourceLabel
from app.contract.dining import OSM_SOURCE
from app.contract.explore import WIKIVOYAGE_SOURCE, Sight, SightsResult
from app.contract.widgets._parts import GeoPoint
from app.sources import osm_sights, wikivoyage_see
from app.sources.errors import SourceFailed
from app.sources.osm_dining import USER_AGENT as USER_AGENT
from app.sources.osm_sights import OsmSight


def _sight(
    found: OsmSight, listing: wikivoyage_see.SeeListing | None, label: SourceLabel | None
) -> Sight:
    text = listing.content if listing is not None else None
    return Sight(
        osm_id=found.osm_id,
        name=found.name,
        kind=found.kind,
        position=found.position,
        wikidata=found.wikidata,
        opening_hours=found.opening_hours,
        website=found.website,
        summary=text,
        summary_source=label if text is not None else None,
    )


async def sights_for(
    place: str, position: GeoPoint, qid: str, wikivoyage_title: str, *, client: httpx.AsyncClient
) -> SightsResult:
    """The nearest sights to `position`, with Wikivoyage text where the Wikidata IDs match."""
    now = datetime.now(UTC)
    try:
        found = await osm_sights.sights_near(position, client=client)
    except SourceFailed:
        down = SourceLabel(status="unavailable", source=OSM_SOURCE)
        return SightsResult(place=place, state="error", sights=[], sources=[down])
    osm = SourceLabel(
        status="live",
        source=OSM_SOURCE,
        source_url="https://www.openstreetmap.org/copyright",
        captured_at=now,
    )
    if not found:
        return SightsResult(place=place, state="empty", sights=[], sources=[osm])

    plain = [_sight(s, None, None) for s in found]
    if not any(s.wikidata for s in found):
        # No sight carries the link, so no listing could join: no call, no Wikivoyage label.
        return SightsResult(
            place=place,
            state="filled",
            sights=plain,
            sources=[osm],
        )
    try:
        guide = await wikivoyage_see.guide_for(wikivoyage_title, qid, client=client)
    except SourceFailed:
        down = SourceLabel(status="unavailable", source=WIKIVOYAGE_SOURCE)
        return SightsResult(
            place=place,
            state="filled",
            sights=plain,
            sources=[osm, down],
        )
    if guide is None:  # no guide, or a page about another place: nothing was used
        return SightsResult(
            place=place,
            state="filled",
            sights=plain,
            sources=[osm],
        )
    wikivoyage = SourceLabel(
        status="live", source=WIKIVOYAGE_SOURCE, source_url=guide.url, captured_at=now
    )
    joined = [
        _sight(s, guide.listings.get(s.wikidata) if s.wikidata else None, wikivoyage) for s in found
    ]
    if not any(s.summary for s in joined):
        # The guide was read but nothing joined (Lisbon's has no listing): nothing was used, so
        # no Wikivoyage label.
        return SightsResult(place=place, state="filled", sights=plain, sources=[osm])
    return SightsResult(place=place, state="filled", sights=joined, sources=[osm, wikivoyage])
