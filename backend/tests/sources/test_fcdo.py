"""Tests for travel advice from GOV.UK (app.sources.fcdo and fcdo_pages), issue #435.

The recordings in tests/recorded/govuk/ are Content API answers captured on 25 Dec 2026 (Open
Government Licence v3.0): Portugal, India (which has regional risks), Hong Kong, Afghanistan, Saudi
Arabia (a "Pilgrimage" part) and the United Arab Emirates, and the index
of pages (written by tools/refresh_fcdo_pages.py). The `live` test rewrites the pages.

Each expected date is the "Updated:" date read on the public page on 25 Dec 2026, and each
expected quote was read on that page.
"""

from __future__ import annotations

import asyncio
import html
import itertools
import json
import re
import time
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from typing import Any, get_args

import httpx
import pytest

from app.contract.common import GeoPoint
from app.contract.place import TripPlace
from app.contract.widgets.not_known import TRAVEL_ADVICE
from app.sources import fcdo
from app.sources.errors import SourceFailed
from app.sources.fcdo_pages import AdvicePage, advice_page, listed_today
from app.tools.place_match import about_place, places
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording

pytestmark = pytest.mark.anyio

RECORDED = (
    "portugal",
    "india",
    "hong-kong",
    "afghanistan",
    "saudi-arabia",
    "united-arab-emirates",
)


def listed(name: str, country: str) -> TripPlace:
    return about_place(next(p for p in places() if p.name == name and p.country == country))


def recorded(slug: str) -> dict[str, Any]:
    return load_recording("govuk", slug).response


def parsed(slug: str) -> fcdo.Page:
    return fcdo.parse_page(slug, recorded(slug), read_at=datetime(2026, 12, 25, tzinfo=UTC))


async def card_for(place: TripPlace, answer: httpx.Response | Exception) -> Any:
    asked: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        card = await fcdo.advice_for(place, read=lambda slug: fcdo.read_page(slug, client=client))
    return card, asked


LISBON = listed("Lisbon", "Portugal")
_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}")


# --- which page -------------------------------------------------------------------------------


def test_every_country_in_the_place_list_has_a_row() -> None:
    from app.sources import fcdo_pages
    from app.tools.place_match import _raw

    assert set(_raw()["places"]) == set(fcdo_pages._table()["countries"])


def test_every_territory_with_its_own_code_has_a_row() -> None:
    from app.sources import country_codes, fcdo_pages

    codes = json.loads((country_codes._DATA / "country_codes.json").read_text(encoding="utf-8"))[
        "own"
    ]
    assert set(codes.values()) == set(fcdo_pages._table()["territories"])


def test_every_page_in_the_table_is_in_govuks_index_with_its_name() -> None:
    from app.sources import fcdo_pages

    table = fcdo_pages._table()
    index = recorded("index")["pages"]
    rows = [*table["countries"].values(), *table["territories"].values(), *table["places"]]
    used = {row["page"] for row in rows if row["page"] is not None}
    assert table["pages"] == {slug: index[slug] for slug in used}
    assert all(date.fromisoformat(row["read"]) >= date(2026, 12, 25) for row in rows)


def test_every_listed_place_resolves() -> None:
    for place in places():
        advice_page(about_place(place))


@pytest.mark.parametrize(
    ("name", "country", "slug"),
    [
        ("Lisbon", "Portugal", "portugal"),
        ("Hong Kong", "China", "hong-kong"),
        ("Macau", "China", "macao"),
        ("Beijing", "China", "china"),
        ("Papeete", "France", "french-polynesia"),
        ("Willemstad", "Netherlands", "curacao"),
        ("Aruba", "Netherlands", "aruba"),
        ("Nuuk", "Denmark", "denmark"),
        ("Tórshavn Municipality", "Denmark", "denmark"),
        ("Prague", "Czech Republic", "czechia"),
        ("Guam", "United States", "usa"),
        ("Western Sahara", "Western Sahara", "western-sahara"),
        ("Saint Martin", "France", "st-martin-and-st-barthelemy"),
        ("Saint Martin", "Netherlands", "sint-maarten"),
        ("Yakassé-Feyassé", "Ivory Coast", "cote-d-ivoire"),
        ("Jerusalem", "Israel", "israel"),
        ("Jerusalem", "Palestine", "palestine"),
    ],
)
def test_a_place_takes_the_page_that_covers_it(name: str, country: str, slug: str) -> None:
    page = advice_page(listed(name, country))

    assert page is not None
    assert page.slug == slug


@pytest.mark.parametrize(
    ("saved", "country", "slug"),
    [("Yalta", "Russia", "ukraine"), ("Hong Kong", "China", "hong-kong")],
)
def test_a_trip_saved_with_an_old_country_is_looked_up_by_id(
    saved: str, country: str, slug: str
) -> None:
    """#287 moved Yalta to Ukraine; a trip saved before keeps "Russia" (Q128499)."""
    now = "Ukraine" if saved == "Yalta" else "China"
    old = listed(saved, now).model_copy(update={"country": country, "country_code": "RU"})

    page = advice_page(old)

    assert page is not None
    assert page.slug == slug


def test_a_place_the_list_no_longer_has_takes_no_page() -> None:
    gone = TripPlace(
        id="Q15966495",
        name="Republic of Crimea",
        country="Russia",
        country_code="RU",
        kind="region",
        position=GeoPoint(lat=45, lon=34),
        facts_at=None,
    )

    assert advice_page(gone) is None
    assert listed_today(gone) == gone


# --- the page ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("slug", "day"),
    [
        ("portugal", date(2026, 12, 18)),
        # `details.updated_at` says 27 Oct and `updated_at` 15 Dec; the page says 7 October.
        ("india", date(2026, 10, 7)),
        ("hong-kong", date(2026, 4, 1)),
    ],
)
def test_the_date_is_the_one_on_the_public_page(slug: str, day: date) -> None:
    assert parsed(slug).updated_on == day


def test_a_date_is_the_day_in_london() -> None:
    payload = {**recorded("portugal"), "public_updated_at": "2026-07-01T23:30:00+00:00"}

    page = fcdo.parse_page("portugal", payload, read_at=datetime.now(UTC))

    assert page.updated_on == date(2026, 7, 2)  # 00:30 British Summer Time


def block(page: fcdo.Page, section: str, heading: str) -> fcdo.Block:
    return next(b for b in page.blocks if (b.section, b.heading) == (section, heading))


def test_a_block_is_quoted_word_for_word_with_its_own_link() -> None:
    visa = block(parsed("india"), "entry", "Visa requirements")

    assert visa.text.startswith(
        "You must have a visa to visit India unless you are an Overseas Citizen of India (OCI) "
        "cardholder.\n\n"
    )
    assert visa.group == "Entry requirements"
    assert visa.url == (
        "https://www.gov.uk/foreign-travel-advice/india/entry-requirements#visa-requirements"
    )


def test_a_list_keeps_its_lead_in_and_its_lines() -> None:
    warnings = block(parsed("india"), "warnings", "Areas where FCDO advises against travel")

    assert (
        "Jammu-Srinagar national highway), except for:\n\n"
        "• travel by air to and from the city of Jammu\n"
        "• travel within the city of Jammu\n\n"
        "Manipur\n\n"
    ) in warnings.text
    assert warnings.url == (
        "https://www.gov.uk/foreign-travel-advice/india#areas-where-fcdo-advises-against-travel"
    )


def test_text_before_the_first_heading_takes_the_parts_title() -> None:
    first = next(b for b in parsed("portugal").blocks if b.section == "warnings")

    assert first.heading == "Warnings and insurance"
    assert "This travel advice also covers Madeira, Porto Santo and the Azores." in first.text
    assert first.url == "https://www.gov.uk/foreign-travel-advice/portugal"


def test_a_heading_straight_after_a_heading_keeps_both() -> None:
    page = page_with("<h2 id='a'>Areas</h2><h2 id='b'>The border</h2><p>Text.</p>")

    first = next(b for b in page.blocks if b.section == "warnings")

    assert (first.heading, first.text) == ("Areas", "The border\n\nText.")


def test_a_heading_with_nothing_after_it_is_kept() -> None:
    """No part ended this way on 25 Dec 2026; a heading is text all the same."""
    page = page_with("<h2 id='a'>Areas</h2><p>Text.</p><h2 id='b'>More information</h2>")

    first = next(b for b in page.blocks if b.section == "warnings")

    assert (first.heading, first.text) == ("Areas", "Text.\n\nMore information")


def page_with(warnings: str) -> fcdo.Page:
    payload = recorded("portugal")
    parts = [{**p} for p in payload["details"]["parts"]]
    parts[0]["body"] = warnings
    changed = {**payload, "details": {**payload["details"], "parts": parts}}
    return fcdo.parse_page("portugal", changed, read_at=datetime.now(UTC))


def changed(slug: str, **details: Any) -> dict[str, Any]:
    payload = recorded(slug)
    return {**payload, "details": {**payload["details"], **details}}


def read(slug: str, payload: Any) -> fcdo.Page:
    return fcdo.parse_page(slug, payload, read_at=datetime(2026, 12, 25, tzinfo=UTC))


@pytest.mark.parametrize(
    ("slug", "name", "lines"),
    [
        (
            "afghanistan",
            "Afghanistan",
            ["FCDO advises against all travel to Afghanistan."],
        ),
        (
            "saudi-arabia",
            "Saudi Arabia",
            [
                "FCDO advises against all travel to parts of Saudi Arabia.",
                "FCDO advises against all but essential travel to parts of Saudi Arabia.",
            ],
        ),
        ("portugal", "Portugal", []),
    ],
)
def test_the_card_says_what_fcdo_advises_against(slug: str, name: str, lines: list[str]) -> None:
    """Working: `details.alert_status` of each recording; "all travel" is said first. The
    wording is the owner's (25 Dec 2026)."""
    place = listed(name, name)

    card = fcdo.filled_card(place, AdvicePage(slug, name), parsed(slug))

    assert card.warnings == lines


def test_a_whole_country_but_essential_alert_has_its_line() -> None:
    status = ["avoid_all_but_essential_travel_to_whole_country"]
    page = read("portugal", changed("portugal", alert_status=status))

    card = fcdo.filled_card(LISBON, AdvicePage("portugal", "Portugal"), page)

    assert card.warnings == ["FCDO advises against all but essential travel to Portugal."]


@pytest.mark.parametrize(
    "details",
    [{"alert_status": None}, {"alert_status": ["avoid_everything"]}, {"alert_status": "x"}],
    ids=["null", "unknown", "not-a-list"],
)
def test_an_alert_status_that_is_not_known_is_never_no_warning(details: dict[str, Any]) -> None:
    with pytest.raises(SourceFailed):
        read("portugal", changed("portugal", **details))


def test_a_missing_alert_status_is_a_changed_format() -> None:
    payload = recorded("portugal")
    kept = {k: v for k, v in payload["details"].items() if k != "alert_status"}

    with pytest.raises(SourceFailed):
        read("portugal", {**payload, "details": kept})


def test_the_card_says_when_the_page_has_a_map() -> None:
    """Afghanistan's recording has `details.image`; Portugal's has none."""
    for slug, name, has in (("afghanistan", "Afghanistan", True), ("portugal", "Portugal", False)):
        page = AdvicePage(slug, name)
        assert fcdo.filled_card(listed(name, name), page, parsed(slug)).has_map is has


def test_a_new_part_is_offered_and_not_lost() -> None:
    blocks = [b for b in parsed("saudi-arabia").blocks if b.section == "other"]

    assert blocks
    assert {b.group for b in blocks} == {"Pilgrimage"}
    assert blocks[0].url.startswith(
        "https://www.gov.uk/foreign-travel-advice/saudi-arabia/pilgrimage"
    )


@pytest.mark.parametrize("part", ["entry-requirements", "safety-and-security", "health"])
def test_a_page_without_one_main_part_is_refused(part: str) -> None:
    parts = [p for p in recorded("portugal")["details"]["parts"] if p["slug"] != part]

    with pytest.raises(SourceFailed):
        read("portugal", changed("portugal", parts=parts))


@pytest.mark.parametrize("tag", ["dt", "dd", "section", "address", "blockquote", "article"])
def test_the_words_of_two_blocks_never_join(tag: str) -> None:
    page = page_with(f"<{tag}>one</{tag}><{tag}>two</{tag}>")

    first = next(b for b in page.blocks if b.section == "warnings")

    assert first.text == "one\n\ntwo"


def test_a_script_left_open_never_swallows_the_rest_silently() -> None:
    with pytest.raises(SourceFailed):
        page_with("<p>One.</p><script>var a;<p>Two.</p>")


def test_the_passages_hold_every_block_of_the_sections_asked() -> None:
    page = parsed("portugal")
    sections = get_args(fcdo.Section)

    quoted = fcdo.passages_of(
        LISBON, AdvicePage("portugal", "Portugal"), page, sections, lambda blocks: frozenset()
    )

    assert sorted(p.text for p in quoted.passages) == sorted(b.text for b in page.blocks)
    assert len(quoted.passages) == len(page.blocks)
    assert quoted.title == "Travel advice: Portugal"


class Drip(httpx.AsyncByteStream):
    """An answer that keeps sending, a byte at a time, and never ends in time."""

    async def __aiter__(self) -> AsyncIterator[bytes]:
        while True:
            await asyncio.sleep(0.02)
            yield b" "


async def test_a_page_that_drips_in_is_given_up_with_its_link(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fcdo, "TOTAL_SECONDS", 0.2)

    async with asyncio.timeout(5):
        card, _ = await card_for(LISBON, httpx.Response(200, stream=Drip()))

    assert (card.state, card.updated_on) == ("error", None)


async def test_a_uk_place_saved_under_another_country_is_still_in_the_uk() -> None:
    york = listed("York", "United Kingdom").model_copy(
        update={"country": "France", "country_code": "FR"}
    )

    card, asked = await card_for(york, httpx.Response(500))

    assert card is None
    assert asked == []


def test_html_is_read_as_text_and_never_kept() -> None:
    page = page_with(
        "<h2>One</h2><script>steal()</script><style>p{}</style>"
        "<p>A &amp; B <a href='javascript:x()'>link</a>, <strong>bold</strong>.<br>Next</p>"
        "<ol><li><p>first</p></li><li>second<ul><li>inner</li></ul></li></ol>"
        "<p>&lt;img onerror=x&gt;</p>"
    )

    first = next(b for b in page.blocks if b.section == "warnings")

    assert first.text == (
        "A & B link, bold.\nNext\n\n1. first\n2. second\n  • inner\n\n<img onerror=x>"
    )


def _squashed(text: str) -> str:
    return "".join(text.split())


@pytest.mark.parametrize("slug", RECORDED)
def test_no_word_of_the_page_is_lost_or_added(slug: str) -> None:
    """Every character of each part's HTML text is in its blocks, in order, and no other: the
    markers of lists aside."""
    page = parsed(slug)
    for part in recorded(slug)["details"]["parts"]:
        section = fcdo._section(part["slug"])
        said = ""
        for n, b in enumerate(b for b in page.blocks if b.section == section):
            said += ("" if n == 0 and b.heading == b.group else b.heading) + b.text
        said = re.sub(r"(?m)^\s*(•|\d+\.) ", "", said)
        source = html.unescape(re.sub(r"<[^>]+>", "", part["body"]))
        assert _squashed(said) == _squashed(source)


@pytest.mark.parametrize(
    "change",
    [
        {"document_type": "redirect"},
        {"base_path": "/foreign-travel-advice/spain"},
        {"withdrawn_notice": {"explanation": "x"}},
        {"public_updated_at": None},
        {"public_updated_at": "2026-12-18T10:00:00"},
        {"details": {"parts": []}},
        {"title": " "},
    ],
)
def test_an_answer_that_is_not_the_page_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises((SourceFailed, ValueError)):
        fcdo.parse_page("portugal", {**recorded("portugal"), **change}, read_at=datetime.now(UTC))


# --- the card ---------------------------------------------------------------------------------


async def test_the_card_has_the_link_the_date_and_its_licence() -> None:
    card, asked = await card_for(
        listed("Lisbon", "Portugal"), httpx.Response(200, json=recorded("portugal"))
    )

    assert str(asked[0].url) == "https://www.gov.uk/api/content/foreign-travel-advice/portugal"
    assert card.state == "filled"
    assert (card.place, card.title) == ("Portugal", "Portugal travel advice")
    assert str(card.fcdo_url) == "https://www.gov.uk/foreign-travel-advice/portugal"
    assert card.updated_on == date(2026, 12, 18)
    (label,) = card.sources
    assert (label.status, label.source) == ("live", "FCDO, gov.uk, Open Government Licence v3.0")
    assert label.captured_at is not None
    assert (card.about.id, card.about.country) == ("Q597", "Portugal")


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(500),
        httpx.Response(303, headers={"location": "https://example.com/"}),
        httpx.Response(200, content=b"not json"),
        httpx.Response(200, content=b"x" * 1_000_001),
        httpx.Response(200, json={}),
        httpx.ConnectTimeout("slow"),
    ],
)
async def test_a_page_that_cannot_be_read_still_shows_its_link(
    answer: httpx.Response | Exception,
) -> None:
    card, _ = await card_for(listed("Lisbon", "Portugal"), answer)

    assert (card.state, card.updated_on, card.title) == ("error", None, None)
    assert str(card.fcdo_url) == "https://www.gov.uk/foreign-travel-advice/portugal"
    assert [label.status for label in card.sources] == ["unavailable"]


async def test_a_place_with_no_page_gets_the_general_link_and_says_so() -> None:
    card, asked = await card_for(listed("Jersey", "Jersey"), httpx.Response(500))

    assert asked == []
    assert card.state == "not_known"
    assert str(card.fcdo_url) == TRAVEL_ADVICE
    assert card.missing == "Layover has no FCDO travel advice page for Jersey"
    assert card.updated_on is None


async def test_a_place_in_the_uk_has_no_card() -> None:
    card, asked = await card_for(listed("York", "United Kingdom"), httpx.Response(500))

    assert (card, asked) == (None, [])


async def test_calls_are_at_least_a_tenth_of_a_second_apart() -> None:
    times: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        times.append(time.monotonic())
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        for _ in range(3):
            with pytest.raises(SourceFailed):
                await fcdo.read_page("portugal", client=client)

    gaps = [b - a for a, b in itertools.pairwise(times)]
    assert all(gap >= 0.095 for gap in gaps), gaps  # the timer's own grain aside


# --- recordings -------------------------------------------------------------------------------


@pytest.mark.parametrize("slug", [*RECORDED, "index"])
def test_a_recording_holds_no_secret(slug: str) -> None:
    assert find_secrets(recorded(slug)) == []


@pytest.mark.live
@pytest.mark.parametrize("slug", RECORDED)
async def test_live_record_the_page(slug: str) -> None:
    async with httpx.AsyncClient() as client:
        answer = await client.get(fcdo.API + slug, headers={"User-Agent": "data-refresh/1.0"})
    answer.raise_for_status()
    payload = answer.json()
    keys = ("base_path", "document_type", "title", "public_updated_at", "updated_at")
    kept = {key: payload[key] for key in keys} | {"withdrawn_notice": payload["withdrawn_notice"]}
    details = payload["details"]
    wanted = ("reviewed_at", "updated_at", "alert_status", "image", "parts")
    kept["details"] = {key: details[key] for key in wanted if key in details}
    fcdo.parse_page(slug, kept, read_at=datetime.now(UTC))
    record = Recording(
        provider="govuk",
        captured_at=datetime.now(UTC).date(),
        source=fcdo.API + slug,
        request={"method": "GET", "path": f"/api/content/foreign-travel-advice/{slug}"},
        response=kept,
    )
    path = RECORDED_DIR / "govuk" / f"{slug}.json"
    text = json.dumps(record.model_dump(mode="json"), ensure_ascii=False, indent=1)
    text = _ADDRESS.sub("[address removed]", text)  # a recording holds no email address
    path.write_text(text + "\n", encoding="utf-8")


@pytest.mark.parametrize("name", ["Cook Islands", "Niue", "Tokelau"])
def test_each_pacific_island_country_takes_the_page_of_all_three(name: str) -> None:
    """GOV.UK has one page for the three (its index, read 25 Dec 2026)."""
    page = advice_page(listed(name, name))
    assert page == AdvicePage("cook-islands-tokelau-and-niue", "Cook Islands, Tokelau and Niue")


def test_a_trip_saved_for_yakasse_feyasse_under_france_takes_ivory_coasts_page() -> None:
    """The saved trip is read as it was saved: it keeps France. Only the advice page is looked
    up in today's list (#490)."""
    saved = TripPlace(
        id="Q3571353",
        name="Yakassé-Feyassé",
        country="France",
        country_code="FR",
        kind="town",
        position=GeoPoint(lat=6.95, lon=-3.4167),
        facts_at=None,
    )
    page = advice_page(saved)
    assert page is not None
    assert page.slug == "cote-d-ivoire"
    assert listed_today(saved).country == "Ivory Coast"
    assert (saved.country, saved.country_code) == ("France", "FR")
