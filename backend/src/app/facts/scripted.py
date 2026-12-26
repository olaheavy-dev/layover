"""Every fact from a fixture, for `CHAT_REPLIES=scripted` (the website's browser tests): no call
leaves the server. The values are made up and every card's source says so. They are in
`data/scripted_facts.json`. Production never runs this (it refuses scripted replies).
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import HttpUrl, TypeAdapter

from app.contract.common import SourceLabel
from app.contract.facts import FactKind
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.passages import Passage, Passages
from app.facts import FactContext, FactSource, registry, travel
from app.guides.search import is_safety_warning
from app.sources import fcdo
from app.sources.facts_point import NO_POSITION, facts_point
from app.sources.fcdo_pages import page_url

_FIXTURES = Path(__file__).resolve().parent.parent / "data" / "scripted_facts.json"
_WIDGET: TypeAdapter[Widget] = TypeAdapter(Widget)


@lru_cache(maxsize=1)
def _load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(_FIXTURES.read_text(encoding="utf-8"))
    return data


def _label() -> SourceLabel:
    named = _load()["source"]
    return SourceLabel(
        status="cached", source=named["name"], data_date=date.fromisoformat(named["date"])
    )


async def read_advice(slug: str) -> fcdo.Page:
    """A made-up travel advice page, so scripted answers call no one."""
    advice = _load()["advice"]
    return fcdo.Page(
        slug=slug,
        title="Sample travel advice",
        updated_on=date.fromisoformat(advice["updated_on"]),
        blocks=tuple(
            fcdo.Block(section, group, heading, text, page_url(slug))
            for section, group, heading, text in advice["blocks"]
        ),
        label=_label().model_copy(
            update={"source_url": HttpUrl(page_url(slug)), "captured_at": datetime.now(UTC)}
        ),
    )


async def read_guide(place: TripPlace, question: str) -> Passages:
    """A made-up travel guide card, so scripted answers fetch and store no guide."""
    guide = _load()["guide"]
    return Passages(
        kind="passages",
        state="filled",
        place=place.name,
        title=f"Travel guide: {place.name}",
        about=PlaceRef(id=place.id, country=place.country),
        passages=[
            Passage(
                id=f"sample-guide-{number}",
                licence="CC BY-SA 4.0",
                licence_url=HttpUrl("https://creativecommons.org/licenses/by-sa/4.0/"),
                heading=heading,
                text=text,
                url=HttpUrl("https://en.wikivoyage.org/"),
                source_name="Sample guide",
                updated_on=date.fromisoformat(guide["revised_on"]),
                crime_warning=is_safety_warning(section, heading, text),
            )
            for number, (section, heading, text) in enumerate(guide["passages"], start=1)
        ],
        sources=[_label()],
    )


def _content(ctx: FactContext, kind: FactKind) -> dict[str, Any]:
    """The fixture card for this place and month."""
    fixtures, place = _load(), ctx.place
    if kind == "map":
        position = place.position
        if position is None:
            return {"state": "not_known", "missing": NO_POSITION}
        return {"centre": {"name": place.name, "lat": position.lat, "lon": position.lon}}
    if kind == "place_intro":
        return {"place": place.name, **fixtures["place_intro"]}
    if kind == "money":
        return {"country": place.country, **fixtures["money"]}
    when, measured_at = travel(ctx), facts_point(place)[1]
    if kind == "climate_chart":
        around = [(when.month + step - 1) % 12 + 1 for step in (-1, 0, 1)]
        return {
            "place": place.name,
            "highlight_month": when.month,
            "averages_period": fixtures["climate_period"],
            "months": [{"month": m, **fixtures["climate_month"]} for m in around],
            "measured_at": measured_at,
        }
    if kind == "sea_conditions":
        return {
            "place": place.name,
            "month": when.month,
            "measured_at": measured_at,
            **fixtures["sea_conditions"],
        }
    if kind == "public_holidays":
        holiday = {"day": date(when.year, when.month, 1), "name": fixtures["holiday_name"]}
        last = when.last_day or when.day
        later = (last.year, last.month) > (when.year, when.month)
        return {
            **({"end_year": last.year, "end_month": last.month} if later else {}),
            "place": place.name,
            "country": place.country,
            "year": when.year,
            "month": when.month,
            "holidays": [holiday],
        }
    day = "day" if kind == "daylight" else "on_date"
    return {
        "place": place.name,
        day: when.day,
        "dates_set": when.dates_set,
        "measured_at": measured_at,
        **fixtures[kind],
    }


def _scripted(source: FactSource) -> FactSource:
    async def fetch(ctx: FactContext) -> Widget | None:
        if source.kind == "advice_card":
            return await fcdo.advice_for(ctx.place, read=read_advice)
        if source.kind == "sea_conditions" and ctx.place.name in _load()["inland"]:
            return None  # no sea here, as the real source says
        label = _label()
        content = {"state": "filled", **_content(ctx, source.kind)}
        return _WIDGET.validate_python({"kind": source.kind, "sources": [label], **content})

    return replace(source, fetch=fetch)


SOURCES: tuple[FactSource, ...] = tuple(_scripted(source) for source in registry.SOURCES)
