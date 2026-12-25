"""Entry and safety questions (#435; INTENT-08): the official page's link and date, and its
sections quoted, with one fixed line of Layover's own. No model writes any of it.

The pages are the recordings in tests/recorded/govuk/ (captured 25 Dec 2026).
"""

from __future__ import annotations

from datetime import date

import pytest

from app.agents import advice
from app.agents.place_steps import Reply
from app.agents.research import asks_advice
from app.contract.place import TripPlace
from app.contract.widgets.advice_card import AdviceCard
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.contract.widgets.passages import Passages
from app.tools.place_match import about_place, places
from tests.advice_pages import Pages

pytestmark = pytest.mark.anyio


def listed(name: str, country: str) -> TripPlace:
    return about_place(next(p for p in places() if p.name == name and p.country == country))


LISBON = listed("Lisbon", "Portugal")


def shown(reply: Reply) -> Passages:
    (found,) = [w for w in reply.widgets if isinstance(w, Passages)]
    return found


@pytest.mark.parametrize(
    ("question", "sections"),
    [
        ("Do I need a visa for Portugal?", ("entry",)),
        ("How long can I stay in Morocco?", ("entry",)),
        ("Do I need any injections for Kenya?", ("health",)),
        ("Can I drink the tap water?", ("health",)),
        ("Is Lisbon safe?", ("warnings", "safety", "regional")),
        ("Are there pickpockets in Rome?", ("warnings", "safety", "regional")),
        ("Where is the British embassy?", ("help",)),
        ("Is there any travel advice for Peru?", ("warnings",)),
        ("Can I take my medication?", ("health",)),
        ("What should I know?", ("warnings",)),
    ],
)
def test_the_question_chooses_the_sections(question: str, sections: tuple[str, ...]) -> None:
    assert advice.sections_for(question) == sections


async def test_an_entry_question_quotes_the_entry_section() -> None:
    """INTENT-08. The date is the public page's "Updated: 18 December 2026"."""
    pages = Pages()

    reply = await advice.answer(
        "Do I need a visa for Portugal?", listed("Portugal", "Portugal"), read=pages
    )

    assert reply.text == "Here is GOV.UK's travel advice for Portugal, quoted word for word."
    card, quoted = reply.widgets
    assert isinstance(card, AdviceCard)
    assert (card.state, card.updated_on) == ("filled", date(2026, 12, 18))
    assert str(card.fcdo_url) == "https://www.gov.uk/foreign-travel-advice/portugal"
    assert isinstance(quoted, Passages)
    assert {p.group for p in quoted.passages} == {"Entry requirements"}
    assert {p.updated_on for p in quoted.passages} == {date(2026, 12, 18)}
    assert {p.licence for p in quoted.passages} == {"Open Government Licence v3.0"}
    assert all(
        str(p.url).startswith(
            "https://www.gov.uk/foreign-travel-advice/portugal/entry-requirements"
        )
        for p in quoted.passages
    )
    assert [p.heading for p in quoted.passages if p.open] == ["Visa requirements"]
    assert pages.asked == ["portugal"]  # one read gives the card and the passages


async def test_a_safety_question_quotes_and_never_says_yes_or_no() -> None:
    reply = await advice.answer("Is Lisbon safe?", LISBON, read=Pages())

    assert reply.text == "Here is GOV.UK's travel advice for Portugal, quoted word for word."
    assert "safe" not in reply.text.casefold()
    groups = [p.group for p in shown(reply).passages]
    assert list(dict.fromkeys(groups)) == ["Warnings and insurance", "Safety and security"]


async def test_every_warning_against_travel_shows_without_a_tap() -> None:
    """India's page advises against travel to parts of the country, and has regional risks."""
    reply = await advice.answer("Is Delhi safe?", listed("New Delhi", "India"), read=Pages())

    quoted = shown(reply).passages
    assert "Regional risks" in {p.group for p in quoted}
    against = [
        p for p in quoted if p.group == "Warnings and insurance" and "advises against" in p.text
    ]
    assert against
    assert all(p.open for p in against)
    assert not all(p.open for p in quoted)


async def test_the_heading_the_question_is_about_is_open() -> None:
    reply = await advice.answer("Are there pickpockets in Lisbon?", LISBON, read=Pages())

    opened = [p.heading for p in shown(reply).passages if p.open]
    assert "Crime" in opened


async def test_a_page_that_cannot_be_read_still_gives_its_link() -> None:
    reply = await advice.answer("Is Madrid safe?", listed("Madrid", "Spain"), read=Pages())

    assert reply.text == (
        "Layover couldn't read GOV.UK's travel advice for Spain just now. The link is below."
    )
    (card,) = reply.widgets
    assert isinstance(card, AdviceCard)
    assert (card.state, card.updated_on) == ("error", None)
    assert str(card.fcdo_url) == "https://www.gov.uk/foreign-travel-advice/spain"


async def test_a_place_with_no_page_says_so_with_the_general_link() -> None:
    pages = Pages()

    reply = await advice.answer("Do I need a visa?", listed("Jersey", "Jersey"), read=pages)

    assert reply.text == (
        "Layover has no GOV.UK travel advice page for Jersey. "
        "The link below is to GOV.UK's advice for other countries."
    )
    (card,) = reply.widgets
    assert isinstance(card, AdviceCard)
    assert (card.state, str(card.fcdo_url)) == ("not_known", TRAVEL_ADVICE)
    assert pages.asked == []


async def test_a_uk_place_has_no_card() -> None:
    pages = Pages()

    reply = await advice.answer("Is York safe?", listed("York", "United Kingdom"), read=pages)

    assert reply.text == (
        "GOV.UK's foreign travel advice does not cover the UK, so Layover has none for York."
    )
    (widget,) = reply.widgets
    assert isinstance(widget, NotKnown)
    assert widget.about is not None
    assert pages.asked == []


@pytest.mark.parametrize(
    "text",
    [advice.ADVICE_TEXT, advice.UNREAD_TEXT, advice.NO_PAGE_TEXT, advice.UK_TEXT],
)
def test_no_fixed_line_calls_a_place_safe(text: str) -> None:
    assert "safe" not in text.casefold()


def test_an_advice_question_is_still_caught_by_code() -> None:
    assert asks_advice("Is Lisbon safe?")
