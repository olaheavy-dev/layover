"""Tests for the place introduction (app.sources.place_intro), issue #433.

Expected failure before the adapter exists: `app.sources.place_intro` cannot be imported.

The MediaWiki Action API with TextExtracts (https://www.mediawiki.org/wiki/Extension:TextExtracts#API):
`prop=extracts&exintro&explaintext` gives a page's opening section as plain text, with templates
rendered and references left out. `pageprops` gives the page's Wikidata ID and marks a
disambiguation page. The recordings in tests/recorded/wikivoyage/ and wikipedia/ are Lisbon's
pages (CC BY-SA 4.0); the `live` test rewrites them.
"""

from __future__ import annotations

import json
from datetime import date
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.contract.place import TripPlace
from app.contract.widgets.place_intro import PlaceIntro
from app.sources import guide_items, osm_dining, place_intro
from app.sources.place_intro import intro_for
from tests.facts.places import LISBON, TROMSO
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording

SITES = {"wikivoyage": "en.wikivoyage.org", "wikipedia": "en.wikipedia.org"}


def page(
    extract: str,
    *,
    qid: str | None = "Q597",
    missing: bool = False,
    disambiguation: bool = False,
    title: str = "Lisbon",
) -> httpx.Response:
    entry: dict[str, Any] = {"title": title}
    if missing:
        entry["missing"] = True
    else:
        entry["extract"] = extract
        props: dict[str, str] = {} if qid is None else {"wikibase_item": qid}
        if disambiguation:
            props["disambiguation"] = ""
        entry["pageprops"] = props
    return httpx.Response(200, json={"query": {"pages": [entry]}})


def missing_page() -> httpx.Response:
    return page("", missing=True)


async def intro(
    *answers: httpx.Response | Exception, place: TripPlace = LISBON
) -> tuple[PlaceIntro, list[httpx.Request]]:
    """The card of `place` (Lisbon), with the sites answering `answers` in order."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        answer = answers[len(seen) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await intro_for(place, client=client), seen


def recorded(site: str) -> dict[str, Any]:
    return load_recording(site, "intro-lisbon").response


def extract_of(site: str) -> str:
    return str(recorded(site)["query"]["pages"][0]["extract"])


@pytest.mark.anyio
async def test_intro_for_quotes_the_wikivoyage_guide_word_for_word() -> None:
    """The guide's opening paragraphs, unchanged, credited with a link and the licence.

    Working: each non-empty line of the recorded extract is a paragraph; the first three at most
    are shown, exactly as written.
    Source: tests/recorded/wikivoyage/intro-lisbon.json (captured 22 Dec 2026).
    """
    card, seen = await intro(httpx.Response(200, json=recorded("wikivoyage")))

    lines = [line.strip() for line in extract_of("wikivoyage").split("\n") if line.strip()]
    assert card.state == "filled"
    assert card.paragraphs == lines[:3]
    assert card.paragraphs[0].startswith("Lisbon (Portuguese: Lisboa) is the capital of Portugal")
    assert (card.place, card.intro_source, card.hero_line, card.photo) == (
        "Lisbon",
        "wikivoyage",
        None,
        None,
    )
    (label,) = card.sources
    assert (label.status, label.source) == ("live", "Wikivoyage, CC BY-SA 4.0")
    assert str(label.source_url) == "https://en.wikivoyage.org/wiki/Lisbon"
    assert label.captured_at is not None
    (request,) = seen
    assert request.url.host == SITES["wikivoyage"]
    assert dict(request.url.params) == {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": "Lisbon",
        "prop": "extracts|pageprops",
        "exintro": "1",
        "explaintext": "1",
        "ppprop": "wikibase_item|disambiguation",
    }
    assert request.headers["user-agent"] == osm_dining.USER_AGENT


@pytest.mark.anyio
async def test_intro_for_shows_at_most_three_paragraphs() -> None:
    """Working: five lines, one blank: the first three non-blank ones are One, Two, Three.
    Source: issue #433, "at most three paragraphs"."""
    card, _ = await intro(page("One.\n\nTwo.\nThree.\nFour.\nFive."))
    assert card.paragraphs == ["One.", "Two.", "Three."]


@pytest.mark.anyio
async def test_intro_for_removes_footnote_marks_and_nothing_else() -> None:
    """Working: "[1]", "[note 2]" and "[citation needed]" are footnote marks; "[liʒ]" is text.
    Source: https://en.wikipedia.org/wiki/Help:Footnotes"""
    card, _ = await intro(page("A city.[1][note 2] Said [liʒ].[citation needed]"))
    assert card.paragraphs == ["A city. Said [liʒ]."]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "broken", ["{{Infobox}}", "<b>Lisbon</b>", "[[Portugal]]", "== See ==", "<ref>x</ref>"]
)
async def test_intro_for_never_shows_markup(broken: str) -> None:
    """A paragraph with markup left in it ends the quote: it is never shown, and never edited.

    Working: the first line is clean and kept; the second is not, so it and what follows go.
    Source: issue #433, "markup is plain text, never HTML".
    """
    card, _ = await intro(page(f"A city.\n{broken}\nMore."))
    assert card.paragraphs == ["A city."]


FALLBACKS: dict[str, httpx.Response] = {
    "no guide": missing_page(),
    "another place's guide": page("Elsewhere.", qid="Q999"),
    "no Wikidata ID": page("Elsewhere.", qid=None),
    "a disambiguation page": page("Lisbon may be:", disambiguation=True),
    "an empty opening": page(""),
    "only markup": page("{{x}}"),
}


def test_the_safe_words_are_the_ones_the_copy_checks_refuse() -> None:
    """Working: the app cannot import tools/, so its pattern must be the same text.
    Source: tools/check_boards.py (decision 0011 rule 6)."""
    path = Path(__file__).resolve().parents[3] / "tools" / "check_boards.py"
    spec = spec_from_file_location("check_boards", path)
    assert spec is not None
    assert spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (place_intro.SAFE.pattern, place_intro.SAFE.flags) == (
        module.SAFE.pattern,
        module.SAFE.flags,
    )


@pytest.mark.anyio
@pytest.mark.parametrize("word", ["safe", "Safer", "SAFEST", "safely", "unsafe"])
async def test_intro_for_ends_the_quote_before_a_paragraph_that_says_safe(word: str) -> None:
    """Working: the second paragraph says it, so only the first is quoted, and nothing after.
    Source: register, 22 Dec 2026: "End the quote before it"."""
    card, _ = await intro(page(f"One.\nOne of the cleanest and {word} cities.\nThree."))
    assert card.paragraphs == ["One."]


@pytest.mark.anyio
async def test_intro_for_allows_safety() -> None:
    """Working: "Safety" and "safeguard" are not the words. Source: the same register line."""
    card, _ = await intro(page("Safety is a word.\nThe harbour is a safeguard."))
    assert card.paragraphs == ["Safety is a word.", "The harbour is a safeguard."]


@pytest.mark.anyio
async def test_intro_for_a_guide_that_opens_with_safe_uses_wikipedia_and_gives_no_reason() -> None:
    """Working: the guide was found and matched, so "could not match a guide" would be untrue.
    Source: the same register line; "Couldn't match a guide"."""
    card, seen = await intro(page("A safe city.\nTwo."), page("From Wikipedia."))
    assert (card.intro_source, card.paragraphs) == ("wikipedia", ["From Wikipedia."])
    assert card.guide_unmatched is False
    assert len(seen) == 2


@pytest.mark.anyio
async def test_intro_for_two_pages_that_open_with_safe_is_not_known() -> None:
    card, _ = await intro(page("A safe city."), page("The safest town."))
    assert (card.state, card.paragraphs) == ("not_known", [])


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("first", "unmatched"),
    [
        (missing_page(), True),
        (page("Text.", qid="Q1"), True),
        (page("Text.", disambiguation=True), True),
        (page(""), False),
        (page("{{broken}}"), False),
    ],
    ids=["no page", "another place", "disambiguation", "empty", "markup"],
)
async def test_intro_for_says_when_no_guide_matched(first: httpx.Response, unmatched: bool) -> None:
    """Working: the website says it "could not match a Wikivoyage guide" only when that is so.
    Source: register, 22 Dec 2026: "Couldn't match a guide"."""
    card, _ = await intro(first, page("From Wikipedia."))
    assert (card.intro_source, card.guide_unmatched) == ("wikipedia", unmatched)


@pytest.mark.anyio
@pytest.mark.parametrize(("length", "source"), [(3000, "wikivoyage"), (3001, "wikipedia")])
async def test_intro_for_a_very_long_paragraph_makes_the_page_unusable(
    length: int, source: str
) -> None:
    """Working: 3,000 characters is quoted; 3,001 is not, and the page is not cut."""
    card, _ = await intro(page("a" * length), page("From Wikipedia."))
    assert card.intro_source == source


@pytest.mark.anyio
async def test_intro_for_a_very_large_answer_is_unusable() -> None:
    """Working: the answer is over 100,000 bytes, so it is not read; Wikipedia is asked."""
    card, _ = await intro(page("Short.\n" + "x\n" * 60_000), page("From Wikipedia."))
    assert (card.intro_source, card.paragraphs) == ("wikipedia", ["From Wikipedia."])


@pytest.mark.anyio
@pytest.mark.parametrize("case", list(FALLBACKS))
async def test_intro_for_without_a_guide_uses_wikipedia_as_a_fallback(case: str) -> None:
    """Working: Wikivoyage has no usable page about Q597, so Wikipedia's is quoted and labelled
    Fallback.
    Source: tests/recorded/wikipedia/intro-lisbon.json; register, 22 Dec 2026."""
    card, seen = await intro(FALLBACKS[case], httpx.Response(200, json=recorded("wikipedia")))

    lines = [line.strip() for line in extract_of("wikipedia").split("\n") if line.strip()]
    assert (card.state, card.intro_source) == ("filled", "wikipedia")
    assert card.paragraphs == lines[:3]
    (label,) = card.sources
    assert (label.status, label.source) == ("fallback", "Wikipedia, CC BY-SA 4.0")
    assert str(label.source_url) == "https://en.wikipedia.org/wiki/Lisbon"
    assert [r.url.host for r in seen] == [SITES["wikivoyage"], SITES["wikipedia"]]


@pytest.mark.anyio
@pytest.mark.parametrize("case", list(FALLBACKS))
async def test_intro_for_neither_page_is_not_known(case: str) -> None:
    """Working: neither site has a usable page about Q597: the same refusals apply to both.
    Source: decision 0011 rules 1 and 4."""
    card, _ = await intro(missing_page(), FALLBACKS[case])

    assert (card.state, card.missing) == ("not_known", "an introduction to Lisbon")
    assert (card.paragraphs, card.intro_source) == ([], None)
    assert [(s.status, s.source) for s in card.sources] == [
        ("unavailable", "Wikivoyage"),
        ("unavailable", "Wikipedia"),
    ]


FAILURES: dict[str, httpx.Response | Exception] = {
    "timeout": httpx.ReadTimeout("slow"),
    "server error": httpx.Response(503),
    "rate limited": httpx.Response(200, json={"error": {"code": "ratelimited"}}),
    "not JSON": httpx.Response(200, text="oops"),
    "another shape": httpx.Response(200, json={}),
    "no extract": httpx.Response(
        200,
        json={"query": {"pages": [{"title": "Lisbon", "pageprops": {"wikibase_item": "Q597"}}]}},
    ),
}


@pytest.mark.anyio
@pytest.mark.parametrize("case", list(FAILURES))
async def test_intro_for_a_failed_guide_is_unavailable(case: str) -> None:
    """A failed call is not "no guide": Wikipedia is not asked, and the card says Unavailable.

    Working: one call, which fails, so the card has no text.
    Source: decision 0011 rule 4.
    """
    card, seen = await intro(FAILURES[case])

    assert (card.state, card.paragraphs) == ("error", [])
    assert [(s.status, s.source) for s in card.sources] == [("unavailable", "Wikivoyage")]
    assert len(seen) == 1


@pytest.mark.anyio
async def test_intro_for_a_failed_fallback_names_wikipedia() -> None:
    """Working: no guide, then Wikipedia times out: Unavailable, naming Wikipedia.
    Source: decision 0011 rule 4."""
    card, _ = await intro(missing_page(), httpx.ConnectTimeout("slow"))
    assert card.state == "error"
    assert [(s.status, s.source) for s in card.sources] == [("unavailable", "Wikipedia")]


SICILY = LISBON.model_copy(update={"id": "Q4951156", "name": "Sicily", "kind": "island"})
TULUM = LISBON.model_copy(update={"id": "Q277408", "name": "Tulum"})
ALESUND = LISBON.model_copy(update={"id": "Q42900680", "name": "Ålesund"})


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("place", "item"),
    [(TROMSO, "Q26087"), (ALESUND, "Q62266"), (TULUM, "Q725883"), (SICILY, "Q1460")],
    ids=["Tromsø", "Ålesund", "Tulum", "Sicily"],
)
async def test_intro_for_quotes_the_guide_of_the_tables_item(place: TripPlace, item: str) -> None:
    """Working: the place's own item has no guide; the table (app/data/guide_items.json) names the
    guide's item, so the page about that item is quoted, the same one the chat reads."""
    answer = page("Text.", qid=item, title=place.name)
    card, seen = await intro(answer, place=place)

    assert (card.intro_source, card.paragraphs) == ("wikivoyage", ["Text."])
    assert seen[0].url.params["titles"] == place.name


@pytest.mark.anyio
async def test_intro_for_takes_the_places_own_item_before_the_tables() -> None:
    card, _ = await intro(page("Text.", qid=TROMSO.id, title="Tromsø"), place=TROMSO)
    assert card.intro_source == "wikivoyage"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "place",
    [TROMSO, SICILY.model_copy(update={"id": "Q1"})],
    ids=["a third item's page", "a namesake not in the table"],
)
async def test_intro_for_still_checks_which_item_the_page_is_about(place: TripPlace) -> None:
    """Working: neither Q999 for Tromsø, nor Sicily's guide item Q1460 for a Sicily that is not in
    the table, is a match, so Wikipedia is asked."""
    item = "Q999" if place is TROMSO else "Q1460"
    card, seen = await intro(page("Text.", qid=item), missing_page(), place=place)

    assert card.state == "not_known"
    assert len(seen) == 2


@pytest.mark.anyio
@pytest.mark.parametrize(
    "hatnote",
    [
        '"TAS" redirects here. For other users, see Tas. For the airport, see Tashkent#By plane.',
        "Not to be confused with Kristiansund in West Norway or Kristianstad in Sweden.",
    ],
    ids=["Tasmania", "Kristiansand"],
)
async def test_intro_for_skips_a_leading_hatnote(hatnote: str) -> None:
    """Working: the first line points to another page, so the three paragraphs start after it.
    Source: the extracts of Tasmania and Kristiansand, 26 Dec 2026 (tests/sources/test_hatnotes.py).
    """
    card, _ = await intro(page(f"{hatnote}\nOne.\nTwo.\nThree.\nFour."))
    assert card.paragraphs == ["One.", "Two.", "Three."]


@pytest.mark.anyio
async def test_intro_for_wikipedia_never_takes_the_tables_item() -> None:
    """Working: Wikivoyage has no page, and Wikipedia's page names Tromsø's guide item (Q26087),
    which is the municipality there, not the city: nothing to quote."""
    card, _ = await intro(missing_page(), page("Text.", qid="Q26087"), place=TROMSO)
    assert card.state == "not_known"


@pytest.mark.anyio
async def test_intro_for_asks_for_the_tables_title_when_it_differs_from_the_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Working: a made-up row whose guide is titled otherwise than the place."""
    row = {TROMSO.id: guide_items.GuideItem("Q26087", "Tromsø region")}
    monkeypatch.setattr(guide_items, "guide_items", lambda: row)
    card, seen = await intro(page("Text.", qid="Q26087", title="Tromsø region"), place=TROMSO)

    assert card.paragraphs == ["Text."]
    assert seen[0].url.params["titles"] == "Tromsø region"


def _record(site: str) -> None:
    api = f"https://{SITES[site]}/w/api.php"
    params = place_intro.request_params("Lisbon")
    answer = httpx.get(
        api,
        params=params,
        headers={"User-Agent": osm_dining.USER_AGENT},
        timeout=place_intro.TIMEOUT_SECONDS,
    )
    answer.raise_for_status()
    payload = answer.json()
    assert payload["query"]["pages"][0]["pageprops"]["wikibase_item"] == "Q597"
    recording: dict[str, Any] = {
        "provider": site,
        "captured_at": date.today().isoformat(),
        "source": api,
        "request": {"method": "GET", "params": params, "user_agent": osm_dining.USER_AGENT},
        "response": payload,
    }
    Recording.model_validate(recording)
    assert find_secrets(recording) == []
    path = RECORDED_DIR / site / "intro-lisbon.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


@pytest.mark.live
@pytest.mark.parametrize("site", list(SITES))
def test_live_intro_rewrites_the_recording(site: str) -> None:
    """Calls the real API once and rewrites its recording.

    Working: none; it records what the service answers.
    Source: https://www.mediawiki.org/wiki/Extension:TextExtracts#API
    """
    _record(site)
