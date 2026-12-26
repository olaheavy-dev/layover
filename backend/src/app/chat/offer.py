"""When to offer a place, and reading the answer (build step 3, spec 6a). No model is called here.

A place joins a trip only after a yes to an offer Layover made: the latest reply's `place_offer`,
a pick in a "Which ...?" question that is the yes, or "use <place>" naming a place offered earlier
in this trip. An offer the traveller ignores lapses.

The offer's words are the owner's (spec 6a.3 and 6a.6). The other wording here is listed in the PR
for the owner's copy review.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal, get_args

from app.brief.travel_time import (
    MONTHS,
    TravelTime,
    month_key,
    passed_key,
    travel_time,
)
from app.contract.chat import TripUpdateValue
from app.contract.facts import FactKind
from app.contract.intent import Departure, Intent
from app.contract.place import TRIP_PLACE_KINDS, PlaceWidget, TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.choices import NOT_YET, ChoiceOption, Choices
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.passages import Passages
from app.contract.widgets.place_offer import PlaceOffer
from app.contract.widgets.web_results import WebResults
from app.tools.airports import Choose, Found, find_departure
from app.tools.folding import fold
from app.tools.place_match import (
    PlaceAsk,
    countries_of,
    list_label,
    listed_place,
    same_place,
)
from app.trips.store import StoredMessage, StoredTrip
from app.trips.stored_widgets import read_stored_widget

MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
# The intents whose message may bring an offer; the last two ask for a plan, so they bring it
# again after "Not yet".
_OFFERING: frozenset[Intent] = frozenset({"destination_facts", "plan_trip", "itinerary"})
PLANNING: frozenset[Intent] = frozenset({"plan_trip", "itinerary"})

# The brief's yes forms, without "confirm": that is the summary's button, never a yes to a place.
_YES = ("yes please", "yes", "that's right", "that is right", "correct")
_NO = ("no", "no thanks", "no thank you", "not yet")
# Ways to say yes that count only as the whole message (commas and a final "." or "!" aside).
_AFTER_YES = (
    "i would",
    "i do",
    "do",
    "of course",
    "definitely",
    "absolutely",
    "go ahead",
    "go on then",
    "let's do it",
    "let's go",
    "please do",
    "that's fine",
    "that's right",
    "that works",
    "that sounds good",
    "thank you very much",
)
_WHOLE_YES = frozenset(
    ["yep", "yeah", "ok", "okay", "sure", "sounds good", "go on then"]
    + [f"yes {more}" for more in _AFTER_YES]
)

# What may follow "yes" and still be a clear yes: polite words, a month or dates, nights, people,
# a budget, and "from" a UK airport or its city. Anything else is not understood, so it is not a
# yes (the owner: a clear yes).
_MONTH = "(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + ")"
_DAY = r"(?:the )?\d{1,2}(?:st|nd|rd|th)?"
_PART = r"(?:(?:early|mid|late)[ -]?)?"
_SINGLE = (
    rf"(?:{_DAY} (?:of )?{_PART}{_MONTH}|{_PART}{_MONTH}(?: {_DAY})?)"
    r"(?: 20\d\d| (?:next|this) year)?"
)
_TO = r" ?(?:to|until|and|or|-) ?"
_NUM = r"(?:\d{1,2}|a|an|one|two|three|four|five|six|seven|eight|nine|ten)"
_DETAILS = (
    r"(?:(?:in|on|from|around|about|during|for|next|this|between|sometime) )*"
    rf"(?:{_DAY}{_TO})?{_SINGLE}(?:{_TO}(?:{_SINGLE}|{_DAY}))?",
    rf"(?:for )?{_NUM} (?:nights?|weeks?|days?)|(?:for )?a (?:weekend|fortnight)",
    rf"with (?:my|our) (?:{_NUM} )?(?:kids?|children|child)",
    r"(?:with )?(?:me and )?my (?:wife|husband|partner)",
    rf"(?:for )?(?:the )?(?:{_NUM} )?(?:adults?|children|child|kids?|people|of us)",
    rf"for {_NUM}|just me",
    r"(?:(?:with )?(?:a |our )?(?:total )?budget (?:is |of )?)?(?:about |around |under |up to )?"
    r"(?:£ ?\d[\d,]*(?:\.\d\d)?k?|\d[\d,]* pounds)"
    r"(?: (?:in total|total|budget|for (?:both|all|us)))?",
)
_DETAIL = re.compile(rf"(?:{'|'.join(_DETAILS)})(?![\w'])")
_POLITE = re.compile(
    r"(?:please|thanks|thank you|that's great|that is great|great|perfect|lovely|sounds good"
    r"|okay|ok|sure|and|but|also|we are|we're)(?![\w'])"
)
# An unclear yes may still say when. It is read as doubt alone, as doubt and one date, or as
# something else; every word has to be accounted for. A denial is doubt only on its own: beside
# a date it could mean that date is out.
_DOUBT = re.compile(r"(?:yes|maybe|perhaps|possibly|probably|or|i think|i guess|hmm+|um+)(?![\w'])")
_DENIAL = re.compile(r"(?:i'm not sure|not sure|not|no|so)(?![\w'])")
_DATE = re.compile(rf"(?:{_DETAILS[0]})(?![\w'])")
_MARKS = re.compile(r"[?\u00bf\uff1f\u203d\u2047\u2048\u2049\u2026]|(?<!\S)-(?!\S)")
# For asking whether words hold a date at all: the day only decides which year a month means.
_ANY_DAY = date(2000, 1, 1)
_FROM = re.compile(r"(?:(?:flying|leaving) )?from ")
# What Layover says when it needs a town. `_asked_about` reads them back from a stored reply.
# Said alone to a question on a trip that has its place: these ask for no town (code does not
# read the next message as one), but a town that follows still leads back to the question (#451).
MANY_NAMED_TEXT = "Layover has many places called {name}. Say the name and the country together."
ASK_ONE_TEXT = "Ask about one place at a time."
NO_SUCH_PLACE_TEXT = "Layover can't find that place."
WHICH_TOWN_TEXT = "Which town in {name} should this trip be about? You can also say “{out}”."
UNKNOWN_TEXT = "Layover can't find that place. Try a larger town nearby, or say “{out}”."
# The words replies saved before 24 Dec 2026 hold (#465): they are still read back.
_OLD_UNKNOWN_TEXT = (
    "Layover doesn't have that place. Tell Layover a larger town nearby, or say “{out}”."
)
MORE_PLACES_TEXT = "Name one place at a time, or say “{out}”."
TOO_MANY_TEXT = (
    "Layover has many places called {name}. Say the name and the country together, or say “{out}”."
)
_WHICH_TOWN, _MORE_PLACES, _TOO_MANY, _MANY_NAMED = (
    re.compile(re.escape(text.split("{out}")[0]).replace(r"\{name\}", "(.+?)"))
    for text in (WHICH_TOWN_TEXT, MORE_PLACES_TEXT, TOO_MANY_TEXT, MANY_NAMED_TEXT)
)


def _answered_in_words(reply: str) -> bool:
    """Whether a reply is one of those said alone, above."""
    return reply in (ASK_ONE_TEXT, NO_SUCH_PLACE_TEXT) or bool(_MANY_NAMED.fullmatch(reply))


_UNKNOWN = re.compile(
    "|".join(re.escape(text.split("{out}")[0]) for text in (UNKNOWN_TEXT, _OLD_UNKNOWN_TEXT))
)
_PUNCTUATION = re.compile(r"(?<!\d)[,.]|[,.](?!\d)|[!;:\u2013\u2014]")
_WORD = re.compile(r"[\w'\u2019]+")


@dataclass(frozen=True)
class Answer:
    kind: Literal["yes", "no"]
    rest: str | None = None  # what followed a "yes", for the brief agent


def told_apart(place: TripPlace, other: TripPlace | None) -> str:
    """The place's name, with its country when `other` is another place of the same name (owner,
    24 Dec 2026: "Add the countries")."""
    if other is None or fold(place.name) != fold(other.name) or same_place(place, other):
        return place.name
    if place.country == other.country:  # it would tell nothing (Aracoiaba and Araçoiaba)
        return place.name
    return f"{place.name}, {place.country}"


def offer_for(place: TripPlace, current: TripPlace | None) -> PlaceOffer:
    question, yes, no, replaces = (
        f"Plan this trip around {place.name}?",
        f"Yes, use {place.name}",
        NOT_YET,
        None,
    )
    if current is not None:
        old, new = told_apart(current, place), told_apart(place, current)
        question = f"Change this trip from {old} to {new}?"
        yes, no, replaces = f"Yes, change to {new}", f"Keep {old}", current.name
    return PlaceOffer(
        kind="place_offer",
        state="filled",
        sources=[],
        place=place,
        replaces=replaces,
        question=question,
        yes_label=yes,
        no_label=no,
    )


def should_offer(
    place: TripPlace, current: TripPlace | None, declined: Sequence[str], intent: Intent
) -> bool:
    """Not for the trip's own place. After "Not yet", only when the traveller asks for a plan."""
    if place.kind not in TRIP_PLACE_KINDS or intent not in _OFFERING:
        return False
    if current is not None and same_place(place, current):
        return False
    return place.id not in declined or intent in PLANNING


def _latest_reply(messages: Sequence[StoredMessage]) -> list[Widget]:
    for message in reversed(messages):
        if message.role == "layover":
            return [read_stored_widget(raw) for raw in message.widgets]
    return []


def pending_offer(messages: Sequence[StoredMessage]) -> PlaceOffer | None:
    """The offer still waiting: the one in Layover's latest reply only."""
    return next((w for w in _latest_reply(messages) if isinstance(w, PlaceOffer)), None)


def pending_places(messages: Sequence[StoredMessage]) -> Choices | None:
    """The "which place?" question still waiting, in Layover's latest reply only."""
    for widget in _latest_reply(messages):
        if isinstance(widget, Choices) and any(o.place for o in widget.options or []):
            return widget
    return None


def answered_place(messages: Sequence[StoredMessage]) -> TripPlace | None:
    """The place Layover's latest reply was about, by the ID on its cards: facts, or what it
    did not know about one place."""
    for widget in _latest_reply(messages):
        if isinstance(widget, PlaceWidget | NotKnown) and widget.about is not None:
            return listed_place(widget.about.id, widget.about.country)
    return None


def offered_places(messages: Sequence[StoredMessage]) -> tuple[TripPlace, ...]:
    """Every place Layover has offered in this trip, for "use <place>" later."""
    found: dict[tuple[str, str], TripPlace] = {}
    for message in messages:
        if message.role == "layover":
            add_offered(found, message)
    return tuple(found.values())


def add_offered(found: dict[tuple[str, str], TripPlace], reply: StoredMessage) -> None:
    """Add to `found`, by ID and country, the places one of Layover's replies offered."""
    for widget in (read_stored_widget(raw) for raw in reply.widgets):
        if isinstance(widget, PlaceOffer) and widget.place is not None:
            found[widget.place.id, widget.place.country] = widget.place
        elif isinstance(widget, Choices):
            offered = (o.place for o in widget.options or [] if o.place)
            found.update({(p.id, p.country): p for p in offered})


@dataclass(frozen=True)
class PlaceState:
    """What a trip holds about its place when a message arrives."""

    current: TripPlace | None = None
    declined: tuple[str, ...] = ()
    offer: PlaceOffer | None = None
    choices: Choices | None = None  # an open "which place?"
    asked_town: bool = False  # Layover's last reply asked for a town
    offered: tuple[TripPlace, ...] = ()
    answered: TripPlace | None = None  # the place Layover's latest reply gave facts about
    # The traveller's message that the open offer, "which place?" or "which town?" answered,
    # and the same message when it was about planning (only then is a departure read from it).
    asked_about: str | None = None
    asked_within: frozenset[str] | None = None  # the countries a town was asked for in
    planned_in: str | None = None
    doubts: tuple[Doubted, ...] = ()  # the unclear yeses that said more than doubt, newest first
    airports: tuple[Departure, ...] = ()  # an airport question still unanswered
    # The latest reply, when it was words said alone, and the question it answered. Kept apart
    # from `asked_about`, which gives a month to whatever place is agreed next.
    in_words: tuple[str, str] | None = None

    @classmethod
    def from_stored(
        cls,
        messages: Sequence[StoredMessage],
        current: TripPlace | None,
        declined: tuple[str, ...],
        asked_town: bool,
    ) -> PlaceState:
        offer = pending_offer(messages)
        choices = pending_places(messages)
        asked_about, planning, within, doubts = (
            _asked_about(messages) if offer or choices or asked_town else (None, False, None, ())
        )
        return cls(
            current=current,
            declined=declined,
            offer=offer,
            choices=choices,
            asked_town=asked_town,
            offered=offered_places(messages),
            answered=answered_place(messages),
            asked_about=asked_about,
            asked_within=within,
            planned_in=asked_about if planning else None,
            doubts=doubts,
            in_words=_said_in_words(messages),
        )


def _said_in_words(messages: Sequence[StoredMessage]) -> tuple[str, str] | None:
    reply = next((m.text for m in reversed(messages) if m.role == "layover"), "")
    if not _answered_in_words(reply):
        return None
    question = _asked_about(messages)[0]
    return None if question is None else (reply, question)


def earlier_question(text: str, places: PlaceState) -> str | None:
    """The question a town named now is still asking about, after a reply in words alone; None
    for another town than the one asked about, or a message with its own month."""
    if places.in_words is None:
        return None
    reply, question = places.in_words
    return question if _town_reply(text, reply, "", question)[0] else None


def asked_a_town(reply: str) -> bool:
    """Whether a reply's words ask for a town."""
    texts = (_WHICH_TOWN, _UNKNOWN, _MORE_PLACES, _TOO_MANY)
    return any(asked.search(reply) for asked in texts)


def town_asks(text: str) -> list[PlaceAsk]:
    """A reply to "which town?" as a name, with its country when written "Name, Country" or
    "Name in Country"."""
    parts = re.split(r",| in ", text.strip().rstrip(".!?"), maxsplit=1)
    if any(len(part) > 100 for part in parts):
        return []
    return [PlaceAsk(name=parts[0], country=parts[1] if len(parts) > 1 else None)]


def _asked_about(
    messages: Sequence[StoredMessage],
) -> tuple[str | None, bool, frozenset[str] | None, tuple[Doubted, ...]]:
    """The traveller's message that led to the latest reply, whether it was about planning, the
    countries it was narrowed to, and the unclear yeses on the way that said more than doubt,
    newest first (no brief agent reads those). Only an answer leads back to the message before it:
    a pick from "which place?", a town after "which town?", or an unclear yes that was shown the
    same offer again. A reply to a question holds a `not_known` card, a fact's card or a "Which
    ... do you mean?"; a reply to a planning message never does."""
    replies = [i for i, m in enumerate(messages) if m.role == "layover"]
    if not replies:
        return None, False, None, ()
    at = len(replies) - 1
    within: frozenset[str] | None = None
    doubts: list[Doubted] = []
    while True:
        end = replies[at]
        earlier_at = replies[at - 1] if at else -1
        text = _said_before(messages, end)
        if at == 0 or text is None:
            break
        before = [messages[earlier_at]]
        choices = pending_places(before)
        picked = choices is not None and pick_place(text, choices) is not None
        offer, earlier = pending_offer([messages[end]]), pending_offer(before)
        unclear = (
            offer is not None
            and earlier is not None
            and earlier.place == offer.place
            and leads_with_yes(text)
            and read_answer(text, earlier) is None
        )
        if unclear and (read := read_doubt(text)).kind != "nothing":
            doubts.append(read)
        if not (picked or unclear):
            asked = _said_before(messages, earlier_at) or ""
            town, countries = _town_reply(text, before[0].text, messages[end].text, asked)
            if not town:
                break
            if countries is not None:
                within = countries if within is None else within & countries
        at -= 1
    planning = not any(answers_a_question(w) for w in _latest_reply([messages[end]]))
    return text, planning, within, tuple(doubts)


def _said_before(messages: Sequence[StoredMessage], end: int) -> str | None:
    """The traveller's last message before the one at `end`."""
    found = (messages[i].text for i in range(end - 1, -1, -1) if messages[i].role == "traveller")
    return next(found, None)


def _named_in(question: str, name: str) -> bool:
    """Whether a question names a town or a country, as whole words."""
    return f" {fold(name)} " in f" {fold(question)} "


def answers_a_question(widget: Widget) -> bool:
    """Whether a widget only comes with the answer to a question about a place."""
    if isinstance(widget, NotKnown | Passages | WebResults) or widget.kind in get_args(FactKind):
        return True
    places = isinstance(widget, Choices) and any(o.place for o in widget.options or [])
    return places and not widget.sets_place  # type: ignore[union-attr]


def _town_reply(
    text: str, question: str, reply: str, earlier: str
) -> tuple[bool, frozenset[str] | None]:
    """Whether `text` answers the town that `question` asked for, and is not a new message; and
    the countries the question was about. `earlier` is the traveller's message that `question`
    replied to, and `reply` Layover's answer to `text`. A message with a month or date of its own
    never leads back: that one wins."""
    which = _WHICH_TOWN.search(question)
    many = _TOO_MANY.search(question) or _MANY_NAMED.search(question)
    if not (asked_a_town(question) or _answered_in_words(question)):
        return False, None
    if travel_time(text, _ANY_DAY) is not None:
        return False, None
    asks = town_asks(text)
    if not asks:
        return False, None
    name = asks[0].name
    asked = frozenset[str]()
    if which:
        for one in re.split(r", | or ", which[1]):
            asked |= countries_of(PlaceAsk(name=one))
    # "One place at a time" is about places the traveller named: another one is a new question.
    # Named only by its country, it counts in the countries named: a town's name can be shared.
    named = None
    if question == ASK_ONE_TEXT and not _named_in(earlier, asks[0].name):
        named = frozenset(c for c in countries_of(asks[0]) if _named_in(earlier, c))
        if not named:
            return False, None
    found = countries_of(asks[0])
    if many and fold(name) != fold(many[1]):
        return False, None
    if found:
        return (not which or bool(found & asked)), (asked if which else named)
    # A name the list doesn't have, asked for again: a bare name such as "Sorrento", not a
    # sentence.
    words = name.split()
    bare = 0 < len(words) <= 3 and not any(w[0].islower() for w in words) and "?" not in text
    unknown = reply == NO_SUCH_PLACE_TEXT or bool(_UNKNOWN.search(reply))
    return bare and unknown, (asked if which else None)


def which_place(places: Sequence[TripPlace], sets_place: bool) -> Choices:
    """ "Which Barcelona?". With `sets_place` the pick is the yes, and "Not yet" is offered."""
    names = {place.name for place in places}
    what = next(iter(names)) if len(names) == 1 else "place"
    ids = [p.id for p in places]
    options = [
        ChoiceOption(
            label=f"{p.name}, {p.country}",
            # Each option needs its own value: one ID in two countries also names the country.
            value=f"{p.id}:{p.country}" if ids.count(p.id) > 1 else p.id,
            place=p,
        )
        for p in places
    ]
    if sets_place:
        options.append(ChoiceOption(label=NOT_YET, value="not_yet"))
    return Choices(
        kind="choices",
        state="filled",
        question=(
            f"Which {what} should this trip be about?"
            if sets_place
            else f"Which {what} do you mean?"
        ),
        options=options,
        sets_place=sets_place,
        sources=[list_label()],
    )


def pick_place(text: str, choices: Choices) -> ChoiceOption | None:
    """A typed or tapped answer to "which place?": the label (what a tap sends), or a country or
    name only one option has, or a "no" where "Not yet" is offered."""
    options = choices.options or []
    # A tap sends the label as written, whatever symbols the place's name has.
    for option in options:
        if text.strip() == option.label:
            return option
    if _doubtful(text):
        return None
    words = fold(text)
    for option in options:
        # The label, or "Name in Country", as `town_asks` reads it.
        named_in = fold(f"{option.place.name} in {option.place.country}") if option.place else None
        if words in (fold(option.label), named_in):
            return option
    if choices.sets_place and words in _NO:
        return next(o for o in options if o.place is None)
    for part in ("country", "name"):
        found = [o for o in options if o.place and words == fold(getattr(o.place, part))]
        if len(found) == 1:
            return found[0]
    return None


def _understood(rest: str) -> bool | None:
    """Whether what follows a "yes" is all safe: None when it is not, else whether it says
    anything for the brief (polite words alone say nothing)."""
    # Punctuation goes, but not the comma or point inside a figure ("£1,500").
    spaced = _PUNCTUATION.sub(" ", rest.casefold())
    words = " ".join(spaced.split())
    words = words.replace("\u2019", "'")
    if words.endswith("but"):
        return None
    at, detail = 0, False
    while at < len(words):
        if words[at] == " ":
            at += 1
        elif found := _DETAIL.match(words, at):
            at, detail = found.end(), True
        elif found := _POLITE.match(words, at):
            at = found.end()
        elif (end := _departure_end(words, at)) is not None:
            at, detail = end, True
        else:
            return None
    return detail


def _departure_end(words: str, at: int) -> int | None:
    """Where "from <UK airport or its city>" starting at `at` ends; None when it isn't one."""
    start = _FROM.match(words, at)
    if start is None:
        return None
    named = words[start.end() :].split()[:3]
    for length in range(len(named), 0, -1):
        phrase = " ".join(named[:length])
        if isinstance(find_departure(phrase), Found | Choose):
            return start.end() + len(phrase)
    return None


@dataclass(frozen=True)
class Doubted:
    """What an unclear yes says about when: "nothing", one "date" (in `date`), or "other"."""

    kind: Literal["nothing", "date", "other"]
    date: str | None = None
    text: str = ""


def read_doubt(text: str) -> Doubted:
    """Read an unclear yes by the words it may hold, never by the words it may not."""
    plain = "".join(c for c in unicodedata.normalize("NFC", text) if not _is_symbol(c))
    spaced = _PUNCTUATION.sub(" ", _MARKS.sub(" ", plain.casefold().replace("\u2019", "'")))
    words = " ".join(spaced.split())
    at, dates, denial = 0, list[str](), False
    while at < len(words):
        if words[at] == " ":
            at += 1
        elif found := _DENIAL.match(words, at):
            at, denial = found.end(), True
        elif found := _DOUBT.match(words, at):
            at = found.end()
        elif found := _DATE.match(words, at):
            at = found.end()
            dates.append(found.group())
        else:
            return Doubted("other", text=text)
    if not dates:
        return Doubted("nothing")
    # One date, with no symbol ("June \u274c") or denial that could take it back.
    said = dates[0]
    if len(dates) > 1 or denial or plain != unicodedata.normalize("NFC", text):
        return Doubted("other", text=text)
    if " or " in f" {said} " or travel_time(said, _ANY_DAY) is None:
        return Doubted("other", text=text)
    return Doubted("date", said)


def leads_with_yes(text: str) -> bool:
    return _said(text).split(" ")[0] == "yes"


def _is_symbol(char: str) -> bool:
    """Not a letter, number, space or punctuation mark, "£" aside: an emoji or "+"."""
    return not (char == "\u00a3" or char.isspace() or unicodedata.category(char)[0] in "LNP")


def _doubtful(text: str) -> bool:
    """A question mark, or a symbol that isn't "£" or ordinary punctuation (an emoji, "+"):
    the message is never read as a yes."""
    return any(
        char in "?\u00bf\uff1f\u203d\u2047\u2048\u2049" or _is_symbol(char)
        for char in unicodedata.normalize("NFC", text)
    )


def _is_whole_yes(text: str, offer: PlaceOffer) -> bool:
    said = text.casefold().replace("\u2019", "'").replace(",", " ").strip().rstrip(".!")
    said = " ".join(said.split())
    if said in _WHOLE_YES:
        return True
    if offer.place is None:
        return False
    # With the offered place's own name only.
    named = re.fullmatch(r"yes (?:to (.+)|(.+?) please|(.+))", said)
    name = fold(offer.place.name)
    return named is not None and any(fold(part) == name for part in named.groups() if part)


def read_answer(text: str, offer: PlaceOffer) -> Answer | None:
    """Yes, no, or None when the message does not clearly answer the offer. "Yes" followed by
    more words is a yes only when all of them are understood; they then go to the brief."""
    # A tap sends the label as written, whatever symbols the place's name has.
    if text.strip() == offer.yes_label:
        return Answer("yes")
    if text.strip() == offer.no_label:
        return Answer("no")
    words = [(m.group().casefold().replace("\u2019", "'"), m.end()) for m in _WORD.finditer(text)]
    said = " ".join(word for word, _ in words)
    # On a swap the short form is read too: "Keep Jerusalem" where the button names the country.
    keep = _said(f"Keep {offer.replaces}") if offer.replaces else ""
    if said in _NO or said in (_said(offer.no_label or ""), keep):
        return Answer("no")
    if _doubtful(text):
        return None
    if _is_whole_yes(text, offer):
        return Answer("yes")
    short = ""
    if offer.replaces and offer.place is not None:
        short = _said(f"Yes, change to {offer.place.name}")
    for yes in (_said(offer.yes_label or ""), *([short] if short else []), *_YES):
        if said == yes:
            return Answer("yes")
        count = len(yes.split())
        # Only "yes" may be followed by more words.
        if yes.startswith("yes") and said.startswith(f"{yes} "):
            rest = text[words[count - 1][1] :].lstrip(" ,.!:;-\u2013\u2014").strip()
            says_something = _understood(rest)
            if says_something is None:
                return None
            return Answer("yes", rest if says_something else None)
    return None


def _said(text: str) -> str:
    return " ".join(m.group().casefold().replace("\u2019", "'") for m in _WORD.finditer(text))


@dataclass(frozen=True)
class Named:
    """ "use Lisbon" or "change to Porto" typed, naming a place Layover has offered."""

    place: TripPlace
    said_yes: bool  # "Yes, use Lisbon": the label of an offer's button
    use: bool  # "use", not "change to"


def named_place(text: str, places: Sequence[TripPlace]) -> Named | None:
    """The one offered place a message names that way, or None."""
    # A button's words, which name the country where two places share the name.
    tapped = any(
        text.strip() in (f"Yes, use {name}", f"Yes, change to {name}")
        for place in places
        for name in (place.name, f"{place.name}, {place.country}")
    )
    if not tapped and _doubtful(text):
        return None
    found = re.fullmatch(r"(yes )?(use|change to) (.+)", fold(text))
    if found is None:
        return None
    named = [
        place
        for place in places
        if found[3] in (fold(place.name), fold(f"{place.name}, {place.country}"))
    ]
    # One place offered before and after it moved country is one place; Jerusalem's two are not.
    if not named or not all(same_place(named[-1], place) for place in named):
        return None
    return Named(named[-1], found[1] is not None, found[2] == "use")


def month_text(when: TravelTime) -> str:
    return f"{MONTH_NAMES[when.month - 1]} {when.year}"


def when_text(when: TravelTime) -> str:
    """A travel time written so that `travel_time` reads it back the same."""
    if not when.dates_set:
        return month_text(when)
    first = f"{when.day.day} {MONTH_NAMES[when.day.month - 1]} {when.day.year}"
    if when.last_day is None:
        return first
    last = when.last_day
    return f"{first} to {last.day} {MONTH_NAMES[last.month - 1]} {last.year}"


def trip_name(place: TripPlace, when: TravelTime | None) -> str:
    """The place, then the place and month once the traveller gives dates (register, 20 Nov)."""
    return place.name if when is None else f"{place.name}, {month_text(when)}"


def trip_state(trip: StoredTrip | None, today: date) -> TripUpdateValue:
    """The trip's place, name and travel month as they are now (nothing, for no trip yet)."""
    if trip is None:
        return TripUpdateValue(place=None, name=None, month_key=None, passed_key=None)
    when = trip.brief.when if trip.brief else None
    name = trip.brief.trip_name if trip.brief else None
    return TripUpdateValue(
        place=trip.place,
        name=name or (trip.place.name if trip.place else None),
        month_key=month_key(travel_time(when, today)),
        passed_key=passed_key(when, today),
    )
