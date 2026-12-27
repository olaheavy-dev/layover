"""Tests for storing guides (app.guides.store), issue #436.

Expected failure before the module exists: `app.guides.store` cannot be imported.
"""

from __future__ import annotations

import asyncio
import threading
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
import structlog
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.guides import store
from app.guides.models import Guide, GuidePassageRow, GuideRetry
from app.guides.split import split
from app.guides.store import ensure_guide
from app.sources.errors import SourceFailed
from tests.facts.places import LISBON, TROMSO
from tests.guides.wiki import Page, Wiki, recorded, recorded_client, sitelinks

pytestmark = pytest.mark.anyio

Sessions = async_sessionmaker[AsyncSession]
OLD = Page("Lisbon", "==Eat==\nOld words.", revid=100, timestamp="2026-10-01T12:00:00Z")
NEW = Page("Lisbon", "==Eat==\nNew words.", revid=200, timestamp="2026-11-30T12:00:00Z")


async def ensure(wiki: Wiki, sessions: Sessions, place: Any = LISBON) -> bool:
    async with wiki.client() as client:
        return await ensure_guide(place, client=client, sessions=sessions)


async def stored(sessions: Sessions) -> list[tuple[str, int, date, str]]:
    """Each stored passage as (place, revision, revised on, text), in page order."""
    query = (
        select(Guide.place_id, Guide.revision, Guide.revised_on, GuidePassageRow.text)
        .join(GuidePassageRow, GuidePassageRow.place_id == Guide.place_id)
        .order_by(Guide.place_id, GuidePassageRow.position)
    )
    async with sessions() as session:
        return [tuple(row) for row in await session.execute(query)]  # type: ignore[misc]


async def age(sessions: Sessions, days: int) -> None:
    fetched = datetime.now(UTC) - timedelta(days=days)
    async with sessions() as session, session.begin():
        await session.execute(update(Guide).values(fetched_at=fetched))


async def test_ensure_guide_stores_the_recorded_guide_once(sessions: Sessions) -> None:
    client, seen = recorded_client()
    async with client:
        assert await ensure_guide(LISBON, client=client, sessions=sessions)
        assert await ensure_guide(LISBON, client=client, sessions=sessions)
    assert len(seen) == 2  # Wikidata and Wikivoyage, the first time only
    page = recorded("wikivoyage", "guide-lisbon")["query"]["pages"][0]
    content = page["revisions"][0]["slots"]["main"]["content"]
    rows = await stored(sessions)
    assert [row[3] for row in rows] == [text for _, _, text in split(content)]
    assert {row[:2] for row in rows} == {("Q597", page["revisions"][0]["revid"])}
    async with sessions() as session:
        first = await session.scalar(select(GuidePassageRow).order_by(GuidePassageRow.position))
    assert first is not None
    assert (first.section, first.heading) == ("Lisbon", "Lisbon")  # the opening text
    assert first.text.startswith("Lisbon (Portuguese: Lisboa) is the capital of Portugal")


async def test_ensure_guide_is_false_for_a_place_with_no_guide(sessions: Sessions) -> None:
    assert not await ensure(Wiki(), sessions)
    assert await stored(sessions) == []


async def test_ensure_guide_is_false_for_a_page_with_nothing_to_quote(sessions: Sessions) -> None:
    assert not await ensure(Wiki({"Q597": Page("Lisbon", "{{pagebanner|A.jpg}}")}), sessions)
    assert await stored(sessions) == []


async def test_one_guide_serves_a_place_listed_under_two_countries(sessions: Sessions) -> None:
    jerusalem = LISBON.model_copy(update={"id": "Q1218", "name": "Jerusalem", "country": "Israel"})
    other = jerusalem.model_copy(update={"country": "Palestine", "country_code": "PS"})
    wiki = Wiki({"Q1218": Page("Jerusalem", "Old city.")})
    assert await ensure(wiki, sessions, jerusalem)
    assert await ensure(wiki, sessions, other)
    assert len(wiki.seen) == 2
    assert [row[3] for row in await stored(sessions)] == ["Old city."]


async def test_two_requests_at_once_store_one_copy(sessions: Sessions) -> None:
    wiki = Wiki({"Q597": Page("Lisbon", "One.\n\nTwo.")}, hold=asyncio.Barrier(2))
    both = await asyncio.gather(ensure(wiki, sessions), ensure(wiki, sessions))
    assert list(both) == [True, True]
    assert len(wiki.seen) == 4  # both fetched before either stored
    assert [row[3] for row in await stored(sessions)] == ["One.", "Two."]
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Guide)) == 1


async def test_a_guide_is_fetched_again_after_30_days(sessions: Sessions) -> None:
    await ensure(Wiki({"Q597": OLD}), sessions)
    await age(sessions, 29)
    wiki = Wiki({"Q597": NEW})
    await ensure(wiki, sessions)
    assert wiki.seen == []
    await age(sessions, 30)
    assert await ensure(wiki, sessions)
    assert await stored(sessions) == [("Q597", 200, date(2026, 11, 30), "New words.")]


@pytest.mark.parametrize(
    "wiki",
    [
        Wiki(failure=httpx.Response(503)),
        Wiki(failure=httpx.ConnectTimeout("slow")),
        Wiki(failure=httpx.Response(200, text="not json")),
        Wiki(),  # the item links to no page any more
        Wiki({"Q597": Page("Lisbon", "", deleted=True)}),
        Wiki({"Q597": Page("Lisbon", "Words.", item="Q999")}),
        Wiki({"Q597": Page("Lisbon", "")}),
        Wiki({"Q597": Page("Lisbon", "{{pagebanner|A.jpg}}")}),
        Wiki({"Q597": Page("Lisbon", "\n\n".join(["One."] * 2001))}),
    ],
    ids=[
        "refused",
        "timeout",
        "unreadable",
        "no link",
        "deleted page",
        "page of another item",
        "empty page",
        "blanked page",
        "too many passages",
    ],
)
async def test_a_failed_refresh_keeps_the_old_copy_with_its_own_date(
    wiki: Wiki, sessions: Sessions
) -> None:
    await ensure(Wiki({"Q597": OLD}), sessions)
    await age(sessions, 31)
    assert await ensure(wiki, sessions)
    assert await stored(sessions) == [("Q597", 100, date(2026, 10, 1), "Old words.")]


async def test_a_failed_first_fetch_stores_nothing(sessions: Sessions) -> None:
    with pytest.raises(SourceFailed):
        await ensure(Wiki(failure=httpx.Response(503)), sessions)
    assert await stored(sessions) == []


async def test_a_guide_is_replaced_in_one_transaction(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    await ensure(Wiki({"Q597": OLD}), sessions)
    await age(sessions, 31)
    # PostgreSQL text cannot hold NUL, so the second passage's insert fails after the delete.
    broken = [("Eat", "Eat", "New words."), ("Eat", "Eat", "\x00")]
    monkeypatch.setattr(store, "split", lambda _: broken)
    assert await ensure(Wiki({"Q597": NEW}), sessions)
    assert await stored(sessions) == [("Q597", 100, date(2026, 10, 1), "Old words.")]


async def test_nothing_from_the_guide_is_logged(sessions: Sessions) -> None:
    await ensure(Wiki({"Q597": OLD}), sessions)
    await age(sessions, 31)
    with structlog.testing.capture_logs() as logs:
        await ensure(Wiki(failure=httpx.Response(503)), sessions)
    assert [set(entry) for entry in logs] == [{"event", "log_level", "source", "error"}]


async def test_the_second_of_two_requests_leaves_the_first_ones_copy(sessions: Sessions) -> None:
    """Another request stores revision 200 while this one is still being answered: revision 100,
    arriving after it, is not put over it."""

    async def other_request() -> None:
        await ensure(Wiki({"Q597": NEW}), sessions)

    assert await ensure(Wiki({"Q597": OLD}, meanwhile=other_request), sessions)
    assert await stored(sessions) == [("Q597", 200, date(2026, 11, 30), "New words.")]


async def later(sessions: Sessions, by: timedelta) -> None:
    """As if `by` had passed since each wait was set."""
    async with sessions() as session, session.begin():
        await session.execute(update(GuideRetry).values(not_before=GuideRetry.not_before - by))


def database_fault(error: Exception) -> Any:
    async def broken(*args: object) -> None:
        raise error

    return broken


FAULT = OperationalError("SELECT", {}, Exception("connection reset"))
# What fails, whether an old copy is held, and the minutes before the next try.
WAITS: list[tuple[str, httpx.Response | Exception, bool, int]] = [
    ("timeout", httpx.ReadTimeout("slow"), False, 5),
    ("connection error", httpx.ConnectError("refused"), False, 5),
    ("database fault", FAULT, False, 5),
    ("no free connection", PoolTimeout(), False, 5),
    ("429", httpx.Response(429), False, 60),
    ("503", httpx.Response(503), False, 60),
    ("timeout, old copy", httpx.ReadTimeout("slow"), True, 60),
    ("database fault, old copy", FAULT, True, 60),
    ("429, old copy", httpx.Response(429), True, 60),
]


@pytest.mark.parametrize(
    ("failure", "held", "minutes"), [w[1:] for w in WAITS], ids=[w[0] for w in WAITS]
)
async def test_how_long_a_failed_try_waits_before_the_next(
    failure: httpx.Response | Exception,
    held: bool,
    minutes: int,
    sessions: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if held:
        await ensure(Wiki({"Q597": OLD}), sessions)
        await age(sessions, 31)
    with monkeypatch.context() as broken:
        if isinstance(failure, (OperationalError, PoolTimeout)):
            broken.setattr(store, "_replace", database_fault(failure))
            failing = Wiki({"Q597": NEW})
        else:
            failing = Wiki(failure=failure)
        if held:
            assert await ensure(failing, sessions)
        else:
            with pytest.raises(SourceFailed):
                await ensure(failing, sessions)

    wiki = Wiki({"Q597": NEW})

    async def try_again() -> None:
        if held:
            assert await ensure(wiki, sessions)
        else:
            with pytest.raises(SourceFailed):
                await ensure(wiki, sessions)

    await later(sessions, timedelta(minutes=minutes - 1))
    await try_again()
    assert wiki.seen == []
    await later(sessions, timedelta(minutes=2))
    assert await ensure(wiki, sessions)
    assert await stored(sessions) == [("Q597", 200, date(2026, 11, 30), "New words.")]


async def test_a_place_with_no_guide_is_not_asked_about_again_for_a_day(
    sessions: Sessions,
) -> None:
    assert not await ensure(Wiki(), sessions)
    wiki = Wiki({"Q597": NEW})
    await later(sessions, timedelta(hours=23))
    assert not await ensure(wiki, sessions)
    assert wiki.seen == []
    await later(sessions, timedelta(hours=2))
    assert await ensure(wiki, sessions)


@pytest.mark.parametrize("step", ["_replace", "_note"])
async def test_a_database_error_while_refreshing_keeps_the_old_copy(
    step: str, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    await ensure(Wiki({"Q597": OLD}), sessions)
    await age(sessions, 31)

    async def broken(*args: object) -> None:
        raise OperationalError("SELECT", {}, Exception("disk full"))

    monkeypatch.setattr(store, step, broken)
    wiki = Wiki({"Q597": NEW}) if step == "_replace" else Wiki(failure=httpx.Response(503))
    with structlog.testing.capture_logs() as logs:
        assert await ensure(wiki, sessions)
    assert await stored(sessions) == [("Q597", 100, date(2026, 10, 1), "Old words.")]
    assert logs[-1] == {
        "event": "guide_not_stored",
        "log_level": "error",
        "source": "Wikivoyage",
        "error": "OperationalError",
    }


async def test_a_database_error_with_no_old_copy_is_a_failed_source(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store, "split", lambda _: [("Eat", "Eat", "\x00")])
    with pytest.raises(SourceFailed):
        await ensure(Wiki({"Q597": NEW}), sessions)
    assert await stored(sessions) == []


async def test_a_programming_error_is_not_hidden(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*args: object) -> None:
        raise ProgrammingError("SELECT", {}, Exception("no such column"))

    monkeypatch.setattr(store, "_replace", broken)
    with pytest.raises(ProgrammingError):
        await ensure(Wiki({"Q597": NEW}), sessions)


async def test_a_long_page_is_split_off_the_event_loop(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    threads: list[int] = []

    def watched(wikitext: str) -> list[tuple[str, str, str]]:
        threads.append(threading.get_ident())
        return split(wikitext)

    monkeypatch.setattr(store, "split", watched)
    await ensure(Wiki({"Q597": NEW}), sessions)
    assert threads
    assert threading.get_ident() not in threads


@pytest.mark.parametrize("status", [429, 503])
async def test_a_failed_call_for_the_tables_item_is_not_stored_as_no_guide(
    sessions: Sessions, status: int
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.params["ids"] == TROMSO.id:
            return httpx.Response(200, json=sitelinks(TROMSO.id, None))
        return httpx.Response(status)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(SourceFailed):
            await ensure_guide(TROMSO, client=client, sessions=sessions)
    async with sessions() as session:
        noted = await session.get(GuideRetry, TROMSO.id)
    assert noted is not None
    assert noted.failed
