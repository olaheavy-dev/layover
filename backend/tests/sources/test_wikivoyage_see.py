"""Tests for the Wikivoyage "See" listings reader (app.sources.wikivoyage_see), issue #326 (P6a).

Expected failure before the adapter exists: `app.sources.wikivoyage_see` cannot be imported.

Wikivoyage's `{{see}}` listing template: https://en.wikivoyage.org/wiki/Template:See, parameters
`name`, `wikidata` and `content` (the description). The text is CC BY-SA 4.0. Listings join an
OpenStreetMap sight only by Wikidata ID, never by name. The recordings in
tests/recorded/wikivoyage/ keep only those three parameters of each `{{see}}` template: no phone,
email or address. The two `live` tests rewrite them.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
import pytest

from app.sources import osm_dining, wikivoyage_see
from app.sources.errors import SourceFailed
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording

WIKIVOYAGE_API = "https://en.wikivoyage.org/w/api.php"
PLACES = (("lisbon", "Lisbon", "Q597"), ("york", "York", "Q42462"))


def page(
    wikitext: str,
    *,
    title: str = "Lisbon",
    qid: str | None = "Q597",
    missing: bool = False,
) -> dict[str, Any]:
    entry: dict[str, Any] = {"title": title}
    if missing:
        entry["missing"] = True
    else:
        entry["revisions"] = [{"slots": {"main": {"content": wikitext}}}]
        if qid is not None:
            entry["pageprops"] = {"wikibase_item": qid}
    return {"query": {"pages": [entry]}}


def client_for(
    payload: Any, *, status: int = 200, seen: list[httpx.Request] | None = None
) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def guide(
    payload: Any, title: str = "Lisbon", qid: str = "Q597"
) -> wikivoyage_see.Guide | None:
    async with client_for(payload) as client:
        return await wikivoyage_see.guide_for(title, qid, client=client)


WIKITEXT = """
== See ==
{{see
| name=Castle | alt= | url=http://example.com | email=someone@example.com
| address= | lat=38.7 | long=-9.1 | directions=
| phone=+351 21 000 0000 | tollfree= | hours=9-18 | price=EUR 10
| wikidata=Q1000001 | lastedit=2026-01-02
| content=A [[hill|hilltop]] '''fortress''' with views.<ref>Source</ref>
}}
{{see | name=Museum | wikidata=Q1000002 | content=}}
{{do | name=A tour | wikidata=Q1000003 | content=Not a see listing.}}
{{See|name=Same name, other ID|wikidata=Q1000004|content=Uses a {{convert|10|m}} template.}}
{{see | name=No ID | content=Text with no Wikidata ID}}
"""


@pytest.mark.anyio
async def test_reads_see_listings_by_wikidata_id() -> None:
    """Working: of the five templates in WIKITEXT, the `{{do}}` is not a "See" listing, and the
    one with no `wikidata` cannot be joined, so three listings are read; Q1000001 has text and
    Q1000002 has an empty `content`, which is None, never "". Wiki markup is cleaned:
    `[[hill|hilltop]]` reads "hilltop" and the bold marks and the `<ref>` go. Q1000004's text has
    an inline `{{convert}}` template Layover does not understand, so its text is None: a hole
    in a sentence is worse than no text."""
    found = await guide(page(WIKITEXT))
    assert found is not None
    assert set(found.listings) == {"Q1000001", "Q1000002", "Q1000004"}
    assert found.listings["Q1000001"].content == "A hilltop fortress with views."
    assert found.listings["Q1000001"].name == "Castle"
    assert found.listings["Q1000002"].content is None
    assert found.listings["Q1000004"].content is None  # an unknown template: no broken text
    assert str(found.url) == "https://en.wikivoyage.org/wiki/Lisbon"


@pytest.mark.anyio
async def test_a_marker_template_reads_as_its_name_and_other_templates_drop_the_text() -> None:
    """Working: `{{marker|type=see|name=Roman column|lat=1|long=2}}` is the place name written
    in the sentence, "Roman column"; a `{{convert|10|m}}` in the same text is not understood, so
    the whole text is None."""
    text = (
        "{{see | name=A | wikidata=Q1 | content=Pass the {{marker|type=see|name=Roman column"
        "|lat=53.9|long=-1.08}} on the left.}}"
        "{{see | name=B | wikidata=Q2 | content=It is {{convert|10|m}} high.}}"
    )
    found = await guide(page(text))
    assert found is not None
    assert found.listings["Q1"].content == "Pass the Roman column on the left."
    assert found.listings["Q2"].content is None


@pytest.mark.anyio
async def test_the_york_recording_reads_its_inline_markers_as_names() -> None:
    """York Minster's text in tests/recorded/wikivoyage/york.json (14 Dec 2026) holds three
    `{{marker|type=see|name=...}}` templates: "statue of Constantine the Great", "Roman column"
    and "Dean's Park". Working: each becomes its name, so the sentence reads "On the south side
    of the Minster outside, don't miss the statue of Constantine the Great, who was in 306 AD
    proclaimed emperor of Rome in York." The Snickelways text holds `{{ISBN|...}}`, which is not
    understood, so it gives no text (None), not "(  )"."""
    found = await guide(load_recording("wikivoyage", "york").response, "York", "Q42462")
    assert found is not None
    minster = found.listings["Q252575"].content
    assert minster is not None
    assert (
        "don't miss the statue of Constantine the Great, who was in 306 AD proclaimed emperor "
        "of Rome in York." in minster
    )
    assert "a Roman column which was unearthed" in minster
    assert "relax in the Dean's Park \u2013 a simple expanse" in minster
    assert "{{" not in minster
    assert found.listings["Q7547729"].content is None


@pytest.mark.anyio
async def test_no_phone_email_or_address_is_kept() -> None:
    found = await guide(page(WIKITEXT))
    assert found is not None
    dumped = json.dumps([v.model_dump(mode="json") for v in found.listings.values()])
    for private in ("someone@example.com", "+351", "example.com"):
        assert private not in dumped


@pytest.mark.anyio
async def test_a_page_about_another_item_is_not_used() -> None:
    """Working: the page "York" answers with the Wikidata item Q1, not Q42462, so a name that
    leads to a different place gives no guide (never a join by name)."""
    assert await guide(page(WIKITEXT, title="York", qid="Q1"), "York", "Q42462") is None
    assert await guide(page(WIKITEXT, qid=None)) is None


@pytest.mark.anyio
async def test_a_missing_page_is_no_guide_not_a_failure() -> None:
    assert await guide(page("", missing=True)) is None


@pytest.mark.anyio
async def test_a_page_with_no_see_listings_is_an_empty_guide() -> None:
    found = await guide(page("== Understand ==\nText."))
    assert found is not None
    assert found.listings == {}


@pytest.mark.anyio
async def test_the_first_listing_for_an_id_wins() -> None:
    text = "{{see|name=First|wikidata=Q5|content=One}}{{see|name=Second|wikidata=Q5|content=Two}}"
    found = await guide(page(text))
    assert found is not None
    assert found.listings["Q5"].name == "First"


@pytest.mark.anyio
async def test_a_refusal_timeout_or_unreadable_answer_is_a_failure() -> None:
    for status in (429, 500, 503):
        async with client_for(page(WIKITEXT), status=status) as client:
            with pytest.raises(SourceFailed):
                await wikivoyage_see.guide_for("Lisbon", "Q597", client=client)

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def garbled(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>busy</html>")

    for handler in (slow, garbled):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(SourceFailed):
                await wikivoyage_see.guide_for("Lisbon", "Q597", client=client)
    # The API's own errors come back as a 200 with an "error" member (for example ratelimited).
    payloads: list[Any] = [
        {"error": {"code": "ratelimited"}},
        {"query": {}},
        [],
        {"query": {"pages": 1}},
    ]
    for payload in payloads:
        async with client_for(payload) as client:
            with pytest.raises(SourceFailed):
                await wikivoyage_see.guide_for("Lisbon", "Q597", client=client)


@pytest.mark.anyio
async def test_the_request_is_one_get_with_a_user_agent() -> None:
    seen: list[httpx.Request] = []
    async with client_for(page(WIKITEXT), seen=seen) as client:
        await wikivoyage_see.guide_for("Lisbon", "Q597", client=client)
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "GET"
    assert str(request.url).startswith(WIKIVOYAGE_API)
    assert request.url.params["titles"] == "Lisbon"
    assert request.url.params["redirects"] == "1"
    assert request.headers["user-agent"] == osm_dining.USER_AGENT


def test_the_recordings_have_their_date_and_source() -> None:
    for name, title, _ in PLACES:
        recording = load_recording("wikivoyage", name)
        assert recording.captured_at <= date.today()
        assert str(recording.source) == WIKIVOYAGE_API
        assert recording.request["params"]["titles"] == title
        assert find_secrets(recording.model_dump(mode="json")) == []


@pytest.mark.anyio
async def test_reads_the_recorded_guides() -> None:
    """The recorded Lisbon and York guides (captured 14 Dec 2026), read through the adapter.

    Working: the recording keeps each `{{see}}` template's name, Wikidata ID and content only. The
    York recording holds `{{see}}` templates (the first is York Minster, Q252575), so every
    listing the adapter reads has a name and an ID that is "Q" and digits. The Lisbon recording
    holds none (its text is empty: its listings may sit on district pages), so its guide is real
    and empty: no listing, no text, never an invented one. The page's own item must match the
    place's Wikidata ID (Q597, Q42462: places.json), or there is no guide.
    Source: the recordings in tests/recorded/wikivoyage/, read 14 Dec 2026.
    """
    lisbon = await guide(load_recording("wikivoyage", "lisbon").response, "Lisbon", "Q597")
    assert lisbon is not None
    assert lisbon.listings == {}
    recording = load_recording("wikivoyage", "york")
    found = await guide(recording.response, "York", "Q42462")
    assert found is not None
    assert found.listings["Q252575"].name == "York Minster"
    for wikidata, listing in found.listings.items():
        assert wikidata.startswith("Q")
        assert listing.name
        assert listing.content is None or listing.content.strip() == listing.content
        assert "{{" not in (listing.content or "")
        assert "[[" not in (listing.content or "")
    assert await guide(recording.response, "York", "Q1") is None


def slim_wikitext(wikitext: str) -> str:
    """Each `{{see}}` template cut to name, wikidata and content: nothing else is written."""
    kept = []
    for template in wikivoyage_see.see_templates(wikitext):
        params = wikivoyage_see.template_params(template)
        parts = [f"{key}={params[key]}" for key in ("name", "wikidata", "content") if key in params]
        kept.append("{{see | " + " | ".join(parts) + " }}")
    return "\n".join(kept)


def _live(name: str, title: str) -> dict[str, Any]:
    params = wikivoyage_see.request_params(title)
    answer = httpx.get(
        wikivoyage_see.API_URL,
        params=params,
        headers={"User-Agent": osm_dining.USER_AGENT},
        timeout=wikivoyage_see.TIMEOUT_SECONDS,
    )
    answer.raise_for_status()
    pages = answer.json()["query"]["pages"]
    assert len(pages) == 1
    assert "revisions" in pages[0]
    slim_page: dict[str, Any] = {
        "title": pages[0]["title"],
        "pageprops": {"wikibase_item": pages[0]["pageprops"]["wikibase_item"]},
        "revisions": [
            {
                "slots": {
                    "main": {
                        "content": slim_wikitext(
                            pages[0]["revisions"][0]["slots"]["main"]["content"]
                        )
                    }
                }
            }
        ],
    }
    recording: dict[str, Any] = {
        "provider": "wikivoyage",
        "captured_at": date.today().isoformat(),
        "source": wikivoyage_see.API_URL,
        "request": {"method": "GET", "params": params, "user_agent": osm_dining.USER_AGENT},
        "response": {"query": {"pages": [slim_page]}},
    }
    assert find_secrets(recording) == []
    Recording.model_validate(recording)
    path = RECORDED_DIR / "wikivoyage" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return recording


@pytest.mark.live
@pytest.mark.parametrize(
    ("name", "title"), [(n, t) for n, t, _ in PLACES], ids=[n for n, _, _ in PLACES]
)
def test_live_wikivoyage_rewrites_the_recording(name: str, title: str) -> None:
    """Calls the real Wikivoyage API for one guide and rewrites its recording (once per guide):
    `uv run pytest tests/sources -m live -k "wikivoyage and lisbon"`."""
    _live(name, title)
