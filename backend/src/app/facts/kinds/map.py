"""The map card: the place itself, from the place list (Wikidata, CC0)."""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.contract.common import SourceLabel
from app.contract.widgets.map import Map, MapPlace
from app.facts import CALCULATION_LIMIT_S, FactContext, FactSource, no_params
from app.sources.facts_point import NO_POSITION

SOURCE_NAME = "Wikidata"
_DATA = Path(__file__).resolve().parents[2] / "data"


@lru_cache(maxsize=1)
def _downloaded() -> tuple[dict[str, str], str]:
    """When each island's position was retrieved, and when the place list was downloaded."""
    islands = json.loads((_DATA / "trip_islands.json").read_text(encoding="utf-8"))["islands"]
    places = json.loads((_DATA / "places.json").read_text(encoding="utf-8"))["source"]
    return {i["island_id"]: i["island_retrieved"] for i in islands}, places["downloaded"]


def _unavailable(ctx: FactContext) -> Map:
    return Map(
        kind="map",
        state="error",
        sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
    )


async def _fetch(ctx: FactContext) -> Map:
    position = ctx.place.position
    if position is None:
        return Map(
            kind="map",
            state="not_known",
            missing=NO_POSITION,
            sources=[SourceLabel(status="unavailable", source=SOURCE_NAME)],
        )
    islands, places = _downloaded()
    label = SourceLabel(
        status="cached",
        source=SOURCE_NAME,
        source_url=f"https://www.wikidata.org/wiki/{ctx.place.id}",
        data_date=date.fromisoformat(islands.get(ctx.place.id, places)),
        date_kind="downloaded",
    )
    centre = MapPlace(name=ctx.place.name, lat=position.lat, lon=position.lon)
    return Map(kind="map", state="filled", centre=centre, sources=[label])


SOURCE = FactSource(
    kind="map",
    needs_month=False,
    max_age=None,
    timeout_s=CALCULATION_LIMIT_S,
    params=no_params,
    fetch=_fetch,
    unavailable=_unavailable,
)
