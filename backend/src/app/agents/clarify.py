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
from functools import cache

from app.contract.widgets.choices import MAX_PLACES
from app.sources.fcdo_pages import known_name
from app.tools.folding import fold
from app.tools.place_match import ends_a_place, listed_name, places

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
# More ordinary words that are a listed place's own name, for reading places in a sentence.
_SENTENCE_WORDS = "bath can male man mine mobile nice of police reading say split van"
_IN_A_SENTENCE = frozenset(_SENTENCE_WORDS.split())
# Of those and the words above, the ones a traveller also goes to: read only when written with a
# capital after "to" or "in".
_TRAVELLED_TO = frozenset({"bath", "mobile", "nice", "reading", "split"})
# Short forms of countries, read only in capitals.
_SHORT_FORMS = frozenset({"UAE", "UK", "USA"})
_WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
_MOST_WORDS = 5
# Listed names that take "the" in a sentence.
_WITH_THE = frozenset(
    {
        "British Virgin Islands",
        "Canary Islands",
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


# A word in a sentence is a place only right after one of these, or after a comma.
_BEFORE_A_PLACE = frozenset(
    {"to", "in", "for", "of", "near", "around", "about", "visit", "and", "or"}
)
_OPENING = frozenset({"is", "are"})
# A listed name right before one of these is a place wherever it stands: "a Turkey visa".
_NEEDS_A_PLACE = frozenset({"visa", "visas", "vaccine", "vaccines"})


@cache
def _countries() -> frozenset[str]:
    """The countries' names, folded: with short forms and reviewed names, the only ones read in
    lower case or at the start of a message ("Peru entry requirements"). A town's may be an
    ordinary word there ("Metro", "Hurricane")."""
    return frozenset(fold(p.name) for p in places() if p.kind == "country")


def _how_safe(words: Sequence[re.Match[str]], at: int) -> bool:
    """Whether the "is" or "are" at `at` follows "how safe"."""
    return at >= 2 and [w.group().lower() for w in words[at - 2 : at]] == ["how", "safe"]


def _opens(message: str, words: Sequence[re.Match[str]], at: int) -> bool:
    """Whether the "is" or "are" at `at` opens a sentence, or follows "how safe"."""
    before = message[: words[at].start()].rstrip()
    return not before or before[-1] in ".?!" or _how_safe(words, at)


def _reviewed_or_short(phrase: str) -> bool:
    """Whether the words are a short form ("usa") or a reviewed name such as "Holland"."""
    return phrase.upper() in _SHORT_FORMS or known_name(fold(phrase)) is not None


def _places_at(message: str, words: Sequence[re.Match[str]], any_case: bool) -> dict[int, int]:
    """Where a place's name starts and ends, in words: a place's own name on the list, a
    reviewed name such as "Holland", or a short form ("USA"). In lower case only a country, a
    reviewed name or a short form counts, unless `any_case`: "hurricane" and "since" are towns
    too. The longest wins."""
    found: dict[int, int] = {}
    at = 0
    while at < len(words):
        for end in range(min(len(words), at + _MOST_WORDS), at, -1):
            phrase = message[words[at].start() : words[end - 1].end()]
            folded = fold(phrase)
            if folded in _NOT_PLACES or folded in _IN_A_SENTENCE:
                before = words[at - 1].group().lower() if at else ""
                asked = (
                    before in _OPENING
                    and end < len(words)
                    and words[end].group().lower() in ("safe", "unsafe", "dangerous")
                )
                is_place = (
                    folded in _TRAVELLED_TO
                    and phrase[0].isupper()
                    and (before in ("to", "in") or asked)
                )
            else:
                town = (any_case or not phrase[0].islower()) and listed_name(phrase) is not None
                is_place = town or folded in _countries() or _reviewed_or_short(phrase)
            if is_place:
                found[at] = end
                at = end - 1
                break
        at += 1
    return found


def _stands_as_a_place(message: str, words: Sequence[re.Match[str]], at: int, end: int) -> bool:
    """Whether the name is written where a place is: after "to", "in" and the like, after a
    comma, or after an opening "Is" or "Are", with "the" between only for a name that takes it."""
    start, before = words[at].start(), at - 1
    phrase = message[start : words[end - 1].end()]
    after = words[end].group() if end < len(words) else ""
    # "Temple Bar", "Metro Centre": the next capitalised word makes it another name.
    if after[:1].isupper() and not message[words[end - 1].end() : words[end].start()].strip():
        return False
    if after.lower() in _NEEDS_A_PLACE:
        return True  # "a Turkey visa"
    if [w.group().lower() for w in words[max(at - 2, 0) : at]] == ["how", "safe"]:
        return True  # "how safe Peru is"
    if before >= 0 and words[before].group().lower() == "the":
        if _name(f"the {phrase}") not in _WITH_THE and not _reviewed_or_short(phrase):
            return False
        start, before = words[before].start(), before - 1
    lead = message[:start].rstrip()
    if lead.endswith(","):
        return True
    if before < 0:
        return fold(phrase) in _countries() or _reviewed_or_short(phrase)
    word = words[before].group().lower()
    if word in _BEFORE_A_PLACE:
        return True
    return word in _OPENING and _opens(message, words, before)


def _sentence_ends(word: str, gap: str) -> bool:
    """Whether a sentence ends in the gap after this word. The full stop of "St." or "U.S." does
    not end one; "UK." does."""
    if "?" in gap or "!" in gap:
        return True
    return "." in gap and (len(word) > 2 or word.upper() in _SHORT_FORMS)


def _left_from(message: str, words: Sequence[re.Match[str]]) -> frozenset[int]:
    """The words after "from", "out of" or "between" and before the next "to" or the end of the
    sentence: where the traveller leaves from, not the place they ask about."""
    found: set[int] = set()
    leaving, before, end = False, "", 0
    for at, word in enumerate(words):
        if _sentence_ends(before, message[end : word.start()]):
            leaving = False
        if leaving:
            found.add(at)
        now = word.group().lower()
        if now == "to":
            leaving = False
        elif now in ("from", "between") or (before, now) == ("out", "of"):
            leaving = True
        before, end = now, word.end()
    return frozenset(found)


def places_in(message: str, *, any_case: bool = False) -> list[str]:
    """The places a sentence names, each as written, where a place is written: "the metro" and
    "on Delta" name none. An ordinary word that is also a place's name is not one. For a message
    the classifier reads no places from (an advice question it read as something else).
    `any_case` reads any listed name in lower case too: enough to say a message is about
    somewhere, never enough to answer about it."""
    words = list(_WORD.finditer(message))
    left = _left_from(message, words)
    found = [
        message[words[at].start() : words[end - 1].end()]
        for at, end in _places_at(message, words, any_case).items()
        if at not in left and _stands_as_a_place(message, words, at, end)
    ]
    return list(dict.fromkeys(found))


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
