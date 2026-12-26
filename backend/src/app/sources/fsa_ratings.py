"""Hygiene ratings near a place, from the Food Standards Agency (issue #304).

FHRS API, version 2: https://api.ratings.food.gov.uk/help (every call sends `x-api-version`; no
key). Terms: Open Government Licence; the current rating or the date it was updated is shown
(https://ratings.food.gov.uk/terms-and-conditions).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import httpx
import structlog

from app.contract.common import SourceLabel
from app.contract.dining import FSA_SOURCE, HygieneRating
from app.contract.widgets._parts import GeoPoint
from app.sources.coordinates import coordinate
from app.sources.errors import SourceFailed

log = structlog.get_logger()

ESTABLISHMENTS_URL = "https://api.ratings.food.gov.uk/Establishments"
HEADERS = {"x-api-version": "2", "Accept": "application/json"}
TIMEOUT_SECONDS = 25
MAX_DISTANCE_MILES = 1  # wider than the 800 m Overpass radius, so every OSM venue can match
PAGE_SIZE = 5000  # the help page says the system caps this; one page held 995 rows in York


def build_params(position: GeoPoint) -> dict[str, str]:
    """The query string: a spatial search, nearest first."""
    return {
        "latitude": coordinate(position.lat),
        "longitude": coordinate(position.lon),
        "maxDistanceLimit": str(MAX_DISTANCE_MILES),
        "sortOptionKey": "distance",
        "pageSize": str(PAGE_SIZE),
    }


# The FSA's "no date" placeholders: seen in the York answer of 14 Dec 2026, on AwaitingInspection,
# AwaitingPublication and Exempt rows. Real dates from 2008 onwards sit in the same answer.
_NO_DATE = frozenset({date(1900, 1, 1), date(1901, 1, 1)})


def _rating_date(raw: Any) -> date | None:
    """The FSA's `RatingDate` as a date, or None for a missing value or a placeholder.

    A placeholder is never shown as a real date (decision 0011 rule 1).
    """
    if not isinstance(raw, str) or not raw:
        return None
    try:
        parsed = date.fromisoformat(raw[:10])
    except ValueError:
        return None
    return None if parsed in _NO_DATE else parsed


def _read(rows: list[Any], captured_at: datetime) -> dict[int, HygieneRating]:
    label = SourceLabel(
        status="live",
        source=FSA_SOURCE,
        source_url="https://ratings.food.gov.uk/",
        captured_at=captured_at,
    )
    found: dict[int, HygieneRating] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        fhrs_id, value, scheme = row.get("FHRSID"), row.get("RatingValue"), row.get("SchemeType")
        if isinstance(fhrs_id, bool) or not isinstance(fhrs_id, int):
            continue
        # A real "0" is kept: it is text, and only a missing or blank value gives no rating.
        if not isinstance(value, str) or not value.strip() or scheme not in ("FHRS", "FHIS"):
            continue
        found[fhrs_id] = HygieneRating(
            fhrs_id=fhrs_id,
            scheme=scheme,
            value=value,
            rating_date=_rating_date(row.get("RatingDate")),
            source=label,
        )
    return found


async def ratings_near(
    position: GeoPoint, *, client: httpx.AsyncClient
) -> dict[int, HygieneRating]:
    """Every rating within a mile of `position`, keyed by FHRSID.

    Raises `SourceFailed` on a timeout, any answer other than 200, an answer it cannot read or
    one that holds fewer rows than its own total.
    """
    try:
        answer = await client.get(
            ESTABLISHMENTS_URL,
            params=build_params(position),
            headers=HEADERS,
            timeout=TIMEOUT_SECONDS,
        )
        if answer.status_code != 200:
            raise SourceFailed(f"http {answer.status_code}")
        body = answer.json()
        rows = body["establishments"]
        if not isinstance(rows, list):
            raise SourceFailed("unexpected shape")
        # The API may cap the page: a venue past the cap would read as not rated (#360). An answer
        # with no `meta` is accepted: nothing says it was cut, and the recording holds none,
        # keeping only the fields read.
        meta = body.get("meta")
        total = meta.get("totalCount") if isinstance(meta, dict) else None
        if isinstance(total, int) and total > len(rows):
            raise SourceFailed("answer cut short")
        return _read(rows, datetime.now(UTC))
    except SourceFailed as error:
        log.error("fsa_failed", source=FSA_SOURCE, error=type(error).__name__)
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        log.error("fsa_failed", source=FSA_SOURCE, error=type(error).__name__)
        raise SourceFailed(type(error).__name__) from error
