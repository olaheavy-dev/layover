"""Explore: find a place and see what is in it (issue #326, P6a). Public and read only.

No model call anywhere here. Every value is labelled (decision 0011, rule 2); a source that cannot
answer leaves the others in place. No position of the traveller is sent anywhere: the URL carries
a place slug, never coordinates.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

import httpx
from fastapi import APIRouter, Query, Request

from app.contract.explore import ExplorePlace, ExploreResult, PlaceChoices
from app.explore import places, service
from app.problems import Problem

router = APIRouter(tags=["explore"])


@router.get(
    "/places",
    description=(
        "Places whose name or alias starts with the text, at most 8, with case and accents "
        "ignored. A text under 2 characters gives an empty list. A place the list has no "
        "position for has a null position."
    ),
)
def search_places(q: Annotated[str, Query(max_length=100)] = "") -> list[ExplorePlace]:
    return places.search(q)


def _open_place(slug: str) -> places.Entry:
    """The town or city a slug means, else the problem that says why not: 409 with choices for a
    shared name, a country or a region, 404 when the list has nothing. Reads only the local list."""
    entry = places.resolve(slug)
    if entry is not None and entry.kind != "place":
        # Owner, 14 Dec 2026: "Towns and cities only (Recommended)".
        towns = places.towns_for(entry)
        name = entry.place.name
        if not towns:
            raise Problem(
                404, detail=f"Explore opens for towns and cities, and the list has none for {name}."
            )
        raise Problem(
            409,
            detail=f"Explore opens for towns and cities. Which place in {name} do you mean?",
            choices=[t.place.model_dump(mode="json") for t in towns],
        )
    if entry is None:
        options = places.choices(slug)
        if options:
            # The name is spelled as before, by country then name ("Lohne", not "Löhne"), whatever
            # order the choices come in.
            spelled = min(options, key=lambda o: (o.place.country, o.place.name, o.place.qid))
            name = spelled.place.name
            one_country = len({o.place.country for o in options}) == 1
            raise Problem(
                409,
                detail=f"Which {name} do you mean?"
                if one_country
                else f"Which country is {name} in?",
                choices=[o.place.model_dump(mode="json") for o in options],
            )
        raise Problem(404, detail="Layover does not know that place.")
    return entry


@router.get(
    "/places/{slug}",
    description=(
        "One place from the list, by slug. Reads only Layover's own place list and makes no "
        "outside call. A bare name that one town or city has is that place. A shared name, a "
        "country or a region gives the choices."
    ),
    responses={
        404: {"description": "No such place."},
        409: {"model": PlaceChoices, "description": "Choose one of the places offered."},
    },
)
def get_place(slug: str) -> ExplorePlace:
    return _open_place(slug).place


@router.get(
    "/explore/{slug}",
    description=(
        "Dining and sights for one place, each with its own state and source labels. Without "
        "dates, the range is today to 30 days on. Answers 200 whenever the place is found, even "
        "when every source fails."
    ),
    responses={
        404: {"description": "No such place."},
        409: {
            "model": PlaceChoices,
            "description": "The name is shared, or the place is a country or region: choose one.",
        },
        422: {"description": "The dates are backwards, over 31 days apart, or outside the window."},
    },
)
async def explore_place(
    request: Request,
    slug: str,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
) -> ExploreResult:
    entry = _open_place(slug)
    try:
        start, end = service.date_range(date_from, date_to)
    except (ValueError, OverflowError) as error:
        raise Problem(422, detail=str(error) or service.WINDOW_MESSAGE) from error
    client: httpx.AsyncClient = request.app.state.explore_client
    cache = service.new_cache(request.app.state.sessionmaker)
    return await service.explore(entry, start, end, client=client, cache=cache)
