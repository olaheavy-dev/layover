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

ADVICE_TEXT = "Here is GOV.UK's travel advice for {name}, quoted word for word."
UNREAD_TEXT = "Layover couldn't read GOV.UK's travel advice for {name} just now. The link is below."
NO_PAGE_TEXT = (
    "Layover has no GOV.UK travel advice page for {name}. "
    "The link below is to GOV.UK's advice for other countries."
)
UK_TEXT = "GOV.UK's foreign travel advice does not cover the UK, so Layover has none for {name}."

# The answer about one place: the question and the place code chose.
AdviceFn = Callable[[str, TripPlace], Awaitable[Reply]]

# Which sections a question asks about, by its words.
_ASKS: tuple[tuple[tuple[fcdo.Section, ...], re.Pattern[str]], ...] = (
    (
        ("entry",),
        re.compile(
            r"\b(?:visas?|passports?|etias|esta|eta|authori[sz]ation|entry|id cards?"
            r"|identity cards?|my id|documents?|paperwork|papers|how long (?:can|may|could))\b"
        ),
    ),
    (
        ("health",),
        re.compile(
            r"\b(?:vaccin\w*|jabs?|inject\w*|immuni[sz]\w*|malaria|health\w*|water|medic\w*"
            r"|doctors?|hospitals?)\b"
        ),
    ),
    (
        ("warnings", "safety", "regional"),
        re.compile(
            r"\b(?:(?:un)?safe\w*|danger\w*|dodgy|risk\w*|crimes?|criminals?|pickpocket\w*"
            r"|mugg\w*|theft|scam\w*|terroris\w*|night|after dark|alone|solo|on my own"
            r"|by myself)\b"
        ),
    ),
    (("help",), re.compile(r"\b(?:embass\w*|consul\w*|emergency number)\b")),
)
# A word of the question and the words of a heading it is about, to open that heading.
_HEADINGS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = tuple(
    (re.compile(asked), re.compile(heading))
    for asked, heading in (
        (r"\bvisa|how long", r"visa"),
        (r"\bpassport", r"passport"),
        (r"\b(?:vaccin|jab|inject|immuni)", r"vaccin"),
        (r"\b(?:water|food|malaria)", r"health risk"),
        (r"\b(?:medic|medication)", r"medic"),
        (r"\b(?:pickpocket|mugg|theft|scam|crim)", r"crime|scam|theft"),
        (r"\bterroris", r"terroris"),
        (r"\b(?:drive|driving|road)", r"transport|road|driving"),
    )
)


def sections_for(question: str) -> tuple[fcdo.Section, ...]:
    """The sections the question asks about; with none named, the warnings."""
    words = plain(question)
    found = [s for sections, asked in _ASKS if asked.search(words) for s in sections]
    return tuple(dict.fromkeys(found)) or ("warnings",)


def _open(question: str, blocks: Sequence[fcdo.Block]) -> frozenset[int]:
    """The blocks shown without a tap: every warning against travel among them, and the headings
    the question is about, else the first of what it asked for."""
    words = plain(question)
    wanted = [heading for asked, heading in _HEADINGS if asked.search(words)]
    against = {
        n
        for n, block in enumerate(blocks)
        if block.section == "warnings"
        and "advises against" in " ".join(f"{block.heading} {block.text}".split()).casefold()
    }
    asked = {
        n
        for n, block in enumerate(blocks)
        if block.section != "warnings" and any(h.search(block.heading.casefold()) for h in wanted)
    }
    if not asked:
        first = next((n for n, b in enumerate(blocks) if b.section != "warnings"), None)
        asked = {first} if first is not None else set()
    return frozenset(against | asked or {0})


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
    passages = fcdo.passages_of(
        place, page, got, sections_for(question), lambda blocks: _open(question, blocks)
    )
    card = fcdo.filled_card(place, page, got)
    return Reply(ADVICE_TEXT.format(name=page.name), [card, passages])


def answerer(read: fcdo.ReadPage) -> AdviceFn:
    async def advise(question: str, place: TripPlace) -> Reply:
        return await answer(question, place, read=read)

    return advise
