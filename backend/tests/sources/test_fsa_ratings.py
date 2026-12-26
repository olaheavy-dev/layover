"""Tests for the Food Standards Agency ratings adapter (app.sources.fsa_ratings), issue #304.

The merge check reads tests/recorded/fsa/. The `live` test calls the real FSA API (never in make
check) and rewrites the recording, keeping only the fields the adapter reads. `BusinessName`,
address lines, phone and email are never written: a sole trader's name is personal data.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
import pytest

from app.contract.widgets._parts import GeoPoint
from app.sources import fsa_ratings
from app.sources.errors import SourceFailed
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording

YORK = GeoPoint(lat=53.9591, lon=-1.0815)
KEPT_FIELDS = ("FHRSID", "SchemeType", "RatingValue", "RatingDate")


def row(**changes: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "FHRSID": 999001,
        "SchemeType": "FHRS",
        "RatingValue": "3",
        "RatingDate": "2026-05-06T00:00:00",
    }
    fields.update(changes)
    return {k: v for k, v in fields.items() if v is not ...}


def client_for(
    rows: list[dict[str, Any]] | None = None,
    *,
    status: int = 200,
    seen: list[httpx.Request] | None = None,
) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json={"establishments": rows or []})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def recorded_client(seen: list[httpx.Request] | None = None) -> httpx.AsyncClient:
    rows = load_recording("fsa", "york").response["establishments"]
    return client_for(rows, seen=seen)


async def ratings(rows: list[dict[str, Any]]) -> dict[int, Any]:
    async with client_for(rows) as client:
        return await fsa_ratings.ratings_near(YORK, client=client)


def test_the_recording_has_its_date_and_source() -> None:
    recording = load_recording("fsa", "york")
    assert recording.captured_at <= date.today()
    assert str(recording.source) == "https://api.ratings.food.gov.uk/Establishments"
    assert recording.provider == "fsa"
    # What the live test must never write: names, addresses, phone, email.
    for establishment in recording.response["establishments"]:
        assert set(establishment) <= set(KEPT_FIELDS)


def test_the_recording_is_what_the_live_test_asks_for() -> None:
    """The recorded request is the one the live test sends, so running it refreshes the file."""
    recording = load_recording("fsa", "york")
    assert recording.request == {
        "method": "GET",
        "url": fsa_ratings.ESTABLISHMENTS_URL,
        "params": fsa_ratings.build_params(YORK),
        "headers": {"x-api-version": fsa_ratings.HEADERS["x-api-version"]},
    }


@pytest.mark.anyio
async def test_reads_ratings_from_the_recorded_answer() -> None:
    """The recorded York answer (FSA API, captured 14 Dec 2026), read by FHRSID.

    Working (quoted from tests/recorded/fsa/york.json): FHRSID 1382602 has RatingValue "4",
    SchemeType "FHRS", RatingDate "2021-06-22T00:00:00", so the rating is "4" dated 22 Jun 2021.
    FHRSID 785275 has RatingValue "1" dated 14 Oct 2025. The answer holds 995 establishments with
    995 different FHRSIDs, so the result has 995 entries.
    Source: https://api.ratings.food.gov.uk/Establishments, read 14 Dec 2026.
    """
    async with recorded_client() as client:
        found = await fsa_ratings.ratings_near(YORK, client=client)
    assert len(found) == 995
    assert (found[1382602].value, found[1382602].scheme) == ("4", "FHRS")
    assert found[1382602].rating_date == date(2021, 6, 22)
    assert found[1382602].fhrs_id == 1382602
    assert (found[785275].value, found[785275].rating_date) == ("1", date(2025, 10, 14))
    label = found[1382602].source
    assert (label.status, label.source) == ("live", "Food Standards Agency")
    assert str(label.source_url) == "https://ratings.food.gov.uk/"
    assert label.captured_at is not None


@pytest.mark.anyio
async def test_a_rating_without_a_date_has_no_date() -> None:
    """A rating the FSA gives no date for keeps `rating_date` None, never a made-up date.

    Working: a row with no `RatingDate` gives None. The recorded answer also holds 44
    "AwaitingInspection" rows (for example FHRSID 1843632) and 36 "Exempt" rows dated
    "1901-01-01T00:00:00", and 2 "AwaitingPublication" rows dated "1900-01-01T00:00:00". Those two
    dates are the FSA's placeholders for "no date", so they are None, and the rating value is kept
    as given. Only those two exact dates count: the same answer holds real ratings dated in 2008
    (4 rows, "5"), and a 2008 date is kept.
    Source: tests/recorded/fsa/york.json, read 14 Dec 2026.
    """
    found = await ratings(
        [
            row(RatingDate=...),
            row(FHRSID=999002, RatingDate=""),
            row(FHRSID=999003, RatingValue="Exempt", RatingDate="1901-01-01T00:00:00"),
            row(FHRSID=999004, RatingValue="5", RatingDate="2008-06-30T00:00:00"),
            row(FHRSID=999005, RatingValue="AwaitingPublication", RatingDate="1900-01-01T00:00:00"),
        ]
    )
    assert found[999001].rating_date is None
    assert found[999002].rating_date is None
    assert (found[999003].value, found[999003].rating_date) == ("Exempt", None)
    assert found[999004].rating_date == date(2008, 6, 30)
    assert found[999005].rating_date is None
    async with recorded_client() as client:
        recorded = await fsa_ratings.ratings_near(YORK, client=client)
    assert recorded[1843632].value == "AwaitingInspection"
    assert recorded[1843632].rating_date is None


def test_coordinates_never_use_exponent_form() -> None:
    """Working: 0.00001 would print as "1e-05"; to 5 decimal places it is "0.00001". 53.9591 stays
    "53.9591" (trailing zeros dropped), -0.00005 is "-0.00005", and 0.0 is "0". The Greenwich
    meridian runs through longitude 0, so a place near it has such values.
    Source: Python's float formatting, https://docs.python.org/3/library/string.html#formatspec
    """
    near_greenwich = GeoPoint(lat=51.4778, lon=0.00001)
    params = fsa_ratings.build_params(near_greenwich)
    assert (params["latitude"], params["longitude"]) == ("51.4778", "0.00001")
    assert fsa_ratings.build_params(GeoPoint(lat=51.4778, lon=-0.00005))["longitude"] == "-0.00005"
    assert fsa_ratings.build_params(GeoPoint(lat=53.9591, lon=-1.0815))["latitude"] == "53.9591"
    assert fsa_ratings.build_params(GeoPoint(lat=0.0, lon=1.5))["latitude"] == "0"


@pytest.mark.anyio
async def test_a_zero_rating_is_kept_and_a_missing_one_is_none() -> None:
    """A real FHRS 0 ("urgent improvement necessary") stays "0"; a missing value is no rating.

    Working: RatingValue "0" is text, so it is kept as "0" (not dropped as falsy). A row with no
    RatingValue, or a blank one, gives no entry, so the join reads it as not known, never as 0.
    Source: https://api.ratings.food.gov.uk/help (RatingValue is a string), read 14 Dec 2026.
    """
    found = await ratings(
        [
            row(FHRSID=1, RatingValue="0"),
            row(FHRSID=2, RatingValue=...),
            row(FHRSID=3, RatingValue=""),
            row(FHRSID=4, RatingValue=None),
        ]
    )
    assert set(found) == {1}
    assert found[1].value == "0"


@pytest.mark.anyio
async def test_a_scottish_status_is_kept_as_text() -> None:
    found = await ratings([row(SchemeType="FHIS", RatingValue="Pass")])
    assert (found[999001].scheme, found[999001].value) == ("FHIS", "Pass")


@pytest.mark.anyio
async def test_rows_it_cannot_read_are_left_out() -> None:
    """Working: no FHRSID, a non-number FHRSID or an unknown scheme gives no rating."""
    found = await ratings(
        [
            row(FHRSID=...),
            row(FHRSID="abc"),
            row(FHRSID=5, SchemeType="OTHER"),
            row(FHRSID=6),
        ]
    )
    assert set(found) == {6}


@pytest.mark.anyio
async def test_the_request_sends_the_version_header() -> None:
    """Working: `x-api-version: 2` and no key, and the position and one mile in the query."""
    seen: list[httpx.Request] = []
    async with client_for([row()], seen=seen) as client:
        await fsa_ratings.ratings_near(YORK, client=client)
    (request,) = seen
    assert request.headers["x-api-version"] == "2"
    assert request.headers["accept"] == "application/json"
    assert set(request.headers) & {"authorization", "x-api-key"} == set()
    assert request.url.params["latitude"] == "53.9591"
    assert request.url.params["longitude"] == "-1.0815"
    assert request.url.params["maxDistanceLimit"] == "1"


@pytest.mark.anyio
async def test_a_refusal_or_timeout_is_a_failure() -> None:
    for status in (429, 500, 406):
        async with client_for(status=status) as client:
            with pytest.raises(SourceFailed):
                await fsa_ratings.ratings_near(YORK, client=client)

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def garbled(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json")

    def wrong_shape(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"establishments": "none"})

    for handler in (slow, garbled, wrong_shape):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(SourceFailed):
                await fsa_ratings.ratings_near(YORK, client=client)


@pytest.mark.live
def test_live_fsa_rewrites_the_recording() -> None:
    """Calls the real FSA API once (York) and rewrites the recording.

    Run by hand, once: `uv run pytest tests/sources -m live -k fsa`.
    """
    params = fsa_ratings.build_params(YORK)
    answer = httpx.get(
        fsa_ratings.ESTABLISHMENTS_URL,
        params=params,
        headers=fsa_ratings.HEADERS,
        timeout=fsa_ratings.TIMEOUT_SECONDS,
    )
    answer.raise_for_status()
    rows: list[dict[str, Any]] = answer.json()["establishments"]
    recording: dict[str, Any] = {
        "provider": "fsa",
        "captured_at": date.today().isoformat(),
        "source": fsa_ratings.ESTABLISHMENTS_URL,
        "request": {
            "method": "GET",
            "url": fsa_ratings.ESTABLISHMENTS_URL,
            "params": params,
            "headers": {"x-api-version": fsa_ratings.HEADERS["x-api-version"]},
        },
        "response": {
            "establishments": [{k: row[k] for k in KEPT_FIELDS if k in row} for row in rows]
        },
    }
    assert find_secrets(recording) == []
    Recording.model_validate(recording)
    assert recording["response"]["establishments"]
    path = RECORDED_DIR / "fsa" / "york.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


@pytest.mark.anyio
@pytest.mark.parametrize(("total", "cut"), [(2, True), (1, False), (0, False)])
async def test_an_answer_cut_short_is_unavailable_never_not_known(total: int, cut: bool) -> None:
    """#360: the API may cap the page (https://api.ratings.food.gov.uk/help). One row is returned:
    a total of 2 means a venue's rating may be among the rows left out, so the ratings are
    unavailable; a total of 1 (or less) means every row is here."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"establishments": [row()], "meta": {"totalCount": total}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        if cut:
            with pytest.raises(SourceFailed):
                await fsa_ratings.ratings_near(YORK, client=client)
        else:
            assert list(await fsa_ratings.ratings_near(YORK, client=client)) == [999001]
