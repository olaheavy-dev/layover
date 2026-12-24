"""The question Layover asks when the model is not sure what the traveller wants (`INTENT-06`).

Code writes it (owner, 24 Dec 2026: "Layover's own question"): the model only says that it is
not sure, so no word it writes reaches the traveller. Code also finds the places, in the
traveller's own message, and only when the whole message is a list of them ("Rome or
Florence?"). Anything else gets the open question. The reading rule and the two word lists
below are the agent's call, not the owner's.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from app.contract.widgets.choices import MAX_PLACES
from app.tools.folding import fold
from app.tools.place_match import ends_a_place, listed_name

OPEN_QUESTION = "What would you like Layover to help with?"
ONE_PLACE_QUESTION = "Do you want to plan a trip to {name}, or ask a question about it?"
PLACES_QUESTION = "Do you want to plan a trip to {names}, or ask a question about one of them?"

# Words a message can offer as a choice that are also a listed place's own name (found by
# comparing the list with a dictionary), and the months and seasons. A list holding one is not
# read as places.
_WORDS = """
january february march april may june july august september october november december
spring summer autumn fall winter
bar best buy central date deal downtown east forest golden green hire holiday liberty man most
north northeast northwest of opportunity paradise real sale same save say seaside so south
southeast southwest sunrise sunset surprise tours west
bay hillside lakeside marina mission normal oceanside panorama riverside uptown vineyard woodland
"""
_NOT_PLACES = frozenset(_WORDS.split())
# Listed names that take "the" in a sentence.
_WITH_THE = frozenset(
    {
        "British Virgin Islands",
        "Cayman Islands",
        "Central African Republic",
        "Comoros",
        "Czech Republic",
        "Dominican Republic",
        "Falkland Islands",
        "Maldives",
        "Marshall Islands",
        "Netherlands",
        "Philippines",
        "Pitcairn Islands",
        "Seychelles",
        "Solomon Islands",
        "Turks and Caicos Islands",
        "United Arab Emirates",
        "United Kingdom",
        "United States",
    }
)
# The most pieces a listed name splits into; a test holds it to the list.
_MOST_PIECES = 4
_SEPARATOR = re.compile(r"(,|/|&|\b(?:or|and|vs|versus)\b\.?)", re.IGNORECASE)


def _name(part: str) -> str | None:
    """The list's name for one part of a list, "the Netherlands" and "Bahamas" included."""
    if fold(part) in _NOT_PLACES:
        return None
    if part.lower().startswith("the ") and (name := listed_name(part[4:])) in _WITH_THE:
        return name
    return listed_name(part) or listed_name(f"the {part}")


def _parts(words: str) -> list[tuple[str | None, bool]]:
    """The parts of a list: each one's listed name (None: not a listed place), and whether only
    a comma stands between it and the part before. Neighbouring pieces that together are a
    listed name are one part ("Trinidad and Tobago", "Saint Helena, Ascension and ...")."""
    pieces = _SEPARATOR.split(words)  # text, separator, text, ...
    texts = [index for index in range(0, len(pieces), 2) if pieces[index].strip()]
    parts: list[tuple[str | None, bool]] = []
    first, before = 0, None
    while first < len(texts):
        start = texts[first]
        # The longest run from here that is a listed name, else this piece alone.
        name, taken = None, first
        for last in range(min(len(texts), first + _MOST_PIECES) - 1, first - 1, -1):
            run = "".join(pieces[start : texts[last] + 1]).strip()
            if found := _name(run.replace("&", " and ")):
                name, taken = found, last
                break
        after_comma = before is not None and "".join(pieces[before + 1 : start]).strip() == ","
        parts.append((name, after_comma))
        first, before = taken + 1, texts[taken]
    return parts


def places_listed(message: str) -> list[str]:
    """The list's names for the places of a message that is only a list of places; none for any
    other message, and none when one part is not a place, so no place is left out unsaid."""
    names: list[str] = []
    for name, after_comma in _parts(message.strip().rstrip("?!.… ")):
        if name is None:
            return []
        # "Rome, Italy" and "Paris, Texas" are one place with where it is.
        if after_comma and ends_a_place(names[-1], name):
            return []
        names.append(name)
    return list(dict.fromkeys(names)) if len(names) > 1 else []


def question_for(names: Sequence[str]) -> str:
    """Layover's question naming these places; the open one for none, or for more than one
    question holds."""
    if not names or len(names) > MAX_PLACES:
        return OPEN_QUESTION
    said = [f"the {name}" if name in _WITH_THE else name for name in names]
    if len(said) == 1:
        return ONE_PLACE_QUESTION.format(name=said[0])
    return PLACES_QUESTION.format(names=f"{', '.join(said[:-1])} or {said[-1]}")


def clarifying_question(message: str) -> str:
    """The question to ask about the traveller's message."""
    return question_for(places_listed(message))


def is_own_question(text: str) -> bool:
    """Whether the text is a question this module writes: the open one, or a template filled
    with listed places."""
    if text == OPEN_QUESTION:
        return True
    for template, field in ((ONE_PLACE_QUESTION, "{name}"), (PLACES_QUESTION, "{names}")):
        before, after = (re.escape(part) for part in template.split(field))
        if found := re.fullmatch(f"{before}(.+){after}", text):
            names = [name for name, _ in _parts(found[1]) if name is not None]
            if question_for(names) == text:
                return True
    return False
