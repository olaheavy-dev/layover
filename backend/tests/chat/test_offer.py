"""When to offer a place, and reading the answer (build step 3, spec 6a)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from random import Random

import pytest

from app.agents.place_steps import (
    PlaceAnswer,
    Reply,
    answer_reply,
    open_airport_question,
)
from app.agents.research import nothing_found
from app.brief.state import BriefState, Extracted
from app.brief.travel_time import TravelTime, travel_time
from app.chat.offer import (
    UNKNOWN_TEXT,
    Answer,
    Named,
    PlaceState,
    asked_a_town,
    named_place,
    offer_for,
    pending_offer,
    pick_place,
    read_answer,
    should_offer,
    trip_name,
    when_text,
    which_place,
)
from app.contract.common import SourceLabel
from app.contract.intent import Departure, Intent
from app.contract.place import TripPlace
from app.contract.widgets import Widget
from app.contract.widgets.choices import ChoiceOption, Choices
from app.contract.widgets.passages import Passage, Passages
from app.contract.widgets.place_offer import PlaceOffer
from app.contract.widgets.web_results import WebResults
from app.tools.airports import Choose, find_departure, group_value
from app.tools.place_match import (
    OnePlace,
    PlaceAsk,
    SeveralPlaces,
    match,
    places,
    trip_place,
)
from app.trips.store import StoredMessage


def place(name: str, country: str | None = None) -> TripPlace:
    found = match([PlaceAsk(name=name, country=country)])
    assert isinstance(found, OnePlace)
    made = trip_place(found.place)
    assert made is not None
    return made


LISBON = place("Lisbon")
PORTO = place("Porto")


def barcelonas() -> list[TripPlace]:
    found = match([PlaceAsk(name="Barcelona")])
    assert isinstance(found, SeveralPlaces)
    return [p for p in (trip_place(f) for f in found.places) if p is not None]


def test_the_offer_uses_the_owners_words() -> None:
    offer = offer_for(LISBON, None)
    assert (offer.question, offer.yes_label, offer.no_label, offer.replaces) == (
        "Plan this trip around Lisbon?",
        "Yes, use Lisbon",
        "Not yet",
        None,
    )


def test_a_change_of_place_uses_the_owners_words() -> None:
    offer = offer_for(PORTO, LISBON)
    assert (offer.question, offer.yes_label, offer.no_label, offer.replaces) == (
        "Change this trip from Lisbon to Porto?",
        "Yes, change to Porto",
        "Keep Lisbon",
        "Lisbon",
    )


@pytest.mark.parametrize(
    ("current", "declined", "intent", "expected"),
    [
        pytest.param(None, (), "plan_trip", True, id="new_place"),
        pytest.param(None, (), "destination_facts", True, id="side_question"),
        pytest.param(None, (), "itinerary", True, id="day_plan"),
        pytest.param(None, (), "unsupported_travel", False, id="web_search"),
        pytest.param(None, (), "not_travel", False, id="not_travel"),
        pytest.param(LISBON, (), "plan_trip", False, id="already_the_place"),
        pytest.param(PORTO, (), "plan_trip", True, id="another_place"),
        pytest.param(None, (LISBON.id,), "destination_facts", False, id="declined"),
        pytest.param(None, (LISBON.id,), "itinerary", True, id="declined_asks_for_a_day_plan"),
        pytest.param(None, (LISBON.id,), "plan_trip", True, id="declined_asks_for_a_trip"),
    ],
)
def test_should_offer(
    current: TripPlace | None, declined: tuple[str, ...], intent: Intent, expected: bool
) -> None:
    assert should_offer(LISBON, current, declined, intent) is expected


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Yes, use Lisbon", Answer("yes")),
        ("yes", Answer("yes")),
        ("Yes please!", Answer("yes")),
        ("correct", Answer("yes")),
        ("Not yet", Answer("no")),
        ("no", Answer("no")),
        ("No, thanks.", Answer("no")),
        ("Yes, but in June", Answer("yes", "but in June")),
        ("yes please, for two adults", Answer("yes", "for two adults")),
        ("Yes, use Lisbon in June", Answer("yes", "in June")),
        ("yesterday", None),
        ("no idea what the weather is like", None),
        ("yes, use Porto", None),
        ("yes, Porto instead", None),
        ("What's the weather like?", None),
        # A yes counts only when all the rest is understood (the owner: a clear yes).
        ("yes please thanks, that's great", Answer("yes")),
        ("Yes, from 12 to 17 May", Answer("yes", "from 12 to 17 May")),
        ("Yes, mid June 2027", Answer("yes", "mid June 2027")),
        ("yes, flying from Manchester", Answer("yes", "flying from Manchester")),
        (
            "Yes, four nights for two adults and two children",
            Answer("yes", "four nights for two adults and two children"),
        ),
        ("Yes, about £800 in total", Answer("yes", "about £800 in total")),
        ("Yes, keep Lisbon", None),
        ("Yes, but I'd rather go to Porto", None),
        ("yes, actually no", None),
        ("Yes, Porto", None),
        ("yes or no?", None),
        ("yes, no change", None),
        ("yes, never mind", None),
        ("yes, but let me think about it first", None),
        ("yes, from Porto", None),
        ("yes, may I ask something", None),
        ("use Porto", None),
        # The brief summary's button: never a yes to a place.
        ("Confirm", None),
    ],
)
def test_read_answer(text: str, answer: Answer | None) -> None:
    assert read_answer(text, offer_for(LISBON, None)) == answer


def test_keep_is_a_no_to_a_change() -> None:
    assert read_answer("Keep Lisbon", offer_for(PORTO, LISBON)) == Answer("no")


def _message(seq: int, role: str, *widgets: object) -> StoredMessage:
    return StoredMessage(
        seq=seq,
        role=role,  # type: ignore[arg-type]
        text="",
        widgets=[w.model_dump(mode="json") for w in widgets],  # type: ignore[attr-defined]
        client_message_id=None,
        created_at=datetime(2026, 12, 22, tzinfo=UTC),
    )


def test_only_the_latest_reply_holds_a_pending_offer() -> None:
    offer = offer_for(LISBON, None)
    asked = [_message(1, "traveller"), _message(2, "layover", offer)]
    found = pending_offer(asked)
    assert isinstance(found, PlaceOffer)
    assert found.place == LISBON
    assert pending_offer([*asked, _message(3, "traveller"), _message(4, "layover")]) is None
    # A message whose run failed leaves the offer as the latest thing Layover asked.
    assert pending_offer([*asked, _message(3, "traveller")]) == offer
    assert pending_offer([]) is None


def test_which_barcelona_for_a_trip_ends_with_not_yet() -> None:
    choices = which_place(barcelonas(), sets_place=True)
    assert choices.question == "Which Barcelona should this trip be about?"
    assert choices.options is not None
    assert [o.label for o in choices.options] == [
        "Barcelona, Spain",  # best known first (#467; owner, 26 Dec 2026)
        "Barcelona, Venezuela",
        "Barcelona, Philippines",
        "Not yet",
    ]
    assert choices.sets_place
    assert choices.sources[0].status == "cached"


def test_which_barcelona_after_a_side_question_only_names_it() -> None:
    choices = which_place(barcelonas(), sets_place=False)
    assert choices.question == "Which Barcelona do you mean?"
    assert choices.options is not None
    assert len(choices.options) == 3
    assert not choices.sets_place


def test_two_different_places_are_asked_without_a_name() -> None:
    choices = which_place([LISBON, PORTO], sets_place=True)
    assert choices.question == "Which place should this trip be about?"


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("Barcelona, Spain", "Barcelona, Spain"),
        ("spain", "Barcelona, Spain"),
        ("Not yet", "Not yet"),
        ("no thanks", "Not yet"),
        ("Barcelona", None),
        ("yes", None),
    ],
)
def test_pick_place(text: str, label: str | None) -> None:
    picked = pick_place(text, which_place(barcelonas(), sets_place=True))
    assert (picked.label if picked else None) == label


@pytest.mark.parametrize(
    ("text", "said_yes", "verb"),
    [
        ("use Lisbon", False, "use"),
        ("Yes, use Lisbon.", True, "use"),
        ("change to Lisbon", False, "change to"),
        ("Yes, change to Lisbon", True, "change to"),
        ("use Porto", None, None),
        ("use the tram", None, None),
        ("Lisbon", None, None),
    ],
)
def test_use_names_a_place_layover_has_offered(
    text: str, said_yes: bool | None, verb: str | None
) -> None:
    expected = None if verb is None else Named(LISBON, bool(said_yes), verb == "use")
    assert named_place(text, [LISBON]) == expected


def test_trip_name_is_the_place_then_the_month() -> None:
    today = date(2026, 12, 22)
    assert trip_name(LISBON, None) == "Lisbon"
    assert trip_name(LISBON, travel_time("May", today)) == "Lisbon, May 2027"


@pytest.mark.parametrize(
    "words",
    ["May", "12 May 2027", "12 to 17 May 2027", "28 May to 3 June 2027", "30 December 2027"],
)
def test_when_text_reads_back_as_the_same_time(words: str) -> None:
    today = date(2026, 12, 22)
    when = travel_time(words, today)
    assert isinstance(when, TravelTime)
    assert travel_time(when_text(when), today) == when


@pytest.mark.parametrize(
    "text", ["yes \U0001f44e", "yes \u274c", "yes?", "use Lisbon?", "yes + no"]
)
def test_a_question_mark_or_a_symbol_is_never_a_yes(text: str) -> None:
    assert read_answer(text, offer_for(LISBON, None)) is None
    assert named_place(text, [LISBON]) is None


def test_a_question_mark_is_never_a_pick() -> None:
    assert pick_place("Spain?", which_place(barcelonas(), sets_place=True)) is None


@pytest.mark.parametrize(
    "rest",
    [
        "about \u00a31,500",
        "about \u00a31,500.50 in total",
        "with my two kids",
        "me and my wife",
        "me and my husband",
        "me and my partner",
        "for 10 days",
        "in June or July",
        "in May next year",
    ],
)
def test_read_answer_takes_these_details_after_yes(rest: str) -> None:
    assert read_answer(f"yes, {rest}", offer_for(LISBON, None)) == Answer("yes", rest)


@pytest.mark.parametrize(
    "text",
    [
        "yep",
        "Yeah!",
        "ok",
        "Okay.",
        "sure",
        "sounds good",
        "go on then",
        "yes I would",
        "Yes, I do.",
        "yes do",
        "yes of course",
        "yes definitely",
        "yes absolutely",
        "yes go ahead",
        "yes go on then",
        "yes let's do it",
        "yes let\u2019s go",
        "yes please do",
        "yes that's fine",
        "yes that\u2019s right",
        "yes that works",
        "yes that sounds good",
        "yes thank you very much",
        "yes Lisbon",
        "Yes, Lisbon please!",
        "yes to Lisbon",
    ],
)
def test_read_answer_whole_message_yes(text: str) -> None:
    assert read_answer(text, offer_for(LISBON, None)) == Answer("yes")


@pytest.mark.parametrize(
    "text",
    [
        "yes, why not",
        "yes, that one",
        "ok but not Lisbon",
        "sure, what's the weather like",
        "yes Porto",
        "yes to Porto",
        "yep, in June",
    ],
)
def test_read_answer_keeps_these_out(text: str) -> None:
    assert read_answer(text, offer_for(LISBON, None)) is None


def test_every_listed_places_own_buttons_are_read() -> None:
    """A tap sends the label as written, symbols in the name and all."""
    choosable = [made for made in map(trip_place, places()) if made is not None]
    failed: list[str] = []
    for made in choosable:
        offer = offer_for(made, None)
        change = offer_for(made, LISBON)
        keep = offer_for(LISBON, made)  # "Keep <place>"
        choices = which_place([made], sets_place=True)
        label = (choices.options or [])[0].label
        picked = pick_place(label, choices)
        read = [
            read_answer(offer.yes_label or "", offer) == Answer("yes"),
            read_answer(change.yes_label or "", change) == Answer("yes"),
            read_answer(offer.no_label or "", offer) == Answer("no"),
            read_answer(keep.no_label or "", keep) == Answer("no"),
            picked is not None and picked.place == made,
            # A tap on an offer that has closed still names its place.
            named_place(offer.yes_label or "", [made]) is not None,
            named_place(change.yes_label or "", [made]) is not None,
        ]
        if not all(read):
            failed.append(f"{made.name} {read}")
    assert failed == []


# An unclear yes is doubt only (A), doubt and one date (B), or anything else (C). Words the
# messages are built from, by what they are to Layover.
_DOUBT = ["maybe", "perhaps", "possibly", "probably", "i think"]
_DENIAL = ["no", "or no", "not sure"]  # doubt only: never beside a date
_UNKNOWN = ["not", "except", "can't", "autumn", "porto", "rather", "never", "but", "👎"]
_DATES = ["in June", "June", "in June 2027", "12 to 19 June", "mid June"]


async def _not_asked(place: TripPlace) -> Reply:
    raise AssertionError("a yes is not answered by the research agent")


async def _month_saved(*unclear: str) -> str | None:
    """The month saved by "yes" after a May question about Lisbon and the unclear yeses."""
    offer = offer_for(LISBON, None)
    messages = [
        _message(1, "traveller"),
        _message(2, "layover", *nothing_found().widgets, offer),
    ]
    messages[0] = replace(messages[0], text="What's Lisbon like in May?")
    for text in unclear:
        seq = len(messages)
        messages.append(replace(_message(seq + 1, "traveller"), text=text))
        messages.append(_message(seq + 2, "layover", offer))
    state = PlaceState.from_stored(messages, None, (), False)

    async def extract(said: str, brief: BriefState, last: str | None) -> Extracted:
        raise AssertionError("a plain yes is read by code")

    reply = await answer_reply(
        PlaceAnswer("yes", LISBON),
        BriefState(),
        state,
        date(2026, 12, 22),
        extract,
        _not_asked,
    )
    assert reply.brief is not None
    return reply.brief.when


@pytest.mark.anyio
async def test_only_doubt_and_one_date_save_a_month() -> None:
    """Working: asked about May on 2026-12-22, so May 2027 unless the message names a date.
    Source: spec 6a, a month is written only when the traveller has clearly given it."""
    random = Random(430)  # noqa: S311 - a repeatable spread of messages
    tried = 0
    for _ in range(3000):
        kind = random.choice("ABC")
        words = random.choices(_DOUBT, k=random.randint(1, 3))
        date_said = random.choice(_DATES)
        if kind == "A":
            words += random.choices(_DENIAL, k=random.randint(0, 1))
        else:
            words.append(date_said)
        if kind == "C":
            words.append(random.choice(_UNKNOWN + _DENIAL + [f"or {date_said}"]))
        random.shuffle(words)
        text = "yes, " + " ".join(words)
        if read_answer(text, offer_for(LISBON, None)) is not None:
            continue
        tried += 1
        saved = await _month_saved(text)
        if kind == "A":
            assert saved == "May 2027", text
        elif kind == "C":
            assert saved is None, text
        else:
            assert "June 2027" in (saved or ""), text
    assert tried > 2000


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("unclear", "month"),
    [
        (["yes, maybe in June", "yes, or no?"], "June 2027"),
        (["yes, maybe in June", "yes, in the autumn"], None),
        (["yes, in the autumn", "yes, maybe in June"], "June 2027"),
        (["yes, in the autumn", "yes, maybe"], None),
        (["yes \U0001f44e"], "May 2027"),
        (["yes, June \u274c"], None),
        (["yes, maybe in June or July"], None),
        (["yes, maybe June 2025"], None),
    ],
)
async def test_the_newest_unclear_yes_that_says_something_decides(
    unclear: list[str], month: str | None
) -> None:
    assert await _month_saved(*unclear) == month


# Replies saved before 24 Dec 2026 hold the old words for a place the list does not have (#465).
_OLD_UNKNOWN = (
    "Layover doesn't have that place. Tell Layover a larger town nearby, or say "
    "“carry on without a place”."
)
_NEW_UNKNOWN = (
    "Layover can't find that place. Try a larger town nearby, or say “carry on without a place”."
)


@pytest.mark.parametrize(
    ("first", "second"),
    [(_OLD_UNKNOWN, _OLD_UNKNOWN), (_OLD_UNKNOWN, _NEW_UNKNOWN), (_NEW_UNKNOWN, _NEW_UNKNOWN)],
)
def test_a_stored_reply_for_an_unknown_place_is_still_read(first: str, second: str) -> None:
    """A second unknown name answers "which town?", so it leads back to the first message."""
    assert asked_a_town(first)
    said = ["A trip to Positano in May", first, "Zzyzx", second]
    messages = [
        replace(_message(seq, "traveller" if seq % 2 else "layover"), text=text)
        for seq, text in enumerate(said, start=1)
    ]
    state = PlaceState.from_stored(messages, None, (), asked_town=True)
    assert state.asked_about == "A trip to Positano in May"


def _listing(place_id: str, name: str, country: str) -> TripPlace:
    return LISBON.model_copy(update={"id": place_id, "name": name, "country": country})


ISRAEL = _listing("Q1218", "Jerusalem", "Israel")
PALESTINE = _listing("Q1218", "Jerusalem", "Palestine")


@pytest.mark.parametrize(
    ("current", "place"),
    [
        (ISRAEL, PALESTINE),
        (_listing("Q8818", "Valencia", "Spain"), _listing("Q54880", "Valencia", "Venezuela")),
    ],
)
def test_two_places_of_one_name_are_told_apart_by_country(
    current: TripPlace, place: TripPlace
) -> None:
    """Owner, 24 Dec 2026: "Add the countries"."""
    here, there = f"{current.name}, {current.country}", f"{place.name}, {place.country}"
    offer = offer_for(place, current)
    assert offer.question == f"Change this trip from {here} to {there}?"
    assert offer.yes_label == f"Yes, change to {there}"
    assert offer.no_label == f"Keep {here}"


@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("Yes, change to Jerusalem, Palestine", Answer("yes")),
        ("yes change to jerusalem palestine", Answer("yes")),
        ("Yes, change to Jerusalem", Answer("yes")),
        ("yes", Answer("yes")),
        ("Keep Jerusalem, Israel", Answer("no")),
        ("keep jerusalem israel", Answer("no")),
        ("Keep Jerusalem", Answer("no")),
    ],
)
def test_an_answer_to_the_question_with_countries_is_understood(text: str, answer: Answer) -> None:
    assert read_answer(text, offer_for(PALESTINE, ISRAEL)) == answer


@pytest.mark.parametrize(
    "text", ["Yes, change to Jerusalem, Palestine", "use Jerusalem, Palestine"]
)
def test_an_offer_named_with_its_country_is_found_again_later(text: str) -> None:
    named = named_place(text, [ISRAEL, PALESTINE])
    assert named is not None
    assert named.place == PALESTINE


@pytest.mark.parametrize(
    ("text", "country"),
    [
        ("Jerusalem in Israel", "Israel"),
        ("jerusalem in palestine.", "Palestine"),
        ("the Israeli one", None),
    ],
)
def test_a_pick_typed_as_name_in_country(text: str, country: str | None) -> None:
    choices = which_place([ISRAEL, PALESTINE], sets_place=False)
    option = pick_place(text, choices)
    assert (option.place.country if option and option.place else None) == country


def test_two_places_of_one_name_in_one_country_are_not_told_apart_by_it() -> None:
    """Both in Brazil: the country tells nothing."""
    current = _listing("Q4783347", "Aracoiaba", "Brazil")
    offer = offer_for(_listing("Q984329", "Araçoiaba", "Brazil"), current)
    assert offer.question == "Change this trip from Aracoiaba to Araçoiaba?"
    assert offer.no_label == "Keep Aracoiaba"


class _Counted(Sequence[StoredMessage]):
    """Messages that count how many are read from them, a slice's copies included."""

    def __init__(self, messages: list[StoredMessage]) -> None:
        self.messages = messages
        self.read = 0

    def __len__(self) -> int:
        return len(self.messages)

    def __getitem__(self, at):  # type: ignore[no-untyped-def]
        got = self.messages[at]
        self.read += len(got) if isinstance(at, slice) else 1
        return got


def _airports_asked() -> tuple[StoredMessage, tuple[Departure, ...]]:
    london = find_departure("London")
    assert isinstance(london, Choose)
    card = Choices(
        kind="choices",
        state="filled",
        question="Which one?",
        options=[
            ChoiceOption(label=d.label, value=group_value(d), departure=d) for d in london.options
        ],
        sources=[SourceLabel(status="fallback", source="A test")],
    )
    return _message(2, "layover", card), tuple(london.options)


@pytest.mark.parametrize("pairs", [50, 500])
def test_the_airport_question_reads_each_message_a_few_times(pairs: int) -> None:
    """Reading back must not copy the list at every step (#451). The bound is a count, so it
    does not depend on the clock: each message is read at most three times."""
    card, asked = _airports_asked()
    messages = [_message(1, "traveller"), card]
    for n in range(pairs):
        messages.append(replace(_message(2 * n + 3, "traveller"), text="four nights"))
        messages.append(_message(2 * n + 4, "layover"))
    counted = _Counted(messages)

    assert open_airport_question(counted, date(2026, 12, 22)) == asked
    assert counted.read <= 3 * len(messages)


def _side_answers() -> dict[str, Widget]:
    """The cards a question about Edinburgh gets outside the trip's own facts."""
    read_on = datetime(2026, 12, 22, tzinfo=UTC)
    cached = [SourceLabel(status="cached", source="A test", captured_at=read_on)]
    return {
        "guide_quotes": Passages(
            kind="passages",
            state="filled",
            place="Edinburgh",
            passages=[
                Passage.model_validate(
                    {
                        "id": "guide-1",
                        "heading": "Eat",
                        "text": "A made-up street has made-up cafes.",
                        "url": "https://en.wikivoyage.org/x",
                        "licence": "CC BY-SA 4.0",
                        "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                        "source_name": "Wikivoyage",
                        "updated_on": "2026-12-22",
                    }
                )
            ],
            sources=cached,
        ),
        "guide_with_nothing_to_quote": Passages(
            kind="passages", state="empty", place="Edinburgh", hidden=True, sources=cached
        ),
        "web_results": WebResults(kind="web_results", state="empty", sources=[]),
    }


@pytest.mark.parametrize("card", _side_answers())
@pytest.mark.parametrize(
    ("text", "still_open"),
    [
        pytest.param("What's Edinburgh like for food?", True, id="about_another_city"),
        pytest.param("I'd fly from Edinburgh, what's the food like?", False, id="leaves_from_it"),
    ],
)
def test_a_side_answer_of_any_kind_keeps_the_airport_question_open(
    card: str, text: str, still_open: bool
) -> None:
    """Codex on #502: a reply with only guide quotes read Edinburgh as the new departure."""
    airports, asked = _airports_asked()
    messages = [
        _message(1, "traveller"),
        airports,
        replace(_message(3, "traveller"), text=text),
        _message(4, "layover", _side_answers()[card]),
    ]

    kept = open_airport_question(messages, date(2026, 12, 22))

    assert kept == (asked if still_open else ())


@pytest.mark.parametrize(
    "said",
    [
        "I can't help with that yet.",
        "Which country is Newport in? Tell Layover, and it will search for it.",
        "Ask about one place at a time, and Layover will search for it.",
        "Ask about one place at a time.",
        'I can\'t help with that. I plan trips: try "Three days in Porto".',
        "What would you like Layover to help with?",
        "Do you want to plan a trip to Rome or Florence, or ask a question about one of them?",
    ],
)
@pytest.mark.parametrize(
    ("text", "still_open"),
    [
        pytest.param("Can I get a taxi in Edinburgh?", True, id="about_another_city"),
        pytest.param("I'd fly from Edinburgh", False, id="leaves_from_it"),
    ],
)
def test_a_side_reply_in_words_keeps_the_airport_question_open(
    said: str, text: str, still_open: bool
) -> None:
    """A reply that is only one of Layover's fixed side lines answers no planning message."""
    airports, asked = _airports_asked()
    messages = [
        _message(1, "traveller"),
        airports,
        replace(_message(3, "traveller"), text=text),
        replace(_message(4, "layover"), text=said),
    ]

    kept = open_airport_question(messages, date(2026, 12, 22))

    assert kept == (asked if still_open else ())


@pytest.mark.parametrize("pairs", [50, 500])
def test_a_long_run_of_town_questions_reads_each_message_a_few_times(pairs: int) -> None:
    """The same for the walk back through "which town?" answers (#451)."""
    messages = []
    for n in range(pairs):
        messages.append(replace(_message(2 * n + 1, "traveller"), text="Zzyzx"))
        reply = _message(2 * n + 2, "layover")
        messages.append(replace(reply, text=UNKNOWN_TEXT.format(out="carry on")))
    counted = _Counted(messages)

    state = PlaceState.from_stored(counted, None, (), asked_town=True)

    assert state.asked_about == "Zzyzx"
    assert counted.read <= 6 * len(messages)


@pytest.mark.parametrize(
    "rest",
    [
        # The four of #501, which the budget parser already reads (#496).
        "\u00a3800 for us both",
        "\u00a3800 for two travellers",
        "\u00a3800 for two in total",
        "\u00a3800 for two altogether",
        # And what already was a yes: words after a party, or after the amount.
        "\u00a3800 for the two of us",
        "\u00a3800 for two nights",
        "\u00a3800 for two children",
        "\u00a3800 budget",
        "roughly \u00a3800 all in",
        # Every way `parse_budget` reads pounds (round 1 of the gate's review).
        "\u00a31.5k",
        "800 quid",
        "1.5k pounds in total",
        "800 gbp",
        "gbp 800",
    ],
)
def test_a_budget_after_yes_is_understood(rest: str) -> None:
    assert read_answer(f"yes, {rest}", offer_for(LISBON, None)) == Answer("yes", rest)
