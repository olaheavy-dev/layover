"""The supervisor's place steps (build step 3, spec 6a): what an answer about a place does, and
what a message that names a place adds to Layover's reply. No model is called here, except to read
what follows a "yes" for the brief.

Layover asks one question at a time. An offer, a "which place?" or "which town?" takes the place
of the brief's next question, and the brief's summary waits until it is asked for again, so a
"yes" only ever answers the latest question.

The wording is listed in the PR for the owner's copy review.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Literal

from app.agents import brief as brief_agent
from app.agents.side_lines import is_side_line
from app.brief.state import BriefState, Extracted, next_step
from app.brief.travel_time import TravelTime, months_named, travel_time
from app.chat.offer import (
    ASK_ONE_TEXT,
    MANY_NAMED_TEXT,
    MORE_PLACES_TEXT,
    PLANNING,
    TOO_MANY_TEXT,
    UNKNOWN_TEXT,
    WHICH_TOWN_TEXT,
    Doubted,
    PlaceState,
    add_offered,
    asked_a_town,
    month_text,
    named_place,
    offer_for,
    pending_offer,
    pending_places,
    pick_place,
    read_answer,
    should_offer,
    told_apart,
    town_asks,
    trip_name,
    when_text,
    which_place,
)
from app.chat.offer import NO_SUCH_PLACE_TEXT as NO_SUCH_PLACE_TEXT
from app.chat.offer import WHICH_PLACE_TEXT as WHICH_PLACE_TEXT
from app.contract.intent import Departure, Intent
from app.contract.place import TRIP_PLACE_KINDS, TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.choices import MAX_PLACES, Choices
from app.contract.widgets.not_known import NotKnown
from app.sources.fcdo_pages import advice_page, known_name
from app.sources.time_difference import is_uk
from app.tools.airports import (
    Choose,
    DepartureMatch,
    Found,
    NoMatch,
    NotUK,
    find_departure,
)
from app.tools.folding import fold
from app.tools.place_match import (
    Matched,
    MorePlaces,
    NoPlace,
    OnePlace,
    PlaceAsk,
    SeveralPlaces,
    TooManyPlaces,
    WhichTown,
    about_place,
    could_mean,
    meanings,
    place_order,
    same_place,
    trip_place,
)
from app.tools.place_match import match as match_places
from app.tools.place_match import places as list_places
from app.tools.search_query import NotSearchable, SearchQuery, build_query
from app.tools.search_topics import TOPICS
from app.trips.store import StoredMessage
from app.trips.stored_widgets import read_stored_widget
from app.widget_roles import answers_a_question

ExtractFn = Callable[[str, BriefState, str | None], Awaitable[Extracted]]
# Answers the question asked before a pick named its place.
AnswerFn = Callable[[TripPlace], Awaitable["Reply"]]

SET_TEXT = "Your trip is now about {name}."
ALREADY_TEXT = "Your trip is already about {name}."
MONTH_TEXT = "Layover is using {month}."
KEPT_TEXT = "{name}'s cards are kept if you go back."
# Between two places of one name, `{name}` carries its country (owner, 24 Dec 2026, #287).
KEPT_SAME_NAME_TEXT = "The cards for {name} are kept if you go back."
NOT_YET_TEXT = "No problem. Say {use} at any time to plan the trip around it."
NOT_YET_SAME_NAME_TEXT = "No problem. Ask to plan a trip to {name} whenever you like."
STAYS_TEXT = "Your trip stays about {name}."
CHANGE_LATER_TEXT = "Say {use} at any time to change it."
CARRY_ON_TEXT = "Carrying on without a place."
CARRY_ON = "carry on without a place"
_CARRY_ON_WORDS = frozenset(
    {"carry on without a place", "carry on", "no", "no thanks", "not yet", "skip"}
)


@dataclass(frozen=True)
class Reply:
    """Layover's answer: its words, its widgets, and what to keep (None or empty: unchanged)."""

    text: str
    widgets: list[Widget] = field(default_factory=list)
    brief: BriefState | None = None
    set_place: TripPlace | None = None
    declined: tuple[str, ...] = ()
    ask_town: bool = False  # the next message is read as a town first
    checked: tuple[str, ...] = ()  # what was looked up to answer, one line each


# A question about a place that Layover answers in words still holds a card, so that it reads
# back as a question: what the traveller says next leads back to it, month and all.
WHICH_CARD = NotKnown(
    kind="not_known",
    state="not_known",
    sources=[],
    missing="Which place you mean",
    reason="Layover needs one place to look it up",
    instead="Name a town and its country",
)


def which_reply(text: str) -> Reply:
    return Reply(text, [WHICH_CARD])


def _said_twice(reply: Reply, question: Question) -> bool:
    """Whether the question that asks for a town already says what the reply's words say."""
    cards = (w for w in reply.widgets if isinstance(w, NotKnown))
    # By what is missing: an advice question's card also carries the official link.
    if not question.ask_town or all(w.missing != WHICH_CARD.missing for w in cards):
        return False
    if reply.text == ASK_ONE_TEXT:
        return question.text.startswith(MORE_PLACES_TEXT.split("{out}")[0])
    return question.text.startswith(reply.text.removesuffix("."))


@dataclass(frozen=True)
class PlaceAnswer:
    """A message code can read by itself as being about the place."""

    # "again": not a clear yes, so the offer for `place` is shown and nothing is written.
    kind: Literal["yes", "no", "name", "again", "carry_on", "town"]
    place: TripPlace | None = None
    rest: str | None = None
    refused: tuple[TripPlace, ...] = ()  # "no": the places not wanted
    town: Matched | None = None


def town_answer(text: str, places: PlaceState, today: date) -> PlaceAnswer | None:
    """The reply to "which town?", when code can read it; None leaves it to the classifier."""
    words = fold(text)
    keep = f"keep {fold(places.current.name)}" if places.current else None
    if words in _CARRY_ON_WORDS or words == keep:
        return PlaceAnswer("carry_on")
    if travel_time(text, today) is not None:
        return None
    found = match_places(town_asks(text))
    return None if isinstance(found, NoPlace) else PlaceAnswer("town", town=found)


def _after_from(name: str, text: str) -> bool:
    """Whether a UK airport's place is written straight after "from"."""
    return f" from {fold(name)} " in f" {fold(text)} " and not isinstance(
        find_departure(name), NoMatch | NotUK
    )


def destinations(asks: Sequence[PlaceAsk], text: str) -> list[PlaceAsk]:
    """A question's places, without a UK airport's place written after "from"."""
    return [ask for ask in asks if not _after_from(ask.name, text)]


def _page_key(place: TripPlace) -> str:
    """Which travel advice a place takes: its GOV.UK page, the UK's none, or no page."""
    if is_uk(place):
        return "uk"
    page = advice_page(place)
    return "none" if page is None else page.slug


def _best(name: str, places: Sequence[TripPlace]) -> TripPlace:
    """Of the places that take one page, the one to name: the country, then the name asked."""
    return min(
        places,
        key=lambda place: (
            place.kind != "country",
            fold(place.name) != name,
            place.kind not in TRIP_PLACE_KINDS,
            place.country,
            place.id,
        ),
    )


def _reviewed(ask: PlaceAsk) -> PlaceAsk | None:
    """A reviewed name read as its own country ("Holland"), or as the country the traveller gave
    with it ("Kashmir, India"). None when only a question can settle it."""
    known = known_name(fold(ask.name))
    if known is None:
        return ask
    if ask.country is None:
        return None if known.country is None else PlaceAsk(name=known.country)
    return ask if meanings(ask) else PlaceAsk(name=ask.country)


def _advice_meant(ask: PlaceAsk, current: TripPlace | None) -> TripPlace | Reply | None:
    """For an entry or safety question, the place a name means: regions and countries count with
    the towns, and names on more than one GOV.UK page are asked about, never guessed, unless a
    region or a country among them is on the trip's own page. None leaves the name to the usual
    matching, which also says when the list doesn't have it."""
    name = fold(ask.name)
    read = _reviewed(ask)
    if read is None:
        return which_reply(WHICH_PLACE_TEXT)
    found = [about_place(listed) for listed in meanings(read)]
    if not found:
        return None
    if current is not None:
        if any(same_place(current, place) for place in found):
            return current
        here = _page_key(current)
        # Never a town: a New York trip does not make "Paris" the one in the USA.
        there = [
            place
            for place in found
            if place.kind in ("country", "region") and _page_key(place) == here
        ]
        if here != "none" and there:
            return _best(name, there)
    pages: dict[str, list[TripPlace]] = {}
    for place in found:
        pages.setdefault(_page_key(place), []).append(place)
    chosen = sorted(
        (_best(name, held) for held in pages.values()),
        key=lambda p: place_order(p.id, p.country, p.name),
    )
    if len(chosen) == 1:
        return chosen[0]
    if len(chosen) > MAX_PLACES:
        own = next((p.name for p in chosen if fold(p.name) == name), chosen[0].name)
        return which_reply(MANY_NAMED_TEXT.format(name=own))
    return Reply("", [which_place(chosen, sets_place=False)])


def _country_named(ask: PlaceAsk) -> TripPlace | None:
    """The country `ask` names, when the list reads it as one ("India", "USA")."""
    read = _reviewed(ask)
    if read is None or read.country is not None:
        return None
    match match_places([read]):
        case OnePlace(place=listed) if listed.kind == "country" or listed.name == listed.country:
            return about_place(listed)
    return None


def _plain_words(text: str) -> str:
    """Without case, accents or extra spaces."""
    letters = unicodedata.normalize("NFKD", text.replace("\u2019", "'"))
    return " ".join("".join(c for c in letters if not unicodedata.combining(c)).casefold().split())


def _joined(name: str, country: str, message: str) -> bool:
    """Whether the traveller's own words put `name` in `country`: "Goa in India", "Goa, India",
    "Goa (India)", "Goa India", "India's Goa". A name the message does not hold as written is not
    joined, and nor is "Paris or the USA"."""
    town, land = re.escape(_plain_words(name)), re.escape(_plain_words(country))
    between = r"(?: ?, ?| ?\( ?| in (?:the )?| )"
    said = rf"(?<!\w)(?:{town}{between}{land}|{land}'s {town})(?!\w)"
    return re.search(said, _plain_words(message)) is not None


def _all_meant(
    asks: Sequence[PlaceAsk], current: TripPlace | None, message: str
) -> TripPlace | Reply | None:
    """Two or more names in an entry or safety question: each is worked out as one name is, and
    a name the message joins to a country means its listing there ("Goa in India"). One page is
    quoted only when every name leads to it; otherwise one place at a time."""
    meant = [_advice_meant(ask, current) for ask in asks]
    countries = [_country_named(ask) for ask in asks]
    for n, ask in enumerate(asks):
        if ask.country is not None:
            continue
        for m, country in enumerate(countries):
            if m == n or country is None or not _joined(ask.name, asks[m].name, message):
                continue
            narrowed = PlaceAsk(name=ask.name, country=country.country)
            known = known_name(fold(ask.name))
            # "Kashmir, India": a name with no country of its own takes the one joined to it.
            if meanings(narrowed) or (known is not None and not known.country):
                meant[n], meant[m] = _advice_meant(narrowed, current), country
                break
    if all(one is None for one in meant):
        return None
    places = [one for one in meant if isinstance(one, TripPlace)]
    if len(places) == len(meant) and len({_page_key(place) for place in places}) == 1:
        return next((place for place in places if place.kind != "country"), places[0])
    return which_reply(ASK_ONE_TEXT)


def another_page(asks: Sequence[PlaceAsk], current: TripPlace | None, target: object) -> bool:
    """Whether the question about the place, after an entry or safety answer, would offer
    somewhere the answer was not about. With two or more names it always might."""
    if len(asks) > 1:
        return True
    if not asks or _advice_meant(asks[0], current) is None:
        return False
    if not isinstance(target, TripPlace):
        return True
    found = match_places(asks)
    return not (
        isinstance(found, OnePlace) and _page_key(about_place(found.place)) == _page_key(target)
    )


def same_advice(one: TripPlace, other: TripPlace) -> bool:
    return _page_key(one) == _page_key(other)


def asked_place(
    asks: Sequence[PlaceAsk], places: PlaceState, *, advice: bool = False, message: str = ""
) -> TripPlace | Reply:
    """The place a side question is about: the one it names, else the one the latest reply
    answered about, else the trip's. A `Reply` when
    Layover can't tell, or doesn't have the place: it never answers about another one."""
    current = places.current
    if current is not None and len(asks) == 1 and could_mean(asks[0], current):
        return current
    named = [ask for ask in asks if fold(ask.name)]
    if advice and named:
        meant = (
            _advice_meant(named[0], current)
            if len(named) == 1
            else _all_meant(named, current, message)
        )
        if meant is not None:
            return meant
    match match_places(asks):
        case OnePlace(place=listed):
            return about_place(listed)
        case SeveralPlaces(places=found):
            if current is not None and any(same_place(current, about_place(p)) for p in found):
                return current
            return Reply("", [which_place([about_place(p) for p in found], sets_place=False)])
        case NoPlace(reason="none"):
            # "And in August?" after an answer about Porto is about Porto. Every sentence names
            # its place, so a wrong guess is seen.
            last = places.answered
            if last is not None and (current is None or not same_place(current, last)):
                return last
            return current if current is not None else which_reply(WHICH_PLACE_TEXT)
        case NoPlace():
            widget = NotKnown(
                kind="not_known",
                state="not_known",
                sources=[],
                missing="That place",
                reason=NO_SUCH_PLACE_TEXT.rstrip("."),
                instead="Name a larger town nearby",
            )
            return Reply("", [widget])
        case TooManyPlaces(name=name):
            return which_reply(MANY_NAMED_TEXT.format(name=name))
    return which_reply(ASK_ONE_TEXT)


def search_for(
    asks: Sequence[PlaceAsk], topic: str | None, current: TripPlace | None
) -> SearchQuery | NotSearchable | Choices:
    """What to search. A name in several countries means the trip's own place when it is one of
    them; else a place with several listings (Jerusalem) is asked about by its listings."""
    query = build_query(asks, topic)
    if not isinstance(query, NotSearchable) or query.reason != "which_country":
        return query
    if current is not None and any(could_mean(ask, current) for ask in asks):
        return search_after_pick(current, topic or "") or query
    found = match_places(asks)
    if isinstance(found, SeveralPlaces) and len({place.id for place in found.places}) == 1:
        asked = which_place([about_place(place) for place in found.places], sets_place=False)
        return asked.model_copy(update={"search_topic": topic})
    return query


def search_after_pick(picked: TripPlace, topic: str) -> SearchQuery | None:
    """The search that waited for the pick. None when the list or the topic list has since
    lost the entry."""
    if topic not in TOPICS:
        return None
    for place in list_places():
        if same_place(picked, about_place(place)):
            return SearchQuery(place=place, topic=topic)
    return None


def without_departure(
    asks: Sequence[PlaceAsk], text: str, origin: DepartureMatch | None
) -> list[PlaceAsk]:
    """A planning message's places, without the departure just read from it. A name after "from"
    goes too when no departure was read, or the one read is one of that name's airports
    ("from London Heathrow" and "London")."""
    if not isinstance(origin, Found | Choose):
        return destinations(asks, text)
    kept = []
    for ask in asks:
        named = find_departure(ask.name)
        of_that_name = (
            isinstance(origin, Found)
            and isinstance(named, Choose)
            and origin.departure in named.options
        )
        if named != origin and not (of_that_name and _after_from(ask.name, text)):
            kept.append(ask)
    return kept


def _departure_said(text: str | None) -> Extracted:
    """The "which airport?" that a question about the place took the place of, from "from" in
    the planning message. The brief agent read that message: one airport it would have saved,
    so only an open choice is asked."""
    for found in reversed(list(re.finditer(r"\bfrom\s+", text or "", re.IGNORECASE))):
        words = re.findall(r"[^\s,.;!?]+", (text or "")[found.end() :])[:3]
        for length in range(len(words), 0, -1):
            departure = find_departure(" ".join(words[:length]))
            # A problem ("UK airports only") was said when the message was first read.
            if isinstance(departure, Found):
                return Extracted()
            if isinstance(departure, Choose):
                return Extracted(origin=departure)
    return Extracted()


_DEPARTURE_PROBLEMS = tuple(brief_agent.PROBLEMS[p] for p in ("not_uk", "no_match", "too_many"))
# Words in airports' names that say nothing about which airport on their own.
_AIRPORT_WORDS = (
    "a airfield airport airports airstrip an and any best city east end fair george greater "
    "international island islands isle isles john land mary north o of on s sea south st "
    "the upon west western"
)
_NOT_A_NAME = frozenset(_AIRPORT_WORDS.split())


def names_another_departure(
    text: str, asked: Sequence[Departure], *, after_from: bool = False
) -> bool:
    """Whether the words name a UK airport or city that isn't among those asked about; with
    `after_from`, only one written after "from". Too eager rather than too shy: a question
    closed by mistake leaves the departure missing, one kept by mistake could save a wrong one."""
    words = re.findall(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)*", text.casefold())
    for at in range(len(words)):
        if after_from and (at == 0 or words[at - 1] != "from"):
            continue
        for phrase in (words[at : at + length] for length in (1, 2, 3)):
            if all(w in _NOT_A_NAME for w in phrase) or {phrase[0], phrase[-1]} & {"and", "of"}:
                continue
            match find_departure(" ".join(phrase)):
                case Found(departure=departure) if departure not in asked:
                    return True
                case Choose(options=options) if not all(one in asked for one in options):
                    return True
    return False


def _read_by_code(
    text: str,
    asked: StoredMessage | None,
    previous: StoredMessage,
    offered: Sequence[TripPlace],
    today: date,
) -> bool:
    """Whether a message was an answer about the place that no brief agent read. `asked` is
    Layover's last reply before it, `previous` the message just before it, and `offered` the
    places offered by then."""
    before = [] if asked is None else [asked]
    offer = pending_offer(before)
    if offer is not None:
        read = read_answer(text, offer)
        if read is not None and read.rest is None:
            return True
    choices = pending_places(before)
    if choices is not None and pick_place(text, choices) is not None:
        return True
    if named_place(text, offered) is not None:
        return True
    return (
        asked_a_town(previous.text)
        and travel_time(text, today) is None
        and not isinstance(match_places(town_asks(text)), NoPlace)
    )


def _airports_on(message: StoredMessage) -> tuple[Departure, ...]:
    """The airports a stored reply's "which one?" offered; none for any other message."""
    for widget in map(read_stored_widget, message.widgets):
        if isinstance(widget, Choices):
            return tuple(o.departure for o in widget.options or [] if o.departure is not None)
    return ()


def open_airport_question(messages: Sequence[StoredMessage], today: date) -> tuple[Departure, ...]:
    """The newest "which airport?" card nothing has answered or replaced, for a brief with no
    departure. A question about the place in between doesn't close it."""
    for at in range(len(messages) - 1, -1, -1):
        asked = _airports_on(messages[at])
        if asked:
            break
    else:
        return ()
    # One pass, never a slice: the places offered so far and Layover's last reply are carried
    # along, and the words no code read wait for the reply that follows them.
    offered: dict[tuple[str, str], TripPlace] = {}
    replied: StoredMessage | None = None
    waiting: list[str] = []
    for end, message in enumerate(messages):
        if message.role == "layover":
            if end > at:
                # A departure given since, and not usable: the brief said so.
                if any(problem in message.text for problem in _DEPARTURE_PROBLEMS):
                    return ()
                side = is_side_line(message.text) or any(
                    answers_a_question(w) for w in map(read_stored_widget, message.widgets)
                )
                if any(names_another_departure(t, asked, after_from=side) for t in waiting):
                    return ()
                waiting = []
            add_offered(offered, message)
            replied = message
        elif end > at and not _read_by_code(
            message.text, replied, messages[end - 1], tuple(offered.values()), today
        ):
            waiting.append(message.text)
    if any(names_another_departure(text, asked) for text in waiting):
        return ()
    return asked


def _behind_a_question(state: BriefState) -> BriefState:
    """A summary Layover does not show now is not waiting for a "yes"."""
    return replace(state, brief_state="editing") if state.brief_state == "waiting" else state


def _named(state: BriefState, place: TripPlace | None, today: date) -> BriefState:
    if place is None:
        return state
    return replace(state, trip_name=trip_name(place, travel_time(state.when, today)))


def brief_reply(
    state: BriefState,
    extracted: Extracted,
    place: TripPlace | None,
    today: date,
    *,
    lead: str = "",
) -> Reply:
    """The brief's next step, after `lead` when an answer about the place comes first. A brief
    already confirmed is not said again after an answer."""
    step = next_step(state, extracted)
    step = replace(step, state=_named(step.state, place, today))
    made = brief_agent.reply_for(step, place.name if place else None)
    if lead and step.action == "confirmed":
        return Reply(lead, [], made.state)
    return Reply(f"{lead} {made.text}".strip(), made.widgets, made.state)


@dataclass(frozen=True)
class Question:
    """What a message that names a place adds: a widget, or words that ask for a town."""

    widgets: list[Widget] = field(default_factory=list)
    text: str = ""
    ask_town: bool = False


def _ask(template: str, places: PlaceState, name: str = "") -> Question:
    out = f"keep {places.current.name}" if places.current else CARRY_ON
    return Question(text=template.format(name=name, out=out), ask_town=True)


def _either(names: Sequence[str]) -> str:
    """ "Spain", "Spain or Portugal", "Spain, Portugal or France"."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} or {names[-1]}"


def _question_for(found: Matched, places: PlaceState, intent: Intent) -> Question | None:
    current = places.current
    # A trip that has its place is not asked for a town by a question about somewhere else.
    just_asking = current is not None and intent not in PLANNING
    match found:
        case OnePlace(place=listed):
            place = trip_place(listed)
            if place is None:
                if just_asking or (current and current.country == listed.country):
                    return None
                return _ask(WHICH_TOWN_TEXT, places, listed.name)
            if not should_offer(place, current, places.declined, intent):
                return None
            return Question([offer_for(place, current)])
        case SeveralPlaces(places=listed_places):
            asked = [about_place(p) for p in listed_places]
            if not any(should_offer(p, current, places.declined, intent) for p in asked):
                return None
            return Question([which_place(asked, sets_place=intent in PLANNING)])
        case WhichTown(names=names):
            if just_asking or (current and current.country in names):
                return None
            return _ask(WHICH_TOWN_TEXT, places, _either(names))
        case MorePlaces():
            return None if just_asking else _ask(MORE_PLACES_TEXT, places)
        case TooManyPlaces(name=name):
            return None if just_asking else _ask(TOO_MANY_TEXT, places, name)
        case NoPlace(reason="unknown"):
            return None if just_asking else _ask(UNKNOWN_TEXT, places)
    return None


def question_about(asks: Sequence[PlaceAsk], places: PlaceState, intent: Intent) -> Question | None:
    """What the places named in a message add to the reply, or None for nothing."""
    current = places.current
    # A name that means the trip's own place asks nothing.
    others = [ask for ask in asks if current is None or not could_mean(ask, current)]
    return _question_for(match_places(others), places, intent)


def with_brief(
    question: Question, state: BriefState, extracted: Extracted, today: date, places: PlaceState
) -> Reply:
    """A planning message: what it said is kept, and the question about the place is asked
    instead of the brief's next one."""
    step = next_step(state, extracted)
    kept = _named(_behind_a_question(step.state), places.current, today)
    problem = brief_agent.PROBLEMS[step.problem] if step.problem else ""
    return Reply(
        f"{problem} {question.text}".strip(),
        question.widgets,
        kept,
        ask_town=question.ask_town,
    )


def with_answer(reply: Reply, question: Question, brief: BriefState) -> Reply:
    """A question that is not about planning: answered first, then asked about the place."""
    said = "" if _said_twice(reply, question) else reply.text
    return replace(
        reply,
        text=f"{said} {question.text}".strip(),
        widgets=[*reply.widgets, *question.widgets],
        brief=_behind_a_question(brief) if brief.brief_state == "waiting" else None,
        ask_town=question.ask_town,
    )


def _not_wanted(places: PlaceState, refused: Sequence[TripPlace]) -> str:
    names = list(dict.fromkeys(place.name for place in refused))
    current = places.current
    # The trip's own name refused ("Keep Jerusalem, Israel"): say which stays, and no "use".
    if current is not None and any(told_apart(current, place) != current.name for place in refused):
        return STAYS_TEXT.format(name=f"{current.name}, {current.country}")
    use = " or ".join(f"“use {name}”" for name in names)
    same_name = len(refused) > 1 and len(names) == 1
    if places.current:
        stays = STAYS_TEXT.format(name=places.current.name)
        return stays if same_name else f"{stays} {CHANGE_LATER_TEXT.format(use=use)}"
    if same_name:
        return NOT_YET_SAME_NAME_TEXT.format(name=names[0])
    return NOT_YET_TEXT.format(use=use)


async def answer_reply(
    answer: PlaceAnswer,
    brief: BriefState,
    places: PlaceState,
    today: date,
    extract: ExtractFn,
    answered: AnswerFn,
) -> Reply:
    """Layover's reply to an answer about the place."""
    current = places.current
    if answer.kind == "carry_on":
        lead = STAYS_TEXT.format(name=current.name) if current else CARRY_ON_TEXT
        return brief_reply(brief, _departure(brief, places), current, today, lead=lead)
    if answer.kind == "town" and answer.town is not None:
        found = answer.town
        place = trip_place(found.place) if isinstance(found, OnePlace) else None
        if place is not None and current is not None and same_place(place, current):
            lead = ALREADY_TEXT.format(name=place.name)
            return brief_reply(brief, _departure(brief, places), current, today, lead=lead)
        # A town the traveller names when asked is offered, whatever they said before.
        question = _question_for(found, replace(places, declined=()), "plan_trip")
        if question is None:  # the country of the trip's own place
            return brief_reply(brief, _departure(brief, places), current, today)
        return with_brief(question, brief, Extracted(), today, places)
    if answer.kind == "no":
        lead = _not_wanted(places, answer.refused)
        reply = brief_reply(brief, _departure(brief, places), current, today, lead=lead)
        return replace(reply, declined=tuple(place.id for place in answer.refused))
    place = answer.place
    if place is None:
        raise ValueError(f"an answer of kind {answer.kind} names no place")
    if answer.kind == "again":
        return with_answer(Reply(""), Question([offer_for(place, current)]), brief)
    if answer.kind == "name":
        # A pick after a side question only names the place: the offer follows the answer.
        reply = await answered(place)
        if not should_offer(place, current, places.declined, "destination_facts"):
            return reply
        return with_answer(reply, Question([offer_for(place, current)]), brief)
    return await _yes(answer, place, brief, places, today, extract)


def reopened(brief: BriefState, places: PlaceState, said: str | None) -> Extracted:
    """The airport question still open, to ask again. `said` is what the traveller has just
    said, which may have moved on from it."""
    if brief.origin is not None or brief.pending_choices or not places.airports:
        return Extracted()
    if said is not None and names_another_departure(said, places.airports):
        return Extracted()
    return Extracted(origin=Choose(list(places.airports)))


def _departure(brief: BriefState, places: PlaceState, said: str | None = None) -> Extracted:
    """The "which airport?" to ask after an answer about the place, while the brief has no
    departure: the one in the planning message, else the one still open."""
    if brief.origin is not None or brief.pending_choices:
        return Extracted()
    planned = _departure_said(places.planned_in)
    if not isinstance(planned.origin, Choose):
        return reopened(brief, places, said)
    # This answer, or an unclear yes since then, may name another: then it is asked again from
    # nothing.
    newer = [d.text for d in places.doubts if d.kind == "other"]
    if said is not None:
        newer.append(said)
    if any(names_another_departure(text, planned.origin.options) for text in newer):
        return Extracted()
    return planned


def _against(said: Doubted, held: TravelTime, today: date) -> bool:
    """Whether an unclear yes speaks against the held month: it gives a date in another month,
    or names the held one in words Layover can't read ("not May")."""
    if said.kind != "date":
        return held.month in months_named(said.text)
    when = travel_time(said.date, today)
    return when is None or (when.year, when.month) != (held.year, held.month)


def _month(
    answer: PlaceAnswer,
    place: TripPlace,
    brief: BriefState,
    extracted: Extracted,
    places: PlaceState,
    today: date,
) -> tuple[BriefState, Extracted, str | None]:
    """The brief and what goes into it once the place is agreed, and the month to tell the
    traveller about when code is the one that sets it. In order: what the brief agent read from
    this yes; a date in this yes it did not return; the newest unclear yes; and, only for an
    empty brief, the question about the place."""
    if extracted.when is not None:
        return brief, extracted, None
    held = travel_time(brief.when, today)
    source = answer.rest
    if travel_time(source, today) is None:
        source = None
        said = places.doubts[0] if places.doubts else None
        if said is not None and said.kind == "date":
            source = said.date
        elif said is not None:
            # Something Layover can't read: no earlier date is taken past it. If the traveller
            # has said anything against the held month, it is asked for again.
            if held is not None and any(_against(d, held, today) for d in places.doubts):
                brief = replace(brief, when=None, brief_state="editing")
        # A month asked about one country is not saved for a place in another, and what a
        # planning message said about one was the brief agent's to take.
        elif (
            brief.when is None
            and places.planned_in is None
            and (places.asked_within is None or place.country in places.asked_within)
        ):
            source = places.asked_about
    when = travel_time(source, today)
    if when is None or when == held:
        return brief, extracted, None
    # A bare month that is the held one says nothing new: the held dates stay.
    same_month = held is not None and (when.year, when.month) == (held.year, held.month)
    if same_month and not when.dates_set:
        return brief, extracted, None
    return brief, replace(extracted, when=when_text(when)), month_text(when)


async def _yes(
    answer: PlaceAnswer,
    place: TripPlace,
    brief: BriefState,
    places: PlaceState,
    today: date,
    extract: ExtractFn,
) -> Reply:
    current = places.current
    extracted = Extracted()
    if answer.rest:
        asked = places.offer.question if places.offer else None
        extracted = await extract(answer.rest, brief, asked)
    if extracted.origin is None:
        extracted = replace(extracted, origin=_departure(brief, places, answer.rest).origin)
    if current is not None and same_place(current, place):
        lead = ALREADY_TEXT.format(name=place.name)
        return brief_reply(brief, extracted, current, today, lead=lead)
    lead = SET_TEXT.format(name=told_apart(place, current))
    brief, extracted, month = _month(answer, place, brief, extracted, places, today)
    if month:
        lead = f"{lead} {MONTH_TEXT.format(month=month)}"
    # Another listing of the same place keeps no cards of its own to go back to.
    if current is not None and current.id != place.id:
        left = told_apart(current, place)
        kept = KEPT_TEXT if left == current.name else KEPT_SAME_NAME_TEXT
        lead = f"{lead} {kept.format(name=left)}"
    reply = brief_reply(brief, extracted, place, today, lead=lead)
    return replace(reply, set_place=place)
