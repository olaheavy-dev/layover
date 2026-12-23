"""Restaurants, cafes and pubs near a place, from OpenStreetMap through Overpass (issue #304).

Overpass API: https://wiki.openstreetmap.org/wiki/Overpass_API (query language
https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL). Tags:
https://wiki.openstreetmap.org/wiki/Key:amenity, `cuisine`, `diet:*`, `opening_hours`,
`check_date:opening_hours` and `fhrs:id`. The data is ODbL, credited to OpenStreetMap.

Terms and limits (docs/references/data-sources.md): no key, a User-Agent with the project name and
contact, one query per place, no parallel calls, and no retry after HTTP 429 or 406: that is a
failure, because a chat turn cannot wait.
"""

from __future__ import annotations

import asyncio
import math
import weakref
from datetime import date
from typing import Any, Literal, get_args

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, HttpUrl, TypeAdapter, ValidationError

from app.contract.dining import OSM_SOURCE, DietTag, DietValue
from app.contract.widgets._parts import GeoPoint
from app.sources.coordinates import coordinate
from app.sources.errors import SourceFailed

log = structlog.get_logger()

# Private.coffee's public instance (owner, 14 Dec 2026: "Use a mirror server"), because
# overpass-api.de was at capacity and its FOSSGIS policy is for the OSM community only. Terms:
# https://overpass.private.coffee/ (read 14 Dec 2026): commercial use allowed, no rate limits, a
# meaningful User-Agent with the project name and a contact, and notice before large operations.
OVERPASS_URL = "https://overpass.private.coffee/api/interpreter"
USER_AGENT = "layover-data/1.0 (https://github.com/olaheavy-dev/layover)"
TIMEOUT_SECONDS = 25
RADIUS_METRES = 800
MAX_VENUES = 20


# Private.coffee asks for no more than ten calls at a time; Layover makes one at a time per
# server process (one slot per event loop, which in production is one). Several server processes
# each have their own slot, so the figure across a deployment is one per process.
_SLOTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
    weakref.WeakKeyDictionary()
)


def overpass_slot() -> asyncio.Semaphore:
    """The one slot every Overpass call in this process waits for (dining and sights alike)."""
    loop = asyncio.get_running_loop()
    if loop not in _SLOTS:
        _SLOTS[loop] = asyncio.Semaphore(1)
    return _SLOTS[loop]


def build_query(position: GeoPoint) -> str:
    """The Overpass QL for named restaurants, cafes and pubs within 800 m of `position`."""
    return (
        f"[out:json][timeout:{TIMEOUT_SECONDS}];\n"
        f'nwr["amenity"~"^(restaurant|cafe|pub)$"]["name"]'
        f"(around:{RADIUS_METRES},{coordinate(position.lat)},{coordinate(position.lon)});\n"
        "out center tags;"
    )


class OsmVenue(BaseModel):
    """A venue as OpenStreetMap tags it. A tag that is missing is None, never "" or "closed"."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    osm_id: str
    name: str
    venue_type: Literal["restaurant", "cafe", "pub"]
    position: GeoPoint
    cuisine: list[str] | None
    diet: dict[DietTag, DietValue]
    opening_hours: str | None
    opening_hours_checked: date | None
    website: HttpUrl | None
    fhrs_id: int | None


_VENUE_TYPES = ("restaurant", "cafe", "pub")
_DIET_VALUES = get_args(DietValue)
_DIET_TAGS: tuple[DietTag, ...] = get_args(DietTag)
_URL: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)
_EARTH_RADIUS_METRES = 6_371_000


def distance_metres(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle (haversine) distance. It orders venues, and says how far a sea reading is
    (`app.sources.sea`)."""
    lat_a, lat_b = math.radians(a.lat), math.radians(b.lat)
    d_lat, d_lon = lat_b - lat_a, math.radians(b.lon - a.lon)
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(d_lon / 2) ** 2
    return 2 * _EARTH_RADIUS_METRES * math.asin(math.sqrt(h))


def text_tag(tags: dict[str, Any], key: str) -> str | None:
    value = tags.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else None


def element_position(element: dict[str, Any]) -> GeoPoint | None:
    """A node has `lat` and `lon`; a way or relation has `center`. No position gives None."""
    source = element if "lat" in element else element.get("center")
    if not isinstance(source, dict):
        return None
    try:
        return GeoPoint(lat=round(float(source["lat"]), 5), lon=round(float(source["lon"]), 5))
    except (KeyError, TypeError, ValueError, ValidationError):
        return None


def _venue(element: Any) -> OsmVenue | None:
    if not isinstance(element, dict) or not isinstance(element.get("tags"), dict):
        return None
    tags: dict[str, Any] = element["tags"]
    name, kind, position = text_tag(tags, "name"), tags.get("amenity"), element_position(element)
    if name is None or kind not in _VENUE_TYPES or position is None:
        return None
    cuisine_raw = text_tag(tags, "cuisine")
    cuisine = [c.strip() for c in cuisine_raw.split(";") if c.strip()] if cuisine_raw else None
    diet = {
        tag: tags[f"diet:{tag}"] for tag in _DIET_TAGS if tags.get(f"diet:{tag}") in _DIET_VALUES
    }
    checked: date | None = None
    if raw_checked := text_tag(tags, "check_date:opening_hours"):
        try:
            checked = date.fromisoformat(raw_checked)
        except ValueError:
            checked = None
    website: HttpUrl | None = None
    if raw_site := text_tag(tags, "website"):
        try:
            website = _URL.validate_python(raw_site)
        except ValidationError:
            website = None
    fhrs_id: int | None = None
    if raw_fhrs := text_tag(tags, "fhrs:id"):
        fhrs_id = int(raw_fhrs) if raw_fhrs.isdigit() else None
    return OsmVenue(
        osm_id=f"{element.get('type')}/{element.get('id')}",
        name=name,
        venue_type=kind,
        position=position,
        cuisine=cuisine or None,
        diet=diet,
        opening_hours=text_tag(tags, "opening_hours"),
        opening_hours_checked=checked,
        website=website,
        fhrs_id=fhrs_id,
    )


def _read(payload: Any, centre: GeoPoint) -> list[OsmVenue]:
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise SourceFailed("unexpected shape")
    remark = payload.get("remark")
    if isinstance(remark, str) and ("runtime error" in remark or "timed out" in remark):
        # Overpass answers 200 with a partial list and a remark when it ran out of time.
        raise SourceFailed("overpass remark")
    venues = [v for element in payload["elements"] if (v := _venue(element)) is not None]
    venues.sort(key=lambda v: distance_metres(centre, v.position))
    return venues[:MAX_VENUES]


async def venues_near(position: GeoPoint, *, client: httpx.AsyncClient) -> list[OsmVenue]:
    """The 20 nearest restaurants, cafes and pubs within 800 m, nearest first.

    Raises `SourceFailed` on a timeout, any answer other than 200 (429 and 406 included, with no
    retry) or an answer it cannot read.
    """
    try:
        async with overpass_slot():
            answer = await client.post(
                OVERPASS_URL,
                data={"data": build_query(position)},
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT_SECONDS,
            )
        if answer.status_code != 200:
            raise SourceFailed(f"http {answer.status_code}")
        return _read(answer.json(), position)
    except SourceFailed as error:
        log.error("overpass_failed", source=OSM_SOURCE, error=type(error).__name__)
        raise
    except (httpx.HTTPError, ValueError, ValidationError) as error:
        log.error("overpass_failed", source=OSM_SOURCE, error=type(error).__name__)
        raise SourceFailed(type(error).__name__) from error
