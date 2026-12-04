"""Keep the trip out of web searches (build plan 2, Task 16; design 6b.5; `INTENT-05`).

Tavily keeps every query under a "perpetual, and irrevocable" licence (data sources), so a query
must never hold any part of the trip. The check looks for the kinds the plan lists (`INTENT-05`):
money in any written form and any other number, months and dates, how long they stay, UK airport
names and codes, party words, the trip name, and any person's name the traveller gave. It is a
word-list check, so it covers those kinds only: other personal details (health, contact details)
are not looked for yet (#199). The check reads the
saved brief and every traveller message in the trip so far, the current one included, so a first
message with an empty brief is covered.

`web_search` (a `WebSearch`) is the only search any agent, the supervisor or an MCP client can
call. The check runs inside it, against the trip bound on the server with `bind_trip` before the
run starts, never a trip a model names. No bound trip, or one not in the store, refuses the search.
`raw_search` (Tavily) is called only when the check finds nothing.

The check is deliberately cautious: a clean question that happens to hold a number or a month is
refused too ("Is Lisbon rainy in May?"), and the traveller is told why. `trip_details_in` returns
the kinds of detail found ("date", "name"...), never the words, so a refusal can be logged and
shown to a model without repeating the traveller's details.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Literal

import structlog
from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.brief.state import BriefState
from app.contract.widgets.web_results import WebResults
from app.tools.web_search import raw_search
from app.trips.store import load_trip

log = structlog.get_logger()

Detail = Literal["money", "number", "date", "nights", "airport", "party", "trip name", "name"]
# The order details are reported in.
ORDER: tuple[Detail, ...] = (
    "name",
    "money",
    "number",
    "date",
    "nights",
    "party",
    "airport",
    "trip name",
)

_DATA = Path(__file__).resolve().parent.parent / "data" / "uk_airports.json"


# Letters that NFKD does not split into a base letter and an accent.
_FOLD = str.maketrans(
    {
        "ł": "l",
        "Ł": "L",
        "ø": "o",
        "Ø": "O",
        "đ": "d",
        "Đ": "D",
        "ß": "ss",
        "æ": "ae",
        "Æ": "AE",
        "œ": "oe",
        "Œ": "OE",
        "\u0131": "i",  # dotless i
        "\u00d0": "D",  # eth, which looks like Đ
        "\u00f0": "d",
        "\u00de": "Th",
        "\u00fe": "th",
    }
)
# Typographic apostrophes (U+2019 and the like), written as "'" before names are read.
_APOSTROPHES = str.maketrans(
    dict.fromkeys("\u2019\u2018\u201b\u02bc\u02bb\u2032\u00b4\u0060\uff07", "'")
)


def _invisible_removed(text: str) -> str:
    """Without format characters (zero-width spaces, soft hyphens and the like), which can hide
    inside a name."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def _normalise(text: str) -> str:
    """Lower case, no accents, one space between words ("Málaga's" is "malaga s", "Łukasz" is
    "lukasz"). Letters in other scripts are kept ("Мария" is "мария"); any other character
    separates words. Text in a script written without spaces (Chinese, say) only matches as a
    whole word."""
    text = _invisible_removed(text).translate(_APOSTROPHES).translate(_FOLD)
    decomposed = unicodedata.normalize("NFKD", text)
    letters = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(re.sub(r"[\W_]+", " ", letters.casefold()).split())


def _has_phrase(haystack: str, phrase: str) -> bool:
    return bool(phrase) and f" {phrase} " in f" {haystack} "


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# Money: a currency sign anywhere, or a currency word.
_MONEY = re.compile(
    r"[£$€¥]|\b(pounds?|quid|gbp|eur|euros?|usd|dollars?|grand|sterling|pence|p\.?p\.?|fiver|tenner)\b",
    re.IGNORECASE,
)
_DIGIT = re.compile(r"\d")
_NUMBER_WORDS = _words(
    "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety "
    "hundred thousand million dozen half"
)
_MONTHS = _words(
    "january february march april june july august september october november december jan feb "
    "apr jun jul aug sep sept oct nov dec"
)
_DATE_WORDS = _words(
    "today tomorrow tonight yesterday monday tuesday wednesday thursday friday saturday sunday "
    "christmas easter whitsun spring summer autumn winter fall halloween valentine valentines"
)
_DATE_PHRASES = (
    "next week",
    "next month",
    "next year",
    "this week",
    "this month",
    "this year",
    "new year",
    "half term",
    "bank holiday",
    "school holidays",
)
# "may" is a month after these words, or when a number follows it ("May 2027", "may 3rd").
_BEFORE_MAY = _words(
    "in on of during early late mid until till through by since from before after next this "
    "last end"
)
# How long they stay: any unit of time, alone or with a number in digits or words ("a month",
# "1.5 months", "a couple of weeks", "a month-long stay", "two-week trip", "a long weekend").
# One unit word is enough: "Is Lisbon busy at night?" is refused too, the safe failure (owner,
# "A: tighten and refuse more (Recommended)"; Codex round 5 on #200; over-refusal: #197).
_DURATION_WORDS = _words(
    "night nights nightly overnight day days daily week weeks weekly weekend weekends fortnight "
    "fortnights fortnightly month months monthly year years yearly wk wks wkend wkends mth mths "
    "mo mos yr yrs hr hrs hour hours nt nts decade decades semester semesters term terms "
    "sabbatical sabbaticals season seasons staycation staycations ages "
    # The common words in Portuguese, Spanish, French and German.
    "semana semanas mes meses mois quinzena quinzenas quincena quincenas noite noites noche "
    "noches nuit nuits dia dias jour jours ano anos woche wochen wochenende monat monate nacht "
    "nachte jahr jahre"
)
# Joined-up and prefixed forms: "weeklong", "monthlong", "midweek", "daytrip", "overnighter".
# ("nightlife" and "daylight" are refused too: the safe failure.)
_DURATION_STEM = re.compile(
    r"^(?:mid|half|long|over)?(?:night|day|week|wk|fortnight|month|mth|year|yr|hour|hr)"
)
_DURATION_PHRASES = (
    "a while",
    "extended stay",
    "long stay",
    "short stay",
    "short break",
    "city break",
    "mini break",
    "weekend break",
)
_PARTY_WORDS = _words(
    "kids kid children child toddler toddlers baby babies infant infants teenager teenagers "
    "teens adults family families solo alone couple honeymoon wife husband partner girlfriend "
    "boyfriend fiance fiancee grandchildren grandparents parents mum mom dad son daughter sons "
    "daughters friends friend mate mates sister sisters brother brothers cousin cousins niece "
    "nieces nephew nephews grandson granddaughter grandsons granddaughters grandma grandad "
    "grandpa granny nan nana newborn colleague colleagues hen stag pensioner pensioners "
    "sixties seventies"
)
_PARTY_PHRASES = re.compile(
    r"\bfor (one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b"
    r"|\b(of us|both of us|us two|just me|on my own|group of|party of)\b"
)
# Words that are never a name when they follow "I'm" or "with".
_NOT_NAMES = _words(
    "a an the my our your his her their its this that these those some any no not so very just "
    "really also here there back off away in on at to from for of about with without and or but "
    "me us him them it you i we they one two three four five six kids children family friends "
    "partner wife husband going looking planning thinking flying travelling traveling visiting "
    "staying heading hoping trying wondering interested keen new sure unsure happy glad sorry "
    "afraid worried curious after only still already currently based retired married single "
    "free available off out up down over back home here there doing booking writing asking "
    "trip holiday family the please hi hello thanks"
)
# A name is the word after one of these (in the traveller's own words), in any case, unless it is
# a common word (`_NOT_NAMES`, and a lower-case word ending in "ing" or "ed"). After "with" and
# "this is", a capitalised word always counts; after "with", a word in lower
# case counts only when another follows it with "and" ("with tom and ana"), because "with" is
# followed by so many ordinary nouns; a capitalised word after "with" always counts.
# A name: a letter in any alphabet ("José", "Łukasz"), then letters, hyphens or apostrophes.
_WORD = r"([^\W\d_](?:[^\W\d_]|['-])*)"
# A name may be quoted or bracketed, or follow a colon or a dash: I'm "Sarah", with (Sarah),
# with: Sarah, with—Sarah. A title before it is passed over: with Dr Sarah Jones, with Mr. Smith.
_GAP = r"(?:\s+|\s*[:,\u2014\u2013]\s*)"
_QUOTE = "[\"\u201c\u201e\u00ab'(\\[]?"
_TITLE = r"(?:(?i:dr|mr|mrs|ms|miss|mx|prof|sir|dame)\.?\s+)?"
_NAME_ANY_CASE = re.compile(
    rf"\b(?:my name is|my name's|name's|call me){_GAP}{_QUOTE}{_TITLE}{_WORD}", re.IGNORECASE
)
_NAME_IDENTITY = re.compile(rf"\b(?:i'?m|im|i am){_GAP}{_QUOTE}{_TITLE}{_WORD}", re.IGNORECASE)
# After "with", "this is", "my wife" (any party word) and in "Sarah and I", "me and Sarah" the
# word must start with a capital (checked in `_names_given`). Every capitalised word after "with"
# counts, even after "happy with" or "compare ... with": "go with Lisbon" and "go with Tom" look
# the same, so the check refuses when unsure (owner, 3 Dec 2026: "A: tighten and refuse more
# (Recommended)"; register). Over-refusal: #197.
_NAME_CAPITAL = re.compile(
    rf"\b(?:with|this is|me\s+(?:and|&)){_GAP}{_QUOTE}{_TITLE}{_WORD}", re.IGNORECASE
)
_NAME_PARTY = re.compile(
    rf"\b(?:my|our)\s+(?:{'|'.join(sorted(_PARTY_WORDS))}){_GAP}{_QUOTE}{_TITLE}{_WORD}",
    re.IGNORECASE,
)
_NAME_BEFORE_I = re.compile(rf"{_WORD}\s+(?:and|&)\s+(?:[Ii]|me)\b")
# A capitalised word straight after a name is a surname: "Sarah Jones" (one at most).
_SURNAME = re.compile(rf"^\s+{_WORD}")
# Words that start a sentence or a question, never taken as a surname or as the name in "X and I"
# ("Hi I'm Sarah Is it warm?", "Great and I love food"). They stay possible first names after
# "I'm" or "with" (a "Will" or a "May" is real).
_NOT_SURNAMES = _words(
    "is are am was were be can could do does did will would should shall may might must have has "
    "had what where when why how which who whom whose it i you we they he she this that there "
    "yes no great ok okay well then now also so but hi hello hey thanks thank please and or if "
    "just really maybe"
)
_NAME_PAIR = re.compile(rf"\bwith\s+{_WORD}\s+(?:and|&)\s+{_WORD}", re.IGNORECASE)
_NAME_AND = re.compile(rf"^\s*(?:,|and|&)\s+{_TITLE}{_WORD}")


@dataclass(frozen=True)
class _Airports:
    phrases: frozenset[str]
    codes: frozenset[str]


_AIRPORT_STOP = _words(
    "airport airfield airstrip heliport international city east west north south midlands fair "
    "isle isles island islands best land lands end george john papa st upon"
)


@cache
def _airports() -> _Airports:
    """Phrases that name a UK airport: each airport's name (less "Airport" and the like), the town
    it serves, each distinctive word of its name, and each city group's label."""
    raw = json.loads(_DATA.read_text(encoding="utf-8"))
    phrases: set[str] = set()
    for row in raw["airports"]:
        name = _normalise(row["name"])
        phrases.add(re.sub(r"( (airport|airfield|airstrip|heliport))+$", "", name))
        phrases.add(_normalise(re.split(r"[,(]", row["municipality"])[0]))
        phrases.update(w for w in name.split() if len(w) >= 4 and w not in _AIRPORT_STOP)
    phrases.update(_normalise(group["label"]) for group in raw["city_groups"])
    return _Airports(
        phrases=frozenset(p for p in phrases if p),
        codes=frozenset(row["iata"] for row in raw["airports"]),
    )


def _name(word: str) -> set[str]:
    """The word as a name, in the query's normal form: each part of at least two letters
    ("O'Neill" gives "neill", "Anne-Marie" gives "anne" and "marie"). Empty when it is a common
    word ("I'd" is "i", never a name)."""
    parts = _normalise(word).split()
    if not parts or parts[0] in _NOT_NAMES:
        return set()
    # Only a capitalised word keeps every part: "half-Spanish" is "half", never "spanish".
    if not word[:1].isupper():
        parts = parts[:1]
    # "going", "interested": a lower-case word ending so is a verb; "Fred" or "Ahmed" is a name.
    if word[:1].islower() and parts[-1].endswith(("ing", "ed")):
        return set()
    return {p for p in parts if len(p) >= 2 and p not in _NOT_NAMES}


def _names_given(text: str) -> set[str]:
    """Names in one message: the word after "I'm", "my name is", "call me", "with", "this is",
    "me and" or "my <party word>" ("my wife Sarah"), the word before "and I", any more joined by
    "and" or a comma ("with Tom and Ana"), and a capitalised word straight after a name (a
    surname)."""
    text = _invisible_removed(text).translate(_APOSTROPHES)
    names: set[str] = set()
    for pair in _NAME_PAIR.finditer(text):
        names |= _name(pair.group(1)) | _name(pair.group(2))
    for before in _NAME_BEFORE_I.finditer(text):
        word = before.group(1)
        if word[:1].isupper() and _normalise(word) not in _NOT_SURNAMES:
            names |= _name(word)
    for pattern in (_NAME_ANY_CASE, _NAME_IDENTITY, _NAME_CAPITAL, _NAME_PARTY):
        for match in pattern.finditer(text):
            word = match.group(1)
            if pattern in (_NAME_CAPITAL, _NAME_PARTY) and not word[:1].isupper():
                continue
            found = _name(word)
            if not found:
                continue
            names |= found
            rest = text[match.end() :]
            surname = _SURNAME.match(rest)
            if (
                surname
                and surname.group(1)[:1].isupper()
                and _normalise(surname.group(1)) not in _NOT_SURNAMES
            ):
                names |= _name(surname.group(1))
                rest = rest[surname.end() :]
            while (more := _NAME_AND.match(rest)) and (extra := _name(more.group(1))):
                names |= extra
                rest = rest[more.end() :]
    return names


def _is_month_may(original: str) -> bool:
    words = re.findall(r"[A-Za-z0-9']+|[.!?]", original)
    for index, word in enumerate(words):
        if word.casefold() != "may":
            continue
        before = words[index - 1].casefold() if index else ""
        after = words[index + 1] if index + 1 < len(words) else ""
        sentence_start = index == 0 or before in (".", "!", "?")
        # "May" ends its sentence only as a month: the verb always has words after it.
        if before in _BEFORE_MAY or after[:1].isdigit() or after in ("", ".", "!", "?"):
            return True
        if word == "May" and not sentence_start:
            return True
    return False


def _brief_phrases(brief: BriefState) -> dict[Detail, list[str]]:
    phrases: dict[Detail, list[str]] = {"date": [], "airport": [], "trip name": []}
    if brief.when:
        phrases["date"].append(_normalise(brief.when))
    if brief.trip_name:
        phrases["trip name"].append(_normalise(brief.trip_name))
    if brief.origin is not None:
        label = re.sub(r"\([A-Z]{3}\)", "", brief.origin.label)
        label = re.sub(r"^\s*any\s+|\s+airports?\s*$", "", label, flags=re.IGNORECASE)
        phrases["airport"].append(_normalise(label))
        phrases["airport"].extend(code.lower() for code in brief.origin.codes)
    return phrases


def trip_details_in(query: str, brief: BriefState, traveller_messages: Sequence[str]) -> list[str]:
    """The kinds of trip detail the query holds, in a fixed order; empty when it is clean."""
    text = _normalise(query)
    words = set(text.split())
    found: set[Detail] = set()

    if _MONEY.search(query):
        found.add("money")
    if _DIGIT.search(query) or words & _NUMBER_WORDS:
        found.add("number")
    if (
        words & _MONTHS
        or words & _DATE_WORDS
        or any(_has_phrase(text, p) for p in _DATE_PHRASES)
        or _is_month_may(query)
    ):
        found.add("date")
    if (
        words & _DURATION_WORDS
        or any(_DURATION_STEM.match(w) for w in words)
        or any(_has_phrase(text, p) for p in _DURATION_PHRASES)
    ):
        found.add("nights")
    if words & _PARTY_WORDS or _PARTY_PHRASES.search(text):
        found.add("party")
    airports = _airports()
    if any(_has_phrase(text, p) for p in airports.phrases) or any(
        code in airports.codes for code in re.findall(r"\b[A-Z]{3}\b", query)
    ):
        found.add("airport")
    for detail, phrases in _brief_phrases(brief).items():
        if any(_has_phrase(text, p) for p in phrases):
            found.add(detail)

    names = set().union(*(_names_given(m) for m in [*traveller_messages, query]))
    # A name the traveller gave is refused wherever it stands in the query, whatever word comes
    # before it ("accessible to Sarah"). The check never guesses names from capitalised words in
    # the query, so places need no exception. A traveller called Florence asking about Florence is
    # refused: the safe failure, as over-refusal is allowed under INTENT-05 (Codex round 2).
    if names & words:
        found.add("name")
    return [d for d in ORDER if d in found]


class SearchRefused(BaseModel):
    """The search was not run: the query held trip details, or no known trip was bound."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["search_refused"] = "search_refused"
    reason: Literal["trip_details", "no_trip"]
    # The kinds of detail found ("date", "name"...), never the traveller's words.
    details: list[str] = []


_bound: ContextVar[str | None] = ContextVar("layover_search_trip", default=None)


def bound_trip() -> str | None:
    """The trip the server bound for this run, or None."""
    return _bound.get()


@contextmanager
def bind_trip(trip_id: str) -> Iterator[None]:
    """Bind the run's trip on the server, before any tool runs. Tasks started inside the block
    (an in-process MCP server's, for one) see it; nothing a model sends can change it.

    An in-process MCP connection copies the binding when it opens: open it inside this block,
    once per run, and never share it between runs (`app.llm.maf.mcp.mcp_tools`)."""
    token = _bound.set(trip_id)
    try:
        yield
    finally:
        _bound.reset(token)


RawSearch = Callable[[str], Awaitable[WebResults]]


@dataclass(frozen=True)
class WebSearch:
    """`web_search`: the checked search. Its only argument is the query."""

    sessions: async_sessionmaker[AsyncSession]
    raw: RawSearch

    @classmethod
    def with_tavily(
        cls, sessions: async_sessionmaker[AsyncSession], api_key: SecretStr | None
    ) -> WebSearch:
        async def tavily(question: str) -> WebResults:
            return await raw_search(question, api_key=api_key)

        return cls(sessions, tavily)

    async def __call__(self, query: str) -> WebResults | SearchRefused:
        trip_id = bound_trip()
        trip = None
        if trip_id is not None:
            async with self.sessions() as session:
                trip = await load_trip(session, trip_id)
        if trip is None:
            log.info("web_search_refused", reason="no_trip")
            return SearchRefused(reason="no_trip")
        brief = BriefState.from_stored(trip.brief, trip.departure)
        said = [m.text for m in trip.messages if m.role == "traveller"]
        details = trip_details_in(query, brief, said)
        if details:
            log.info("web_search_refused", reason="trip_details", details=details)
            return SearchRefused(reason="trip_details", details=details)
        return await self.raw(query)
