"""When to offer a place, and reading the answer (build step 3, spec 6a). No model is called here.

A place joins a trip only after a yes to an offer Layover made: the latest reply's `place_offer`,
a pick in a "Which ...?" question that is the yes, or "use <place>" naming a place offered earlier
in this trip. An offer the traveller ignores lapses.

The offer's words are the owner's (spec 6a.3 and 6a.6). The other wording here is listed in the PR
for the owner's copy review.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.brief.travel_time import TravelTime, month_key, travel_time
from app.contract.chat import TripUpdateValue
from app.contract.intent import Intent
from app.contract.place import TRIP_PLACE_KINDS, TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.choices import NOT_YET, ChoiceOption, Choices
from app.contract.widgets.place_offer import PlaceOffer
from app.tools.folding import fold
from app.tools.place_match import list_label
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
# After "yes", words like these are not a plain yes to this offer: the classifier reads them.
_NOT_THIS = re.compile(r"(use|change to) |(but )?not\b|.*\binstead\b", re.IGNORECASE)
_WORD = re.compile(r"[\w'\u2019]+")


@dataclass(frozen=True)
class Answer:
    kind: Literal["yes", "no"]
    rest: str | None = None  # what followed a "yes", for the brief agent


def offer_for(place: TripPlace, current: TripPlace | None) -> PlaceOffer:
    question, yes, no, replaces = (
        f"Plan this trip around {place.name}?",
        f"Yes, use {place.name}",
        NOT_YET,
        None,
    )
    if current is not None:
        question = f"Change this trip from {current.name} to {place.name}?"
        yes, no, replaces = f"Yes, change to {place.name}", f"Keep {current.name}", current.name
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
    if current is not None and place.id == current.id:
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


def offered_places(messages: Sequence[StoredMessage]) -> tuple[TripPlace, ...]:
    """Every place Layover has offered in this trip, for "use <place>" later."""
    found: dict[str, TripPlace] = {}
    for message in messages:
        if message.role != "layover":
            continue
        for widget in (read_stored_widget(raw) for raw in message.widgets):
            if isinstance(widget, PlaceOffer) and widget.place is not None:
                found[widget.place.id] = widget.place
            elif isinstance(widget, Choices):
                found.update({o.place.id: o.place for o in widget.options or [] if o.place})
    return tuple(found.values())


@dataclass(frozen=True)
class PlaceState:
    """What a trip holds about its place when a message arrives."""

    current: TripPlace | None = None
    declined: tuple[str, ...] = ()
    offer: PlaceOffer | None = None
    choices: Choices | None = None  # an open "which place?"
    asked_town: bool = False  # Layover's last reply asked for a town
    offered: tuple[TripPlace, ...] = ()
    # The traveller's message that the open offer, "which place?" or "which town?" answered.
    asked_about: str | None = None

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
        return cls(
            current=current,
            declined=declined,
            offer=offer,
            choices=choices,
            asked_town=asked_town,
            offered=offered_places(messages),
            asked_about=_asked_about(messages) if offer or choices or asked_town else None,
        )


def _asked_about(messages: Sequence[StoredMessage]) -> str | None:
    """The traveller's message the latest reply answered; where that message only picked a
    place from "which place?", the question before it."""
    replies = [i for i, m in enumerate(messages) if m.role == "layover"]
    if not replies:
        return None
    end = replies[-1]
    if len(replies) > 1:
        before = messages[: replies[-2] + 1]
        if pending_places(before) is not None:
            end = replies[-2]
    return next((m.text for m in reversed(messages[:end]) if m.role == "traveller"), None)


def which_place(places: Sequence[TripPlace], sets_place: bool) -> Choices:
    """ "Which Barcelona?". With `sets_place` the pick is the yes, and "Not yet" is offered."""
    names = {place.name for place in places}
    what = next(iter(names)) if len(names) == 1 else "place"
    options = [ChoiceOption(label=f"{p.name}, {p.country}", value=p.id, place=p) for p in places]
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
    words = fold(text)
    options = choices.options or []
    for option in options:
        if words == fold(option.label):
            return option
    if choices.sets_place and words in _NO:
        return next(o for o in options if o.place is None)
    for part in ("country", "name"):
        found = [o for o in options if o.place and words == fold(getattr(o.place, part))]
        if len(found) == 1:
            return found[0]
    return None


def read_answer(text: str, offer: PlaceOffer) -> Answer | None:
    """Yes, no, or None when the message does not answer the offer. "Yes" followed by more words
    is a yes, and the words go to the brief."""
    words = [(m.group().casefold().replace("\u2019", "'"), m.end()) for m in _WORD.finditer(text)]
    said = " ".join(word for word, _ in words)
    if said in _NO or said == _said(offer.no_label or ""):
        return Answer("no")
    for yes in (_said(offer.yes_label or ""), *_YES):
        if said == yes:
            return Answer("yes")
        count = len(yes.split())
        # Only "yes" may be followed by more words.
        if yes.startswith("yes") and said.startswith(f"{yes} "):
            rest = text[words[count - 1][1] :].lstrip(" ,.!:;-\u2013\u2014").strip()
            if _NOT_THIS.match(rest):
                return None
            return Answer("yes", rest or None)
    return None


def _said(text: str) -> str:
    return " ".join(m.group().casefold().replace("\u2019", "'") for m in _WORD.finditer(text))


def named_place(text: str, places: Sequence[TripPlace]) -> TripPlace | None:
    """ "use Lisbon" or "change to Porto", naming exactly one place Layover has offered."""
    found = re.fullmatch(r"(?:yes )?(?:use|change to) (.+)", fold(text))
    if found is None:
        return None
    named = [place for place in places if fold(place.name) == found[1]]
    return named[0] if len(named) == 1 else None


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
        return TripUpdateValue(place=None, name=None, month_key=None)
    when = trip.brief.when if trip.brief else None
    name = trip.brief.trip_name if trip.brief else None
    return TripUpdateValue(
        place=trip.place,
        name=name or (trip.place.name if trip.place else None),
        month_key=month_key(travel_time(when, today)),
    )
