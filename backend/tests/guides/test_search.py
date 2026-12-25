"""Tests for searching stored guides by text (app.guides.search), issue #436.

Expected failure before the module exists: `app.guides.search` cannot be imported.

PostgreSQL text search: https://www.postgresql.org/docs/current/textsearch-controls.html
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contract.widgets.passages import Passages
from app.guides import search
from app.guides.models import Guide
from app.guides.search import search_guides, search_text
from app.guides.store import ensure_guide
from tests.facts.places import LISBON, ROME
from tests.guides.wiki import Page, Wiki, recorded_client

pytestmark = pytest.mark.anyio

Sessions = async_sessionmaker[AsyncSession]
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
LISBON_PAGE = Page(
    "Lisbon",
    "Lisbon sits on hills.\n\n==Eat==\nGrilled sardines are the local food.\n\n"
    "Bakeries sell custard tarts.\n\n==Get around==\nTrams climb the hills. Food is not sold on "
    "trams.\n\nThe night streets are safe.\n\n==Stay safe==\nWatch for pickpockets on tram 28.",
    revid=5463699,
    timestamp="2026-11-02T23:30:00Z",
)
ROME_PAGE = Page("Rome", "==Eat==\nRoman food is carbonara and sardines.", revid=7)


async def store(sessions: Sessions) -> None:
    wiki = Wiki({"Q597": LISBON_PAGE, "Q220": ROME_PAGE})
    async with wiki.client() as client:
        for place in (LISBON, ROME):
            await ensure_guide(place, client=client, sessions=sessions)


async def found(sessions: Sessions, question: str, place_id: str = "Q597") -> list[str]:
    return [p.text for p in await search_text(place_id, question, sessions=sessions)]


async def test_a_passage_carries_the_revision_it_was_read_from(sessions: Sessions) -> None:
    await store(sessions)
    [passage] = await search_text("Q597", "custard tarts", sessions=sessions)
    assert (passage.place_id, passage.section, passage.heading) == ("Q597", "Eat", "Eat")
    assert passage.text == "Bakeries sell custard tarts."
    assert passage.url == "https://en.wikivoyage.org/w/index.php?title=Lisbon&oldid=5463699"
    assert (passage.revision, passage.revised_on) == (5463699, date(2026, 11, 2))


async def test_one_place_never_returns_anothers_passages(sessions: Sessions) -> None:
    await store(sessions)
    for question in ("sardines", "carbonara", "Roman food", "Rome"):
        assert not any("Roman" in text for text in await found(sessions, question))
    assert await found(sessions, "carbonara") == []
    assert await found(sessions, "sardines", "Q220") == ["Roman food is carbonara and sardines."]
    assert await found(sessions, "sardines", "Q1") == []


async def test_a_question_need_not_match_every_word(sessions: Sessions) -> None:
    """The passage with the most of the question's words comes first: "sardines" and "food" are
    both in the first Eat passage, and only one of them in the others that match."""
    await store(sessions)
    texts = await found(sessions, "Where can I find grilled sardines and other food tonight?")
    assert texts[0] == "Grilled sardines are the local food."
    assert "Bakeries sell custard tarts." not in texts


async def test_a_heading_is_searched_too(sessions: Sessions) -> None:
    await store(sessions)
    assert "Bakeries sell custard tarts." in await found(sessions, "eating")


@pytest.mark.parametrize(
    "question",
    [
        '"grilled sardines"',
        '"unclosed',
        "sardines & | ! food",
        "food:* <-> sardines",
        "-food",
        "a or b",
        "'); DROP TABLE guides; --",
        "\x00 food \ud800",
        "the and of",
        "",
        "   ",
        "food " * 100_000,
        "x" * 100_000,
    ],
)
async def test_no_question_breaks_the_search(question: str, sessions: Sessions) -> None:
    await store(sessions)
    assert isinstance(await found(sessions, question), list)


async def test_a_question_with_nothing_to_match_finds_nothing(sessions: Sessions) -> None:
    await store(sessions)
    for question in ("the and of", "", "?! -", "skiing"):
        assert await found(sessions, question) == []


async def ensure_one(sessions: Sessions, text: str) -> None:
    async with Wiki({"Q597": Page("Lisbon", text)}).client() as client:
        await ensure_guide(LISBON, client=client, sessions=sessions)


async def guides(sessions: Sessions, question: str, wiki: Wiki | None = None) -> Passages:
    async with (wiki or Wiki({"Q597": LISBON_PAGE})).client() as client:
        return await search_guides(LISBON, question, client=client, sessions=sessions)


async def test_search_guides_quotes_with_credit_licence_link_and_date(sessions: Sessions) -> None:
    card = await guides(sessions, "custard tarts")
    assert (card.state, card.place, card.kind) == ("filled", "Lisbon", "passages")
    assert card.about is not None
    assert (card.about.id, card.about.country) == ("Q597", "Portugal")
    [passage] = card.passages
    url = "https://en.wikivoyage.org/w/index.php?title=Lisbon&oldid=5463699"
    assert passage.text == "Bakeries sell custard tarts."
    assert (passage.heading, passage.source_name) == ("Eat", "Wikivoyage")
    assert (passage.licence, str(passage.licence_url)) == ("CC BY-SA 4.0", LICENCE_URL)
    assert (str(passage.url), passage.updated_on) == (url, date(2026, 11, 2))
    [label] = card.sources
    assert (label.status, label.source) == ("live", "Wikivoyage, CC BY-SA 4.0")
    assert str(label.source_url) == url


async def test_search_guides_labels_a_stored_guide_cached(sessions: Sessions) -> None:
    await store(sessions)
    fetched = datetime.now(UTC) - timedelta(days=2)
    async with sessions() as session, session.begin():
        await session.execute(update(Guide).values(fetched_at=fetched))
    card = await guides(sessions, "custard tarts")
    [label] = card.sources
    assert (label.status, label.captured_at) == ("cached", fetched)


async def test_search_guides_gives_at_most_three(sessions: Sessions) -> None:
    text = "\n\n".join(f"Beach number {n}." for n in range(5))
    card = await guides(sessions, "beach", Wiki({"Q597": Page("Lisbon", text)}))
    assert len(card.passages) == 3


@pytest.mark.parametrize("word", ["safe", "Safer", "safest", "SAFELY", "unsafe"])
async def test_search_guides_never_quotes_words_that_say_safe(
    word: str, sessions: Sessions
) -> None:
    text = f"The {word} beach.\n\nThe safety flag on the beach."
    card = await guides(sessions, "beach", Wiki({"Q597": Page("Lisbon", text)}))
    assert [p.text for p in card.passages] == ["The safety flag on the beach."]
    assert await found(sessions, "beach") != [
        "The safety flag on the beach."
    ]  # the store keeps both


async def test_search_guides_quotes_a_passage_under_a_stay_safe_heading(
    sessions: Sessions,
) -> None:
    """Only the passage's own words are checked (owner, 25 Dec 2026)."""
    await store(sessions)
    card = await guides(sessions, "pickpockets")
    [passage] = card.passages
    assert (passage.heading, passage.text) == ("Stay safe", "Watch for pickpockets on tram 28.")


async def test_search_guides_reads_past_the_passages_it_cannot_quote(sessions: Sessions) -> None:
    """Working: 60 passages that match best say "safe"; one weaker one does not."""
    text = "\n\n".join([f"Beach beach safe {n}." for n in range(60)] + ["A quiet beach."])
    card = await guides(sessions, "beach", Wiki({"Q597": Page("Lisbon", text)}))
    assert [p.text for p in card.passages] == ["A quiet beach."]


async def test_search_guides_is_unavailable_on_a_database_error(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*args: object, **kwargs: object) -> None:
        raise OperationalError("SELECT", {}, Exception("gone away"))

    monkeypatch.setattr(search, "search_text", broken)
    card = await guides(sessions, "custard")
    assert (card.state, card.passages) == ("error", [])


async def test_the_whole_question_comes_before_a_better_ranked_part(sessions: Sessions) -> None:
    text = "Sardines, sardines, sardines and sardines.\n\nSardines are best grilled."
    await ensure_one(sessions, text)
    assert (await found(sessions, "grilled sardines"))[0] == "Sardines are best grilled."


async def test_a_better_ranked_passage_comes_first_wherever_it_is(sessions: Sessions) -> None:
    text = "One beach by a long road far from town.\n\nBeach, beach and beach."
    await ensure_one(sessions, text)
    assert await found(sessions, "beach surfing") == [
        "Beach, beach and beach.",
        "One beach by a long road far from town.",
    ]


async def test_the_places_name_is_left_out_of_the_question(sessions: Sessions) -> None:
    text = "Lisbon, Lisbon and Lisbon.\n\nThe food is good."
    card = await guides(
        sessions, "What's Lisbon like for food?", Wiki({"Q597": Page("Lisbon", text)})
    )
    assert [p.text for p in card.passages] == ["The food is good."]


@pytest.mark.parametrize("question", ["Lisbon", "What about Lisbon?"])
async def test_the_places_name_is_kept_when_nothing_else_is_asked(
    question: str, sessions: Sessions
) -> None:
    card = await guides(sessions, question, Wiki({"Q597": Page("Lisbon", "Lisbon is old.")}))
    assert [p.text for p in card.passages] == ["Lisbon is old."]


async def test_a_question_about_the_recorded_guide_quotes_the_page(sessions: Sessions) -> None:
    """Copied by hand from the recording's page text, markup removed by hand, not taken from
    split(). Source: tests/recorded/wikivoyage/guide-lisbon.json."""
    client, _ = recorded_client()
    async with client:
        card = await search_guides(LISBON, "pastéis de nata", client=client, sessions=sessions)
        taxi = await search_guides(LISBON, "taxi driver", client=client, sessions=sessions)
    assert card.passages[0].text == "Try the magnificent pastéis de nata at any pastry shop."
    assert taxi.passages[0].text == (
        "Never ask a taxi driver about which restaurant you should go to \u2013 they will take you "
        "to an expensive tourist-oriented restaurant, where they will receive a commission."
    )
    every = [p.text for p in await search_text("Q597", "Lisbon tram card", 200, sessions=sessions)]
    for copied in (
        "While numbering may suggest otherwise, Lisbon retains only six of the 28 tram lines it "
        "became famous for.",
        "The Navegante card can be charged in two different modes.",
        'The "Remodelado" tram cars, built in the 1930s and extensively modernised in the 90s, '
        "are used on all lines. The modern low-floor trams are only used on line 15.",
    ):
        assert copied in every


async def test_whats_lisbon_like_for_food(sessions: Sessions) -> None:
    client, _ = recorded_client()
    async with client:
        card = await search_guides(
            LISBON, "What's Lisbon like for food?", client=client, sessions=sessions
        )
    assert card.state == "filled"
    for passage in card.passages:
        assert re.search(r"(?i)\b(food|foods|like|likes|liked)\b", passage.heading + passage.text)


async def test_search_guides_is_empty_when_nothing_is_found(sessions: Sessions) -> None:
    card = await guides(sessions, "skiing")
    assert (card.state, card.passages, card.missing) == ("empty", [], None)
    assert [s.source for s in card.sources] == ["Wikivoyage, CC BY-SA 4.0"]


async def test_search_guides_says_when_there_is_no_guide(sessions: Sessions) -> None:
    card = await guides(sessions, "food", Wiki())
    assert (card.state, card.missing) == ("not_known", "a travel guide to Lisbon")
    assert [s.status for s in card.sources] == ["unavailable"]


async def test_search_guides_is_unavailable_when_wikivoyage_cannot_be_read(
    sessions: Sessions,
) -> None:
    card = await guides(sessions, "food", Wiki(failure=httpx.Response(503)))
    assert (card.state, card.passages) == ("error", [])
    assert [s.status for s in card.sources] == ["unavailable"]


async def test_the_question_never_leaves_layover(sessions: Sessions) -> None:
    wiki = Wiki({"Q597": LISBON_PAGE})
    await guides(sessions, "marzipan for my mother", wiki)
    sent = " ".join(str(r.url) for r in wiki.seen)
    assert wiki.seen
    assert "marzipan" not in sent
    assert "mother" not in sent


async def test_a_nested_line_is_found_like_any_other(sessions: Sessions) -> None:
    """The indent is spaces only, which text search takes no account of."""
    page = Page("Lisbon", "==Eat==\n* Avoid:\n** Tourist menus\n* Good bakeries", revid=1)
    async with Wiki({"Q597": page}).client() as client:
        await ensure_guide(LISBON, client=client, sessions=sessions)

    assert await found(sessions, "tourist menus") == [
        "• Avoid:\n  • Tourist menus\n• Good bakeries"
    ]
