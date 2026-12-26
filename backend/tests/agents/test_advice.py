"""Entry and safety questions (#435; INTENT-08): the official page's link and date, and its
sections quoted, with one fixed line of Layover's own. No model writes any of it.

The pages are the recordings in tests/recorded/govuk/ (captured 25 Dec 2026).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from app.agents import advice
from app.agents.place_steps import Reply
from app.agents.research import asks_advice
from app.contract.place import TripPlace
from app.contract.widgets.advice_card import AdviceCard
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.contract.widgets.passages import Passages
from app.sources import fcdo
from app.tools.place_match import about_place, places
from tests.advice_pages import Pages

pytestmark = pytest.mark.anyio


def listed(name: str, country: str) -> TripPlace:
    return about_place(next(p for p in places() if p.name == name and p.country == country))


LISBON = listed("Lisbon", "Portugal")


# The owner's wording (25 Dec 2026).
PART = (
    "Here is what GOV.UK's {name} travel advice says about this, quoted word for word. "
    "The full page is linked below."
)
WHOLE = (
    "Here is what GOV.UK's {name} travel advice says, quoted word for word. "
    "The full page is linked below."
)


def opened(reply: Reply) -> list[str]:
    return [p.heading for p in shown(reply).passages if p.open]


async def about(question: str, name: str, country: str | None = None) -> Reply:
    return await advice.answer(question, listed(name, country or name), read=Pages())


@pytest.mark.parametrize(
    "question",
    [
        "Do I need a visa for Afghanistan?",
        "Do I need any vaccines?",
        "Where is the British embassy?",
        "What should I know?",
    ],
)
async def test_a_warning_against_travel_comes_first_whatever_was_asked(question: str) -> None:
    reply = await about(question, "Afghanistan")

    quoted = shown(reply).passages
    against = [
        b
        for b in (await Pages()("afghanistan")).blocks
        if b.section == "warnings" and "advises against" in f"{b.heading} {b.text}"
    ]
    assert against
    first = quoted[: len(against)]
    assert [p.text for p in first] == [b.text for b in against]
    assert all(p.open for p in first)
    assert len({p.text for p in quoted}) == len(quoted)  # none quoted twice


async def test_the_asked_part_follows_the_warning() -> None:
    reply = await about("Do I need a visa for Afghanistan?", "Afghanistan")

    groups = [p.group for p in shown(reply).passages]
    assert list(dict.fromkeys(groups)) == ["Warnings and insurance", "Entry requirements"]


async def test_no_section_fits_so_every_section_is_offered_closed() -> None:
    reply = await about("What should I know?", "Portugal")

    assert reply.text == WHOLE.format(name="Portugal")
    assert {p.group for p in shown(reply).passages} == {
        b.group for b in (await Pages()("portugal")).blocks
    }
    assert opened(reply) == []


async def test_an_asked_part_the_page_lacks_offers_every_section() -> None:
    async def read(slug: str) -> fcdo.Page:
        page = await Pages()(slug)
        return replace(page, blocks=tuple(b for b in page.blocks if b.section != "help"))

    reply = await advice.answer("Where is the British embassy?", LISBON, read=read)

    assert reply.text == WHOLE.format(name="Portugal")
    assert len(shown(reply).passages) > 10


@pytest.mark.parametrize(
    ("question", "heading"),
    [
        ("Is Portugal OK for gay couples?", "Laws and cultural differences"),
        ("Is Portugal ok for women?", "Laws and cultural differences"),
        ("Can I drive on my UK licence?", "Transport risks"),
        ("Are there protests in Lisbon?", "Political Situation"),
        ("Are there earthquakes?", "Extreme weather and natural disasters"),
        ("Is cannabis legal?", "Laws and cultural differences"),
        ("I was robbed", "Crime"),
        ("I was robbed", "Emergency services in Portugal"),
        ("Where is the British embassy?", "Contacting FCDO"),
        ("Customs rules: can I bring food?", "Customs rules"),
        ("What do I need to enter?", "Entry requirements"),
        ("Can I enter with a criminal record?", "Entry requirements"),
    ],
)
async def test_the_question_opens_its_heading(question: str, heading: str) -> None:
    assert heading in opened(await about(question, "Portugal"))


@pytest.mark.parametrize(
    "question",
    [
        "Is public transport safe?",
        "Are taxis safe?",
        "Is the bus safe?",
        "Are the trains safe?",
    ],
)
async def test_getting_about_opens_the_transport_heading_not_the_laws(question: str) -> None:
    """ "transport" starts with "trans"."""
    headings = opened(await about(question, "Portugal"))

    assert "Transport risks" in headings
    assert "Laws and cultural differences" not in headings


@pytest.mark.parametrize(
    "question",
    [
        "Is the airport transfer safe?",  # trans
        "Is it safe to do it all the same day?",  # same
        "Is the vaporetto safe?",  # vap
        "Is it safe to lose a day to roadworks?",  # law is not in it; road is not a word of it
    ],
)
async def test_part_of_a_word_opens_no_laws_heading(question: str) -> None:
    assert "Laws and cultural differences" not in opened(await about(question, "Portugal"))


async def test_entertainment_is_no_entry_question() -> None:
    assert advice.sections_for("Is the entertainment safe?") == ("warnings", "safety", "regional")


async def test_a_consultant_is_not_the_consulate() -> None:
    assert "help" not in advice.sections_for("Is it safe to see a consultant?")


@pytest.mark.parametrize(
    "question",
    ["How long am I allowed to stay?", "How long are we allowed to stay there?"],
)
async def test_how_long_i_am_allowed_to_stay_opens_the_visa_rules(question: str) -> None:
    assert advice.sections_for(question) == ("entry",)

    headings = opened(await about(question, "Portugal"))

    assert "Visa requirements" in headings
    assert "Laws and cultural differences" not in headings


async def test_a_uk_place_saved_under_another_country_gets_no_page() -> None:
    york = listed("York", "United Kingdom").model_copy(
        update={"country": "France", "country_code": "FR"}
    )
    pages = Pages()

    reply = await advice.answer("Is it safe?", york, read=pages)

    assert reply.text == advice.UK_TEXT.format(name="York")
    assert pages.asked == []


async def test_a_criminal_record_is_an_entry_question_not_a_crime() -> None:
    reply = await about("Can I enter with a criminal record?", "Portugal")

    assert "Crime" not in [p.heading for p in shown(reply).passages]


async def test_a_safety_question_opens_every_warning_that_is_not_standard() -> None:
    reply = await about("Is Dubai safe?", "Dubai", "United Arab Emirates")

    assert "Regional tensions" in opened(reply)
    assert "Before you travel" not in opened(reply)


async def test_a_page_opening_with_an_introduction_opens_an_answer_too() -> None:
    """India's safety part opens with an introduction headed like the part."""
    reply = await about("Is Delhi safe?", "New Delhi", "India")

    safety = [p for p in shown(reply).passages if p.group == "Safety and security" and p.open]
    assert safety
    assert "Safety and security" not in [p.heading for p in safety]


async def test_a_new_part_is_offered_closed() -> None:
    reply = await about("Do I need a visa?", "Saudi Arabia")

    added = [p for p in shown(reply).passages if p.group == "Pilgrimage"]
    assert added
    assert not any(p.open for p in added)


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
        ("Is there any travel advice for Peru?", ()),
        ("Can I take my medication?", ("health",)),
        ("What should I know?", ()),
        ("Is Uganda OK for gay couples?", ("warnings", "safety", "regional")),
        ("Is Iran ok for women?", ("warnings", "safety", "regional")),
        ("Can I drive on my UK licence?", ("warnings", "safety", "regional")),
        ("Are there protests in Lisbon?", ("warnings", "safety", "regional")),
        ("Is there a war?", ("warnings", "safety", "regional")),
        ("Is cannabis legal?", ("warnings", "safety", "regional")),
        ("Are there earthquakes?", ("warnings", "safety", "regional")),
        ("I was robbed", ("warnings", "safety", "regional", "help")),
        ("What do I need to enter?", ("entry",)),
        ("Customs rules: can I bring food?", ("entry",)),
        ("Can I enter with a criminal record?", ("entry",)),
        ("I have a criminal record", ("entry",)),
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

    assert reply.text == PART.format(name="Portugal")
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

    assert reply.text == PART.format(name="Portugal")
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
    [
        advice.ADVICE_TEXT,
        advice.WHOLE_TEXT,
        advice.UNREAD_TEXT,
        advice.NO_PAGE_TEXT,
        advice.UK_TEXT,
    ],
)
def test_no_fixed_line_calls_a_place_safe(text: str) -> None:
    assert "safe" not in text.casefold()


def test_an_advice_question_is_still_caught_by_code() -> None:
    assert asks_advice("Is Lisbon safe?")


# The words the step 3 gate found in the advice list but not here: each example question now
# finds a part of the page, and on the recorded pages the right heading of it.
_HEALTH_RISKS = ("health", "Vaccine recommendations and health risks")
_EXAMPLES: list[tuple[str, tuple[str, str] | None]] = [
    # question, (section, heading opened on the Portugal page); None: no part, the whole page
    ("Do I need a GHIC for Spain?", ("health", "Healthcare in Portugal")),
    ("Is Spain in Schengen?", ("entry", "New Schengen entry requirements")),
    ("Can I overstay in Turkey?", ("entry", "Visa requirements")),
    ("Do I need a work permit for Spain?", ("entry", "Visa requirements")),
    ("Do I need travel insurance for Turkey?", ("warnings", "Before you travel")),
    ("Does travel insurance matter there?", ("warnings", "Before you travel")),
    ("Will the border be closed?", ("entry", "Entry requirements")),
    (
        "Will I get altitude sickness in Cusco?",
        _HEALTH_RISKS,
    ),
    ("Is there dengue in Bali?", _HEALTH_RISKS),
    ("Is zika in Brazil?", _HEALTH_RISKS),
    (
        "Is there a disease outbreak in Bali?",
        _HEALTH_RISKS,
    ),
    ("Are there mosquitoes in Goa?", _HEALTH_RISKS),
    ("Do I need shots for Kenya?", _HEALTH_RISKS),
    ("Which pharmacies are in Rome?", ("health", "Healthcare in Portugal")),
    ("Can I bring my medicines to Dubai?", ("health", "Medication")),
    ("Are there gangs in Naples?", ("safety", "Crime")),
    ("Are there thieves in Rome?", ("safety", "Crime")),
    ("Will the police hassle us in Marrakech?", ("safety", "Crime")),
    ("Are there attacks in Paris?", ("safety", "Terrorism")),
    ("What is the drinking age in the USA?", ("safety", "Laws and cultural differences")),
]


@pytest.mark.parametrize(("question", "found"), _EXAMPLES)
async def test_an_advice_question_finds_its_part_of_the_page(
    question: str, found: tuple[str, str] | None
) -> None:
    assert asks_advice(question)  # each one reaches this code
    if found is None:
        assert advice.sections_for(question) == ()
        return
    section, heading = found
    assert section in advice.sections_for(question)
    assert heading in opened(await about(question, "Portugal"))


@pytest.mark.parametrize(
    ("question", "heading"),
    [
        ("Do I need shots for Kenya?", "Vaccine recommendations and health risks"),
        ("Is there dengue there?", "Vaccine recommendations and health risks"),
        ("Do I need a GHIC?", "Healthcare in India"),
        ("Are there thieves?", "Crime"),
    ],
)
async def test_the_new_words_open_the_same_parts_of_another_page(
    question: str, heading: str
) -> None:
    assert heading in opened(await about(question, "India"))


@pytest.mark.parametrize(
    "question",
    [
        "Are there shark attacks there?",
        "Is it safe to swim, given the shark attacks?",
        "Is it safe to hike with bear attacks about?",
    ],
)
@pytest.mark.parametrize("country", ["Portugal", "India"])
async def test_an_animals_attack_never_opens_terrorism(question: str, country: str) -> None:
    assert "Terrorism" not in opened(await about(question, country))


@pytest.mark.parametrize(
    "question",
    [
        "Is it safe near the border with Pakistan?",
        "Is the border with Spain dangerous?",
        "Are there attacks near the border?",
    ],
)
def test_a_border_in_a_safety_question_opens_the_safety_parts(question: str) -> None:
    assert advice.sections_for(question) == ("warnings", "safety", "regional")
