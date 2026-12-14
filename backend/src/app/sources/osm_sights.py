"""Sights near a place, from OpenStreetMap through Overpass (issue #326, P6a).

Same host, client rules and licence as `osm_dining` (docs/references/data-sources.md, Overpass
row): ODbL data credited to OpenStreetMap, one query per place, a User-Agent with the project
name and contact, no parallel calls, and no retry after HTTP 429 or 406 (a failure, not a wait).
Tags: https://wiki.openstreetmap.org/wiki/Key:tourism and Key:historic. A tag that is missing is
None, never "", "closed" or 0 (decision 0011, rule 4); `opening_hours` is kept as tagged and never
read as "open now".
"""

from __future__ import annotations

import re
from typing import Any, Literal, get_args

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, HttpUrl, TypeAdapter, ValidationError

from app.contract.dining import OSM_SOURCE
from app.contract.widgets._parts import GeoPoint
from app.sources.coordinates import coordinate
from app.sources.errors import SourceFailed
from app.sources.osm_dining import (
    OVERPASS_URL,
    TIMEOUT_SECONDS,
    USER_AGENT,
    distance_metres,
    element_position,
    overpass_slot,
    text_tag,
)

log = structlog.get_logger()

RADIUS_METRES = 1500
MAX_SIGHTS = 20
SightKind = Literal["attraction", "museum", "gallery", "viewpoint", "castle", "monument"]
_TOURISM = ("attraction", "museum", "gallery", "viewpoint")
_HISTORIC = ("castle", "monument")
_KINDS: tuple[str, ...] = get_args(SightKind)
_URL: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)
_QID = re.compile(r"^Q[0-9]+$")


def build_query(position: GeoPoint) -> str:
    """The Overpass QL for named sights within 1,500 m of `position`."""
    around = f"(around:{RADIUS_METRES},{coordinate(position.lat)},{coordinate(position.lon)})"
    return (
        f"[out:json][timeout:{TIMEOUT_SECONDS}];\n"
        "(\n"
        f'nwr["tourism"~"^({"|".join(_TOURISM)})$"]["name"]{around};\n'
        f'nwr["historic"~"^({"|".join(_HISTORIC)})$"]["name"]{around};\n'
        ");\n"
        "out center tags;"
    )


class OsmSight(BaseModel):
    """A sight as OpenStreetMap tags it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    osm_id: str
    name: str
    kind: SightKind
    position: GeoPoint
    wikidata: str | None
    opening_hours: str | None
    website: HttpUrl | None


def _kind(tags: dict[str, Any]) -> SightKind | None:
    """The tourism tag wins over the historic tag when a thing has both."""
    for key, allowed in (("tourism", _TOURISM), ("historic", _HISTORIC)):
        value = tags.get(key)
        if isinstance(value, str) and value in allowed and value in _KINDS:
            return value  # type: ignore[return-value]
    return None


def _sight(element: Any) -> OsmSight | None:
    if not isinstance(element, dict) or not isinstance(element.get("tags"), dict):
        return None
    tags: dict[str, Any] = element["tags"]
    name, kind, position = text_tag(tags, "name"), _kind(tags), element_position(element)
    if name is None or kind is None or position is None:
        return None
    website: HttpUrl | None = None
    if raw_site := text_tag(tags, "website"):
        try:
            website = _URL.validate_python(raw_site)
        except ValidationError:
            website = None
    raw_qid = text_tag(tags, "wikidata")
    return OsmSight(
        osm_id=f"{element.get('type')}/{element.get('id')}",
        name=name,
        kind=kind,
        position=position,
        wikidata=raw_qid if raw_qid and _QID.match(raw_qid) else None,
        opening_hours=text_tag(tags, "opening_hours"),
        website=website,
    )


def _read(payload: Any, centre: GeoPoint) -> list[OsmSight]:
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise SourceFailed("unexpected shape")
    remark = payload.get("remark")
    if isinstance(remark, str) and ("runtime error" in remark or "timed out" in remark):
        # Overpass answers 200 with a partial list and a remark when it ran out of time.
        raise SourceFailed("overpass remark")
    found = [s for element in payload["elements"] if (s := _sight(element)) is not None]
    found.sort(key=lambda s: distance_metres(centre, s.position))
    return found[:MAX_SIGHTS]


async def sights_near(position: GeoPoint, *, client: httpx.AsyncClient) -> list[OsmSight]:
    """The 20 nearest named sights within 1,500 m, nearest first.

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
