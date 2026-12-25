"""The trip panel's official travel advice card (#435)."""

from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest

from app.contract.widgets.advice_card import AdviceCard
from app.facts import FactContext, registry
from app.facts.kinds import advice
from app.sources.fcdo_pages import advice_page
from app.trips.stored_widgets import read_stored_widget
from tests.facts.places import LISBON, LONDON
from tests.recorded_check import load_recording

pytestmark = pytest.mark.anyio


def context(client: httpx.AsyncClient, place: object = LISBON) -> FactContext:
    return FactContext(
        place=place,  # type: ignore[arg-type]
        when=None,
        client=client,
        cache=None,  # type: ignore[arg-type]  # advice reads no cache
        today=date(2026, 12, 22),
    )


async def test_the_card_is_read_from_the_places_page() -> None:
    """The date is the public page's "Updated: 18 December 2026"."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, json=load_recording("govuk", "portugal").response)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        card = await advice.SOURCE.fetch(context(client))

    assert isinstance(card, AdviceCard)
    assert (card.state, card.updated_on) == ("filled", date(2026, 12, 18))
    assert seen == ["/api/content/foreign-travel-advice/portugal"]


def test_the_page_is_part_of_what_is_asked_so_a_new_match_is_read_again() -> None:
    page = advice_page(LISBON)
    assert page is not None
    assert advice.SOURCE.params(context(None)) == "portugal warnings"  # type: ignore[arg-type]
    assert advice.SOURCE.params(context(None, LONDON)) == ""  # type: ignore[arg-type]


def test_advice_is_kept_for_a_day_and_is_the_last_card() -> None:
    assert advice.SOURCE.max_age == timedelta(days=1)
    assert registry.SOURCES[-1] is advice.SOURCE


def test_a_card_saved_without_its_warnings_no_longer_reads() -> None:
    """So it is left out and fetched again (`load_facts`), never shown as having none."""
    old = {
        "kind": "advice_card",
        "state": "filled",
        "place": "Portugal",
        "fcdo_url": "https://www.gov.uk/foreign-travel-advice/portugal",
        "updated_on": "2026-12-18",
        "sources": [{"status": "unavailable", "source": "FCDO, gov.uk"}],
    }

    assert read_stored_widget(old).kind == "unloadable"
    assert read_stored_widget({**old, "warnings": []}).kind == "advice_card"
