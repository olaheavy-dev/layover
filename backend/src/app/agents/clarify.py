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
from app.sources.fcdo_pages import known_name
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
    {"to", "in", "for", "of", "from", "near", "around", "about", "visit", "and", "or"}
)
_OPENING = frozenset({"is", "are"})
# After these, something that can't be read is somewhere else, not the trip's place.
_POINTING = frozenset({"to", "in", "for", "into", "near", "visit", "visiting"})
# What may follow one of those without naming a place: the agent's call, and too short a list
# only means Layover asks which place.
_ORDINARY_WORDS = """
there here my the a an our your their his her its this that these those it me us them him
we you i some any all each both no one two three someone anyone people
woman women man men kid kids child children family families solo travellers tourists british brits
fly go travel visit walk take get drive swim use be see stay drink eat bring carry enter pay book
cycle hike ride catch cross leave return come head camp ski sail hire rent buy have do wear apply
renew change transit connect
abroad general case now night day week weekend month year morning afternoon evening today
tonight tomorrow summer autumn winter spring fall january february march april may june july
august september october november december monday tuesday wednesday thursday friday saturday
sunday easter christmas half early late next
malaria dengue zika vaccine vaccines vaccination vaccinations jab jabs visa visas passport
passports entry
"""
_ORDINARY = frozenset(_ORDINARY_WORDS.split())


# After "to the", "in the", "visit the" and the like, or an opening "Is": the common nouns that
# name nowhere. Any other word there may be a place Layover can't read, whatever its case.
_NOWHERE_WORDS = """
metro underground subway tram trams train trains bus buses taxi taxis ferry public airport port
harbour station centre center city town old area country region capital countryside beach beaches
street streets hotel hostel apartment resort park museum market temple water sea tap food drink
evening night day week weekend month summer winter moment first last next same whole local main
"""
_NOWHERE = frozenset(_NOWHERE_WORDS.split())
# Before "visa" or "vaccine": the words that are a kind of one, not a place.
_KINDS_WORDS = """
tourist tourism transit work working entry exit business student study e electronic single
multiple multi new visit visitor holiday travel schengen arrival valid need needs get want have
apply applying requires require required requirement requirements compulsory mandatory
recommended which what without with of for on and or not is are do does vaccine vaccines visa
visas malaria rabies typhoid hepatitis covid tetanus polio fever measles booster
"""
_KINDS = frozenset(_KINDS_WORDS.split())
_NEEDS_A_PLACE = frozenset({"visa", "visas", "vaccine", "vaccines"})
# "for my daughter Charlotte": a person, not a place.
_PEOPLE_WORDS = """
daughter son friend wife husband partner child baby mum mom mother dad father sister brother
girlfriend boyfriend
"""
_PEOPLE = frozenset(_PEOPLE_WORDS.split())
_WHOSE = frozenset({"my", "our", "a", "the"})


def _how_safe(words: Sequence[re.Match[str]], at: int) -> bool:
    """Whether the "is" or "are" at `at` follows "how safe"."""
    return at >= 2 and [w.group().lower() for w in words[at - 2 : at]] == ["how", "safe"]


def _opens(message: str, words: Sequence[re.Match[str]], at: int) -> bool:
    """Whether the "is" or "are" at `at` opens a sentence, or follows "how safe"."""
    before = message[: words[at].start()].rstrip()
    return not before or before[-1] in ".?!" or _how_safe(words, at)


def _places_at(message: str, words: Sequence[re.Match[str]]) -> dict[int, int]:
    """Where a place's name starts and ends, in words: a place's own name on the list, a
    reviewed name such as "Holland", or a short form in capitals ("USA"). The longest wins."""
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
                is_place = phrase in _SHORT_FORMS or bool(listed_name(phrase) or known_name(folded))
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
    after = words[end].group().lower() if end < len(words) else ""
    if after in _NEEDS_A_PLACE and fold(phrase) not in _KINDS | _ORDINARY:
        return True  # "a Turkey visa"
    if [w.group().lower() for w in words[max(at - 2, 0) : at]] == ["how", "safe"]:
        return True  # "how safe Peru is"
    if before >= 0 and words[before].group().lower() == "the":
        short = phrase.upper() in _SHORT_FORMS or known_name(fold(phrase))
        if _name(f"the {phrase}") not in _WITH_THE and not short:
            return False
        start, before = words[before].start(), before - 1
    lead = message[:start].rstrip()
    if lead.endswith(","):
        return True
    if before < 0:
        return False
    word = words[before].group().lower()
    if word in _BEFORE_A_PLACE:
        return True
    return word in _OPENING and _opens(message, words, before)


def places_in(message: str) -> list[str]:
    """The places a sentence names, each as written, where a place is written: "the metro" and
    "on Delta" name none. An ordinary word that is also a place's name is not one. For a message
    the classifier reads no places from (an advice question it read as something else)."""
    words = list(_WORD.finditer(message))
    found = [
        message[words[at].start() : words[end - 1].end()]
        for at, end in _places_at(message, words).items()
        if _stands_as_a_place(message, words, at, end)
    ]
    return list(dict.fromkeys(found))


def points_elsewhere(message: str, current: str | None) -> bool:
    """Whether the message points at somewhere `places_in` can't read, so the trip's place
    (`current`) must not stand in for it: something unknown after "to", "in" and the like, an
    unknown word before "visa", or a listed name written elsewhere."""
    words = list(_WORD.finditer(message))
    spans = _places_at(message, words)
    read = {at: end for at, end in spans.items() if _stands_as_a_place(message, words, at, end)}
    said = [word.group().lower() for word in words]
    inside = {n for at, end in read.items() for n in range(at, end)}
    for at, end in spans.items():
        phrase = message[words[at].start() : words[end - 1].end()]
        a_person = at >= 2 and said[at - 1] in _PEOPLE and said[at - 2] in _WHOSE
        ordinary = a_person or fold(phrase) in _ORDINARY | _NOWHERE | _KINDS
        theirs = current is not None and fold(phrase) == fold(current)
        if at and at not in read and phrase[0].isupper() and not ordinary and not theirs:
            return True
    for at, word in enumerate(said):
        kind = at and at - 1 not in inside and fold(said[at - 1]) not in _KINDS | _ORDINARY
        if word in _NEEDS_A_PLACE and kind:
            return True  # "a Sharm visa"
        pointing = word in _POINTING or (word in _OPENING and _opens(message, words, at))
        if not pointing or at + 1 >= len(words):
            continue
        after = at + 1
        if said[after] == "the" and after + 1 < len(words):
            # "the old town" names nowhere; "the algarve" may.
            after += 1
            if after not in read and fold(said[after]) not in _NOWHERE | _ORDINARY:
                return True
            continue
        if after in read or fold(said[after]) in _ORDINARY | _NOWHERE:
            continue
        if said[after].endswith("ing"):
            continue
        # After an opening "Is", an unknown word counts whatever else was read.
        if word in _OPENING or words[after].group()[0].isupper() or not read:
            return True
    return False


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
