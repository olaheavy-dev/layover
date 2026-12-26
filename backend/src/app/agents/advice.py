"""Entry and safety questions (#435; spec 6c.5): the official page's link and date, and its
sections quoted word for word, after one fixed line. Code chooses the page from the place and the
sections from the question's words. No model writes or picks any of it, and Layover gives no
yes or no of its own.

The wording is listed in the PR for the owner's copy review.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from typing import get_args

from pydantic import HttpUrl

from app.agents.place_steps import Reply
from app.agents.text import plain
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets.advice_card import AdviceCard
from app.contract.widgets.choices import Choices
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.sources import fcdo
from app.sources.fcdo_pages import advice_page, listed_today
from app.sources.time_difference import is_uk

# The owner's wording (25 Dec 2026). `WHOLE_TEXT`: no part of the page fits the question.
ADVICE_TEXT = (
    "Here is what GOV.UK's {name} travel advice says about this, quoted word for word. "
    "The full page is linked below."
)
WHOLE_TEXT = (
    "Here is what GOV.UK's {name} travel advice says, quoted word for word. "
    "The full page is linked below."
)
UNREAD_TEXT = "Layover couldn't read GOV.UK's travel advice for {name} just now. The link is below."
NO_PAGE_TEXT = (
    "Layover has no GOV.UK travel advice page for {name}. "
    "The link below is to GOV.UK's advice for other countries."
)
UK_TEXT = "GOV.UK's foreign travel advice does not cover the UK, so Layover has none for {name}."

# The answer about one place: the question and the place code chose.
AdviceFn = Callable[[str, TripPlace], Awaitable[Reply]]

_SAFETY: tuple[fcdo.Section, ...] = ("warnings", "safety", "regional")
# Which sections a question asks about, by its words.
_ASKS: tuple[tuple[tuple[fcdo.Section, ...], re.Pattern[str]], ...] = tuple(
    (sections, re.compile(rf"\b(?:{words})\b"))
    for sections, words in (
        (
            ("entry",),
            r"visas?|passports?|etias|esta|eta|authori[sz]ation|entry|enter(?:ing)?|id cards?"
            r"|identity cards?|my id|documents?|paperwork|papers|how long (?:can|may|could)"
            r"|(?<!local )customs|duty[- ]free|criminal records?|convictions?|convicted"
            r"|schengen|overstay\w*|work(?:ing)? permits?",
        ),
        (
            ("health",),
            r"vaccin\w*|jabs?|inject\w*|immuni[sz]\w*|malaria|health\w*|water|medic\w*"
            r"|doctors?|hospitals?|pharmac\w*|shots|dengue|zika|disease\w*|mosquito\w*"
            r"|altitude sickness|ghic|ehic|e111",
        ),
        (
            _SAFETY,
            r"(?:un)?safe\w*|danger\w*|dodgy|risk\w*|crimes?|criminals?(?! records?)"
            r"|pickpocket\w*|mugg\w*|theft|scam\w*|robb\w*|stolen|burgl\w*|terroris\w*|night"
            r"|gangs?|thieves|attacks?|police|drinking age"
            r"|after dark|alone|solo|on my own|by myself"
            r"|lgbt\w*|gay|lesbians?|bisexual|trans|transgender|transsexual|same[- ]sex"
            r"|homosexual\w*|queer|transport|taxis?|bus|buses|trains?"
            r"|women|woman|female"
            r"|driv\w+|licen[cs]es?|roads?|car hire|hire a car"
            r"|protests?|demonstrations?|unrest|riots?|war|conflict|invasion"
            r"|laws?|legal\w*|illegal|banned|allowed|dress code|local customs"
            r"|drugs?|alcohol|cannabis|weed|vap(?:e|es|ing)"
            r"|earthquakes?|hurricanes?|flood\w*|wildfires?|volcan\w*|typhoons?|tsunamis?"
            r"|monsoons?|cyclones?|natural disasters?|avalanches?",
        ),
        # GOV.UK's "Warnings and insurance" part.
        (("warnings",), r"insurance|insured"),
        (
            ("help",),
            r"embass\w*|consul(?:ar|ates?)?|emergency number|robbed|(?:lost|lose) my passport",
        ),
    )
)
# Words of the question and words of a heading they are about, to open that heading. The question's
# words are whole ones: "transport" is not "trans".
_HEADINGS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = tuple(
    (re.compile(rf"\b(?:{asked})\b"), re.compile(heading))
    for asked, heading in (
        (r"visas?|how long|overstay\w*|work(?:ing)? permits?", r"visa"),
        (r"schengen", r"schengen"),
        (r"insurance|insured", r"insurance|before you travel"),
        (r"passports?", r"passport"),
        (r"vaccin\w*|jabs?|inject\w*|immuni\w*|shots", r"vaccin"),
        (
            r"water|food|malaria|dengue|zika|disease\w*|mosquito\w*|altitude sickness",
            r"health risk",
        ),
        (r"pharmac\w*|ghic|ehic|e111", r"healthcare"),
        (r"medic\w*", r"medic"),
        (
            r"pickpocket\w*|mugg\w*|theft|scam\w*|robb\w*|stolen|burgl\w*|crimes?"
            r"|criminals?(?! records?)|gangs?|thieves|police",
            r"crime|scam|theft",
        ),
        (r"terroris\w*|attacks?", r"terroris"),
        (
            r"driv\w+|licen[cs]es?|roads?|car hire|hire a car|transport|taxis?|bus|buses|trains?",
            r"transport|road|driving|licen",
        ),
        (
            r"lgbt\w*|gay|lesbians?|bisexual|trans|transgender|transsexual|same[- ]sex"
            r"|homosexual\w*|queer",
            r"laws and cultural|lgbt",
        ),
        (r"women|woman|female", r"laws and cultural|women"),
        (r"laws?|legal\w*|illegal|banned|allowed|dress|local customs", r"laws and cultural"),
        (
            r"drugs?|alcohol|drinking age|cannabis|weed|vap(?:e|es|ing)",
            r"laws and cultural|cannabis|drug|alcohol",
        ),
        (r"protests?|demonstrat\w*|unrest|riots?", r"political|protest|demonstration"),
        (r"war|conflict|invasion", r"political|security situation|conflict"),
        (
            r"earthquakes?|hurricanes?|flood\w*|wildfires?|volcan\w*|typhoons?|tsunamis?"
            r"|monsoons?|cyclones?|natural disasters?|avalanches?",
            r"weather|natural disaster|volcan|hurricane|flood|earthquake|typhoon",
        ),
        (r"(?<!local )customs|duty", r"customs"),
        (r"enter(?:ing)?|entry|criminal records?|convictions?|convicted", r"^entry requirements$"),
        (
            r"embass\w*|consul(?:ar|ates?)?|lost my passport|lose my passport",
            r"contacting fcdo|embassy",
        ),
        (r"emergency|robbed", r"^emergency"),
    )
)
# The warnings every page carries: the others are about this country.
_STANDARD_WARNINGS = frozenset(
    {
        "warnings and insurance",
        "before you travel",
        "travel insurance",
        "about fcdo travel advice",
        "get travel advice updates",
    }
)


# An animal's attack is no act of terrorism.
_ANIMAL_ATTACK = re.compile(r"\b(?:shark|bear|dog|crocodile|snake|animal)s? attacks?\b")


def _words(question: str) -> str:
    """The question as its words are looked up. "How long am I allowed to stay?" asks about
    entry, not about what is allowed."""
    words = re.sub(r"\bhow long\b[^?.!]*?\ballowed\b", "how long can", plain(question))
    return _ANIMAL_ATTACK.sub("animals", words)


# A border is an entry question, unless a safety word asks about the area there.
_BORDER = re.compile(r"\bborders?\b")


def sections_for(question: str) -> tuple[fcdo.Section, ...]:
    """The sections the question asks about; none when no word of it says which."""
    words = _words(question)
    found = [s for sections, asked in _ASKS if asked.search(words) for s in sections]
    if "safety" not in found and _BORDER.search(words):
        found.insert(0, "entry")
    return tuple(dict.fromkeys(found))


def _open(
    question: str, sections: Sequence[fcdo.Section], blocks: Sequence[fcdo.Block]
) -> frozenset[int]:
    """The blocks shown without a tap: every warning against travel; for a safety question the
    page's own warnings too; and the headings the question is about, else the first that answers
    what it asked for. Where no section fits, the warnings against travel alone."""
    words = _words(question)
    shown = {n for n, block in enumerate(blocks) if fcdo.advises_against(block)}
    if not sections:
        return frozenset(shown)
    if "safety" in sections:
        shown |= {
            n
            for n, block in enumerate(blocks)
            if block.section == "warnings" and block.heading.casefold() not in _STANDARD_WARNINGS
        }
    wanted = [heading for asked, heading in _HEADINGS if asked.search(words)]
    asked_for = [
        n for n, block in enumerate(blocks) if block.section in sections and n not in shown
    ]
    # Of the warnings, only an insurance question asks for a part; the rest are shown above.
    insurance = re.search(r"\b(?:insurance|insured)\b", words) is not None
    asked_for = [n for n in asked_for if insurance or blocks[n].section != "warnings"]
    found = {n for n in asked_for if any(h.search(blocks[n].heading.casefold()) for h in wanted)}
    # A question about an animal's attack that no heading answers opens nothing: the part that
    # would open first is Terrorism.
    animal = _ANIMAL_ATTACK.search(plain(question)) is not None
    if not found and asked_for and not animal:
        # Past a part's introduction, which is headed like the part, when it has more.
        headed = [n for n in asked_for if blocks[n].heading != blocks[n].group]
        first_section = blocks[asked_for[0]].section
        found = {headed[0] if headed and first_section == "safety" else asked_for[0]}
    return frozenset(shown | found)


def linked(reply: Reply) -> Reply:
    """A reply that could name no place to an advice question still gives the official link,
    on the card that says so and on "which one do you mean?"."""
    link = HttpUrl(TRAVEL_ADVICE)
    widgets = [
        w.model_copy(update={"link": link}) if isinstance(w, NotKnown | Choices) else w
        for w in reply.widgets
    ]
    return replace(reply, widgets=widgets)


_UK_MISSING = "Travel advice for {name}"


def is_advice(reply: Reply) -> bool:
    """Whether a reply answers an entry or safety question about one place."""
    uk = _UK_MISSING.format(name="")
    return any(
        isinstance(w, AdviceCard) or (isinstance(w, NotKnown) and (w.missing or "").startswith(uk))
        for w in reply.widgets
    )


def _uk(place: TripPlace) -> Reply:
    widget = NotKnown(
        kind="not_known",
        state="not_known",
        sources=[],
        missing=_UK_MISSING.format(name=place.name),
        reason="GOV.UK's foreign travel advice does not cover the UK",
        about=PlaceRef(id=place.id, country=place.country),
    )
    return Reply(UK_TEXT.format(name=place.name), [widget])


async def answer(question: str, place: TripPlace, *, read: fcdo.ReadPage) -> Reply:
    """The reply to an entry or safety question about `place`, from one read of its page."""
    if is_uk(listed_today(place)):
        return _uk(place)
    page = advice_page(place)
    if page is None:
        return Reply(NO_PAGE_TEXT.format(name=place.name), [fcdo.unread_card(place, None)])
    got = await fcdo.fetch_page(page, read)
    if got is None:
        return Reply(UNREAD_TEXT.format(name=page.name), [fcdo.unread_card(place, page)])
    sections = sections_for(question)
    # A page that lacks what was asked for is offered whole, and never as "about this".
    if not any(block.section in sections for block in got.blocks):
        sections = ()
    passages = fcdo.passages_of(
        place,
        page,
        got,
        sections or get_args(fcdo.Section),
        lambda blocks: _open(question, sections, blocks),
    )
    said = ADVICE_TEXT if sections else WHOLE_TEXT
    return Reply(said.format(name=page.name), [fcdo.filled_card(place, page, got), passages])


def answerer(read: fcdo.ReadPage) -> AdviceFn:
    async def advise(question: str, place: TripPlace) -> Reply:
        return await answer(question, place, read=read)

    return advise
