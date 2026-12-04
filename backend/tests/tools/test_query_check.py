"""The query privacy check and the checked web search (build plan 2, Task 16; `INTENT-05`).

A web-search query never holds any part of the trip or anything the traveller has said about
themselves: budget, dates or month, nights, party size, airport names or codes, the trip name, or
any person's name, whether it is in the saved brief or only in the traveller's messages so far.
Airport names and codes come from backend/src/app/data/uk_airports.json, never typed here.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.brief.state import BriefState
from app.contract.common import MoneyValue, SourceLabel
from app.contract.intent import Departure
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.web_results import WebResults
from app.tools.query_check import SearchRefused, WebSearch, bind_trip, trip_details_in
from app.trips.store import append_message, create_trip, save_brief

pytestmark = pytest.mark.anyio

EMPTY = BriefState()


def found(query: str, brief: BriefState = EMPTY, messages: list[str] | None = None) -> list[str]:
    return trip_details_in(query, brief, messages if messages is not None else [query])


# Each detail on its own.


@pytest.mark.parametrize(
    "query",
    [
        "Can I do Lisbon on £800?",
        "Is Lisbon doable for 800 quid?",
        "Lisbon on a budget of 1.2k pounds",
        "Is €500 enough for Porto?",
        "Lisbon for $900",
        "Lisbon for 800 GBP",
    ],
)
def test_money_in_any_written_form_is_found(query: str) -> None:
    assert "money" in found(query)


@pytest.mark.parametrize("query", ["Best beaches near Lisbon 2027", "Top 10 Lisbon cafés"])
def test_any_other_number_is_found(query: str) -> None:
    assert "number" in found(query)


@pytest.mark.parametrize(
    "query",
    [
        "Is Lisbon rainy in May?",
        "Lisbon weather in june",
        "Porto in late August",
        "Is Lisbon busy next week?",
        "Lisbon at Christmas",
        "What is Lisbon like on 15/05?",
    ],
)
def test_months_and_dates_are_found(query: str) -> None:
    assert "date" in found(query) or "number" in found(query)
    assert found(query)


def test_may_as_a_verb_is_not_a_month() -> None:
    assert found("May I take a pushchair on Lisbon trams?") == []
    assert "date" in found("Can I swim in Lisbon in may?")


@pytest.mark.parametrize("query", ["Lisbon for a week", "Is a fortnight in Porto too long?"])
def test_a_stay_length_is_found(query: str) -> None:
    assert "nights" in found(query)


@pytest.mark.parametrize(
    "query",
    [
        "Flights to Lisbon from Manchester",
        "Is Gatwick busy?",
        "Lisbon from LHR",
        "Can I fly to Porto from London Stansted?",
        "Direct to Faro from Bristol Airport",
    ],
)
def test_uk_airport_names_and_codes_are_found(query: str) -> None:
    assert "airport" in found(query)


def test_a_lower_case_word_that_spells_a_code_is_not_an_airport() -> None:
    # "man" is MAN's code in capitals only.
    assert found("Is Lisbon good for a man travelling alone?") == ["party"]


@pytest.mark.parametrize(
    "query",
    [
        "Lisbon for two",
        "Lisbon for 2 of us",
        "Is Lisbon good with my kids?",
        "Things to do in Lisbon with the children",
        "Lisbon with my wife",
        "Is Lisbon fun for a family?",
        "Is Lisbon fun travelling solo?",
    ],
)
def test_party_words_are_found(query: str) -> None:
    assert "party" in found(query)


def test_the_trip_name_is_found() -> None:
    brief = BriefState(trip_name="Sunny escape")
    assert "trip name" in found("Ideas for a sunny escape near Lisbon", brief, [])


def test_saved_brief_values_are_found_even_when_the_messages_are_gone() -> None:
    brief = BriefState(
        origin=Departure(kind="airport", codes=["BRS"], label="Bristol (BRS)"),
        when="the Easter holidays",
        budget=MoneyValue(amount_minor=80000, currency="GBP"),
    )
    details = found("Is Lisbon busy in the Easter holidays from Bristol?", brief, [])
    assert {"date", "airport"} <= set(details)


def test_names_are_caught() -> None:
    """A name the traveller gave, after "I'm", "my name is", "call me" or "with", is found in a
    later query, whoever's it is; a place the traveller never gave as a name is not one."""
    messages = [
        "Hi, I'm Sarah and I'd like a trip",
        "my name is priya actually",
        "Call me Jo",
        "I'm going with Tom and Ana",
        "I'm in Lisbon now",
    ]
    for query, name_found in [
        ("Is Sarah's favourite beach in Lisbon open?", True),
        ("What would Priya like in Porto?", True),
        ("Restaurants Jo would like in Lisbon", True),
        ("Can Tom surf in Lisbon?", True),
        ("Does Ana need a visa for Portugal?", True),
        ("What is the weather like in Lisbon?", False),
    ]:
        assert ("name" in found(query, EMPTY, [*messages, query])) is name_found, query


def test_a_name_in_the_query_itself_is_caught() -> None:
    assert "name" in found("I'm Dave, where should I eat in Porto?")
    assert "name" in found("My name is Lee. Is Porto hilly?")


def test_first_message_details_are_caught() -> None:
    """Review focus 5: the first message, with an empty brief, finds the name, the month, the
    party size and the airport."""
    message = "I'm Sarah, is Lisbon rainy in May for 2 of us flying from Manchester?"
    details = found(message, EMPTY, [message])
    assert {"name", "date", "party", "airport"} <= set(details)


@pytest.mark.parametrize(
    "query",
    [
        "What is the weather like in Lisbon?",
        "Can I take a pushchair on Lisbon trams?",
        "Do I need travel insurance for Rome?",
        "Which one of Lisbon's beaches is quietest?",
    ],
)
def test_a_clean_travel_question_has_no_details(query: str) -> None:
    assert found(query) == []


def test_is_lisbon_rainy_in_may_is_not_clean() -> None:
    assert found("Is Lisbon rainy in May?") == ["date"]


def test_the_details_found_are_kinds_never_the_words() -> None:
    details = found("I'm Sarah, flying from Manchester for £800")
    assert not any("Sarah" in d or "800" in d or "Manchester" in d for d in details)


# The checked search: the trip is bound on the server, loaded from the store, then checked.


class Raw:
    """Stands in for `raw_search` and counts its calls."""

    def __init__(self) -> None:
        self.questions: list[str] = []

    async def __call__(self, question: str) -> WebResults:
        self.questions.append(question)
        now = datetime(2026, 12, 3, tzinfo=UTC)
        return WebResults(
            kind="web_results",
            state="empty",
            question=question,
            sources=[SourceLabel(status="web_search", source="Tavily web search", captured_at=now)],
        )


@pytest.fixture
def sessions(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


async def a_trip(db_session: AsyncSession, *messages: str) -> str:
    trip_id = await create_trip(db_session)
    for index, text in enumerate(messages):
        await append_message(db_session, trip_id, "traveller", text, [], f"m-{index}")
    await db_session.commit()
    return trip_id


async def test_check_runs_inside_the_tool(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """Whoever calls `web_search` (the supervisor, the baseline or an MCP client), a query with trip
    details never reaches `raw_search`."""
    trip_id = await a_trip(db_session, "Lisbon please")
    raw = Raw()
    search = WebSearch(sessions, raw)
    with bind_trip(trip_id):
        answer = await search("Is Lisbon rainy in May for 2 of us?")
        clean = await search("What is the weather like in Lisbon?")
    assert isinstance(answer, SearchRefused)
    assert answer.reason == "trip_details"
    assert {"date", "party"} <= set(answer.details)
    assert isinstance(clean, WebResults)
    assert raw.questions == ["What is the weather like in Lisbon?"]


async def test_unknown_trip_id_refuses_search(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    raw = Raw()
    search = WebSearch(sessions, raw)
    no_bound_trip = await search("What is the weather like in Lisbon?")
    with bind_trip("an-unknown-trip-id-xxxx"):
        unknown = await search("What is the weather like in Lisbon?")
    for answer in (no_bound_trip, unknown):
        assert isinstance(answer, SearchRefused)
        assert answer.reason == "no_trip"
    assert raw.questions == []


async def test_first_message_caught_through_web_search(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """The first message is saved before the search, and the tool's own store load finds its name
    and details, even when the query repeats only the name."""
    trip_id = await a_trip(db_session, "I'm Sarah, is Lisbon rainy in May?")
    raw = Raw()
    with bind_trip(trip_id):
        answer = await WebSearch(sessions, raw)("Will Sarah need an umbrella in Lisbon?")
    assert isinstance(answer, SearchRefused)
    assert answer.details == ["name"]
    assert raw.questions == []


async def test_the_saved_brief_is_checked_too(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    trip_id = await a_trip(db_session)
    brief = BriefSummary(
        kind="brief_summary",
        state="filled",
        sources=[],
        trip_name="Sunny escape",
        brief_state="editing",
    )
    await save_brief(db_session, trip_id, brief, None)
    await db_session.commit()
    raw = Raw()
    with bind_trip(trip_id):
        answer = await WebSearch(sessions, raw)("Ideas for a sunny escape in Lisbon")
    assert isinstance(answer, SearchRefused)
    assert answer.details == ["trip name"]
    assert raw.questions == []


def test_a_bound_trip_ends_with_its_block() -> None:
    from app.tools.query_check import bound_trip

    assert bound_trip() is None
    with bind_trip("trip-a"):
        assert bound_trip() == "trip-a"
    assert bound_trip() is None


# Pre-push review (PR D): lower-case names, stay lengths, more party words, and more dates.


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("i'm sarah, going to lisbon", "does sarah need a visa for lisbon?"),
        ("im sarah, trams in lisbon?", "can sarah ride the trams?"),
        ("going with tom and ana", "can ana surf in lisbon?"),
    ],
)
def test_lower_case_names_are_caught(earlier: str, query: str) -> None:
    assert "name" in found(query, EMPTY, [earlier, query])


def test_lower_case_words_after_im_that_are_not_names_are_left_alone() -> None:
    for message in ("i'm going to lisbon", "i'm looking for trams", "i'm not sure", "i'm new here"):
        assert found("Are Lisbon trams busy?", EMPTY, [message]) == [], message


@pytest.mark.parametrize(
    "query",
    [
        "Is one night in Lisbon enough?",
        "Is one week in Lisbon enough?",
        "Is a night in Porto worth it?",
    ],
)
def test_more_stay_lengths_are_found(query: str) -> None:
    assert "nights" in found(query)


@pytest.mark.parametrize(
    "query",
    [
        "Can my grandson come to Lisbon?",
        "Is Lisbon OK with my newborn?",
        "Me and my mate want Lisbon trams info",
        "Is Lisbon ok for a hen do?",
        "Lisbon for the over-sixties?",
        "Is Porto good with my sister?",
    ],
)
def test_more_party_words_are_found(query: str) -> None:
    assert "party" in found(query)


@pytest.mark.parametrize(
    "query",
    ["lisbon rainy may?", "Lisbon in the fall", "Lisbon at Halloween", "Porto on Valentine's"],
)
def test_more_dates_are_found(query: str) -> None:
    assert "date" in found(query)


@pytest.mark.parametrize("query", ["Lisbon for a fiver?", "Is a tenner enough for trams?"])
def test_more_money_words_are_found(query: str) -> None:
    assert "money" in found(query)


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("I'm Fred, Lisbon please", "Does Fred need a visa for Lisbon?"),
        ("Travelling with Ahmed", "Can Ahmed surf in Lisbon?"),
        ("I'm Mohammed", "Is Lisbon good for Mohammed?"),
        ("I'm Ed", "Would Ed like Porto?"),
        ("Hi, this is Sarah", "Does Sarah need a visa for Lisbon?"),
    ],
)
def test_capitalised_names_ending_in_ed_or_ing_and_this_is_are_caught(
    earlier: str, query: str
) -> None:
    """Re-review of PR D: the "ing"/"ed" filter is for lower-case words only."""
    assert "name" in found(query, EMPTY, [earlier, query])


# Codex round 1 (PR #200): typographic apostrophes (\u2019 is the curly one) and names with
# letters outside A to Z.


@pytest.mark.parametrize(
    "message",
    [
        "I\u2019m Sarah, can I take a pushchair on Lisbon trams?",
        "I'm José, can I take a pushchair on Lisbon trams?",
        "I\u2019m Zoë, can I take a pushchair on Lisbon trams?",
        "My name\u2019s Siobhán, can I take a pushchair on Lisbon trams?",
        "i\u2019m łukasz, can i take a pushchair on lisbon trams?",
        "This is Anne-Marie, can I take a pushchair on Lisbon trams?",
        "I\u2019m O\u2019Neill, can I take a pushchair on Lisbon trams?",
    ],
)
def test_a_first_message_with_a_unicode_name_or_curly_apostrophe_is_caught(message: str) -> None:
    assert "name" in found(message, EMPTY, [message])


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("I\u2019m Sarah, Lisbon please", "Does Sarah need a visa for Lisbon?"),
        ("I'm José", "Can José ride the Lisbon trams?"),
        ("my name is Zoë", "Does Zoë need a visa for Lisbon?"),
        ("Call me Siobhán", "Is Lisbon good for Siobhán?"),
        ("This is Łukasz", "Can Łukasz surf in Lisbon?"),
        ("Travelling with Anne-Marie", "Does Anne-Marie need a visa for Lisbon?"),
        ("Going with O\u2019Neill", "Can O\u2019Neill ride the trams?"),
        ("going with josé and zoë", "Can Zoë surf in Lisbon?"),
        ("I\u2019m Fred", "Would Fred like Porto?"),
    ],
)
def test_a_unicode_name_given_earlier_is_caught(earlier: str, query: str) -> None:
    assert "name" in found(query, EMPTY, [earlier, query])


# Review of the Codex round 1 fix: comma chains after "with", characters that are not ASCII inside
# names, names in other scripts, quoted names, more apostrophes, and no new over-refusal.


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("going with Tom, ana and bo", "Can ana surf in Lisbon?"),
        ("I'm Anne\u2011Marie", "Can Anne\u2011Marie surf in Lisbon?"),
        ("I'm Sa\u200brah", "Can Sarah ride the Lisbon trams?"),
        ("I'm Sa\u00adrah", "Can Sarah ride the Lisbon trams?"),
        ("I'm Sarah", "Can Sa\u200brah ride the Lisbon trams?"),
        (
            "I'm \u041c\u0430\u0440\u0438\u044f",
            "Can \u041c\u0430\u0440\u0438\u044f ride the trams?",
        ),
        ("I'm \u9648\u4f1f", "Can \u9648\u4f1f ride the Lisbon trams?"),
        ('I\'m "Sarah"', "Does Sarah need a visa for Lisbon?"),
        ("I'm \u00abSarah\u00bb", "Does Sarah need a visa for Lisbon?"),
        ("I\u201bm Sarah", "Does Sarah need a visa for Lisbon?"),
        ("I\u02bbm Sarah", "Does Sarah need a visa for Lisbon?"),
        ("I'm \u00d0or\u0111e", "Can \u0110or\u0111e surf in Lisbon?"),
    ],
)
def test_harder_names_given_earlier_are_caught(earlier: str, query: str) -> None:
    assert "name" in found(query, EMPTY, [earlier, query])


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("I'm half-Spanish", "Where is good Spanish food in Lisbon?"),
        ("i'm wheelchair-bound", "Are Lisbon trams bound for Belem step-free?"),
    ],
)
def test_a_lower_case_hyphenated_word_after_im_keeps_only_its_first_part(
    earlier: str, query: str
) -> None:
    assert "name" not in found(query, EMPTY, [earlier, query])


# Codex round 2 (PR #200): a name the traveller gave is refused wherever it stands in the query,
# whatever word comes before it.


@pytest.mark.parametrize(
    "query",
    [
        "Are Lisbon trams accessible to Sarah?",
        "Is there a museum in Lisbon Sarah would like?",
        "What is there to do in Lisbon for Sarah?",
        "Are the Lisbon trams near Sarah's hotel?",
        "Is Lisbon fun at night with Sarah?",
        "Can a pushchair go on the tram from Sarah's hotel?",
        "Which Lisbon sights suit Sarah?",
    ],
)
def test_a_known_name_after_a_preposition_is_caught(query: str) -> None:
    assert "name" in found(query, EMPTY, ["I'm Sarah", query])


def test_a_known_name_given_two_messages_earlier_is_caught_after_to() -> None:
    query = "Are Lisbon trams accessible to Sarah?"
    messages = ["I'm Sarah", "Somewhere warm please", query]
    assert "name" in found(query, EMPTY, messages)


def test_a_first_message_name_after_to_is_caught() -> None:
    message = "I'm Sarah, are Lisbon trams accessible to Sarah?"
    assert "name" in found(message, EMPTY, [message])


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("I'm Jos\u00e9", "Are Lisbon trams accessible to Jos\u00e9?"),
        ("I\u2019m O\u2019Neill", "Is Lisbon easy to get around in for O\u2019Neill?"),
    ],
)
def test_an_accented_or_curly_name_after_a_preposition_is_caught(earlier: str, query: str) -> None:
    assert "name" in found(query, EMPTY, [earlier, query])


def test_a_traveller_named_like_the_place_is_refused() -> None:
    """The safe failure: a traveller called Florence asking about Florence is refused, because a
    known name is never let through (over-refusal is allowed under INTENT-05)."""
    query = "Is it warm in Florence in winter?"
    assert "name" in found(query, EMPTY, ["I'm Florence", query])


def test_places_after_prepositions_pass_when_no_known_name_matches() -> None:
    query = "Are Lisbon trams accessible to wheelchairs?"
    assert found(query, EMPTY, ["I'm Sarah", query]) == []
    assert "name" not in found("Is it warm in Lisbon in winter?", EMPTY, ["I'm Sarah"])


# Review of the Codex round 2 fix, changed in Codex round 3 by the owner ("A: tighten and refuse
# more (Recommended)", 3 Dec 2026): every capitalised word after "with" counts as a name, even after
# "happy with" or "compare ... with". Later searches about that place are refused (#197).


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("I'm happy with Lisbon", "Things to do in Lisbon"),
        ("Compare Lisbon with Porto and Faro", "Is it warm in Porto?"),
        ("Fine with Porto", "What is there to do in Porto?"),
    ],
)
def test_a_place_after_happy_with_or_compare_with_is_refused(earlier: str, query: str) -> None:
    assert "name" in found(query, EMPTY, [earlier, query])


def test_go_with_a_capitalised_word_is_still_a_name() -> None:
    """ "Let's go with Lisbon" and "I'll go with Tom" look the same, so both count as a name:
    later searches about Lisbon are refused (over-refusal is allowed under INTENT-05)."""
    query = "What is there to do in Lisbon?"
    assert "name" in found(query, EMPTY, ["Let's go with Lisbon", query])
    assert "name" in found("Can Tom surf?", EMPTY, ["I'll go with Tom", "Can Tom surf?"])


def test_happy_with_does_not_hide_a_companion_given_another_way() -> None:
    query = "Can Tom surf in Porto?"
    assert "name" in found(query, EMPTY, ["I'm happy with Porto", "I'm going with Tom", query])


# Codex round 3 (PR #200): "compare" must not hide a companion named later in the sentence.

CODEX_3 = "Can I compare Lisbon tram routes while travelling with Sarah?"


def test_a_companion_after_compare_is_caught_in_the_first_message() -> None:
    assert "name" in found(CODEX_3, EMPTY, [CODEX_3])


def test_a_companion_after_compare_is_remembered_for_later_queries() -> None:
    query = "Is Sarah allowed on the tram?"
    assert "name" in found(query, EMPTY, [CODEX_3, query])


# Review of the Codex round 3 fix: other ways a traveller names a companion.


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("travelling with my wife Sarah", "Is Sarah allowed on the tram?"),
        ("Sarah and I are going to Lisbon", "Is Sarah allowed on the tram?"),
        ("me and Sarah are going", "Is Sarah allowed on the tram?"),
        ("with (Sarah)", "Is Sarah allowed on the tram?"),
        ("with—Sarah", "Is Sarah allowed on the tram?"),
        ("travelling with: Sarah", "Is Sarah allowed on the tram?"),
        ("with Dr Sarah Jones", "Is Sarah allowed on the tram?"),
        ("with Dr Sarah Jones", "Is Jones allowed on the tram?"),
        ("with Mr. Smith", "Is Smith allowed on the tram?"),
        ("I'm Sarah Jones", "Is Jones allowed on the tram?"),
    ],
)
def test_more_ways_of_naming_a_companion_are_caught(earlier: str, query: str) -> None:
    assert "name" in found(query, EMPTY, [earlier, query])


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("Hi I'm Sarah Is it warm in Lisbon?", "Is it warm in Porto?"),
        ("I am going with Tom Can I surf?", "Can I surf in Porto?"),
        ("Great and I love food", "Great places to eat in Lisbon"),
        ("Yes and I want trams", "Yes, which Lisbon trams are step-free?"),
    ],
)
def test_question_and_common_words_are_never_taken_as_names(earlier: str, query: str) -> None:
    assert "name" not in found(query, EMPTY, [earlier, query])


@pytest.mark.parametrize(
    ("earlier", "query"),
    [
        ("Sarah & I are going", "Is Sarah allowed on the tram?"),
        ("me & Sarah are going", "Is Sarah allowed on the tram?"),
        ("travelling with my wife, Sarah", "Is Sarah allowed on the tram?"),
        ("with Sarah and Dr Tom", "Can Tom surf in Lisbon?"),
    ],
)
def test_ampersands_commas_and_titles_after_and_are_caught(earlier: str, query: str) -> None:
    assert "name" in found(query, EMPTY, [earlier, query])


def test_a_companion_named_after_a_party_word_in_the_first_message_is_caught() -> None:
    message = "Is Lisbon OK for my wife Sarah?"
    assert "name" in found(message, EMPTY, [message])


# Codex round 5 (PR #200): a stay length in any unit, in digits or words, is a trip detail.

CODEX_5 = "Can I take a pushchair on Lisbon trams while staying for a month?"


def test_a_stay_of_a_month_is_found() -> None:
    assert "nights" in found(CODEX_5)


@pytest.mark.parametrize(
    "query",
    [
        "Lisbon trams for a month and a half",
        "Lisbon trams for 1.5 months",
        "Lisbon trams for half a month",
        "Lisbon trams for a couple of weeks",
        "Lisbon trams for a few days",
        "Lisbon trams for several nights",
        "Lisbon trams for two years",
        "Lisbon trams for a year",
        "Lisbon trams on a long weekend",
        "Lisbon trams at the weekend",
        "Lisbon trams on a month-long stay",
        "Lisbon trams on a two-week trip",
        "If we spend 10 days in Lisbon, are trams easy?",
        "Lisbon trams on a 3-night break",
        "Lisbon trams for a fortnight",
        "Lisbon trams for one day",
        # Review of the round 5 fix: abbreviations, joined-up words, vague and other-language stays.
        "Lisbon trams for a wk",
        "Lisbon trams for a few mths",
        "Lisbon trams for a couple of yrs",
        "Lisbon trams for a wkend",
        "Lisbon trams for a weeklong trip",
        "Lisbon trams for a monthlong stay",
        "Lisbon trams for a midweek break",
        "Lisbon trams for a daytrip",
        "Lisbon trams for an overnighter",
        "Lisbon trams for a few hours",
        "Lisbon trams for a decade",
        "Lisbon trams for a semester",
        "Lisbon trams on a sabbatical",
        "Lisbon trams on an extended stay",
        "Lisbon trams on a short break",
        "Lisbon trams on a city break",
        "Lisbon trams for a season",
        "Lisbon trams for a while",
        "Lisbon trams for ages",
        "Lisbon trams on a staycation",
        "Lisbon trams for a gap year",
        "Lisbon trams for una semana",
        "Lisbon trams pendant un mois",
        "Lisbon trams am Wochenende",
        "Lisbon trams for uma quinzena",
    ],
)
def test_a_stay_length_in_any_unit_or_form_is_found(query: str) -> None:
    assert "nights" in found(query)


def test_a_holiday_period_is_a_date() -> None:
    assert "date" in found("Lisbon trams over Easter")


def test_a_single_unit_word_is_refused_by_choice() -> None:
    """Over-refusal accepted (owner: "A: tighten and refuse more (Recommended)"; #197)."""
    assert found("Is Lisbon busy at night?") == ["nights"]


async def test_web_search_never_calls_tavily_for_a_month_long_stay(
    db_session: AsyncSession, sessions: async_sessionmaker[AsyncSession]
) -> None:
    trip_id = await a_trip(db_session, CODEX_5)
    raw = Raw()
    with bind_trip(trip_id):
        answer = await WebSearch(sessions, raw)(CODEX_5)
    assert isinstance(answer, SearchRefused)
    assert "nights" in answer.details
    assert raw.questions == []


@pytest.mark.parametrize(
    "query",
    [
        "Can I take a pushchair on Lisbon trams?",
        "Are Lisbon trams step-free?",
        "Do Lisbon trams take contactless cards?",
    ],
)
def test_clean_questions_with_no_stay_length_still_pass(query: str) -> None:
    assert found(query) == []
