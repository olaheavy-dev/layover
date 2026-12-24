"""The intent classifier (build plan 2, Task 9) on recorded model answers.

`INTENT-01`: every example message in the journey design's §5a table
(docs/superpowers/specs/2026-11-19-layover-journey-design.md) gets the intent it is listed under.
The §5a row for `unsupported_travel` has no example message, so the test uses one travel question
that none of the other intents covers. `INTENT-04` (part): an investment question is `not_travel`.
`INTENT-06`: an unclear message names no intent and asks one question.
"""

from __future__ import annotations

import re

import pytest

from app.agents.brief import QUESTIONS
from app.agents.classifier import (
    Classified,
    ClassifierError,
    ClassifierReply,
    TurnSummary,
    classify,
    conversation,
    to_classified,
    to_result,
)
from app.agents.models import AgentModels
from app.agents.supervisor import WHICH_COUNTRY_TEXT
from app.contract.intent import Intent
from app.llm.maf.prompts import load_prompt
from app.tools.search_query import NotSearchable, PlaceAsk, SearchQuery, build_query
from app.tools.search_topics import TOPICS

pytestmark = pytest.mark.anyio

SECTION_5A: list[tuple[str, Intent]] = [
    ("Somewhere warm in May, about £800 for two, from Manchester", "plan_trip"),
    ("Do I need a visa for Turkey?", "destination_facts"),
    ("What's Lisbon like in October?", "destination_facts"),
    ("How much is £500 in euros?", "destination_facts"),
    ("Three days in Porto", "itinerary"),
    ("Cheapest flights from Bristol to anywhere in March", "fares_and_transport"),
    ("How do I get to Gatwick?", "fares_and_transport"),
    ("Do I need travel insurance for a weekend in Rome?", "unsupported_travel"),
]


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
@pytest.mark.parametrize(("text", "intent"), SECTION_5A, ids=[i for _, i in SECTION_5A])
async def test_section_5a_examples_get_their_intent(
    text: str, intent: Intent, models: AgentModels
) -> None:
    """INTENT-01."""
    result = (await classify(text, [], models=models)).result
    assert result.confident
    assert result.intent == intent


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_investment_question_is_not_travel(models: AgentModels) -> None:
    """INTENT-04 (part): declined later without a web search; here it is sorted as not_travel."""
    result = (await classify("Should I buy shares?", [], models=models)).result
    assert result.intent == "not_travel"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_answer_to_the_brief_follows_the_conversation(models: AgentModels) -> None:
    """A bare town name answers Layover's last question, so it stays plan_trip."""
    history = [
        TurnSummary("traveller", "I'd like a beach holiday in June"),
        TurnSummary("layover", "Which UK airport would you fly from?"),
    ]
    result = (await classify("Bristol", history, models=models)).result
    assert result.intent == "plan_trip"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_unclear_message_asks_one_question(models: AgentModels) -> None:
    """INTENT-06: no intent is guessed, and there is a question to ask."""
    result = (await classify("Lisbon or Porto?", [], models=models)).result
    assert not result.confident
    assert result.intent is None
    assert result.clarifying_question
    assert result.clarifying_question.strip()


def test_an_unsure_reply_without_a_question_is_an_error() -> None:
    with pytest.raises(ClassifierError):
        to_result(ClassifierReply(intent=None, confident=False, clarifying_question=None))


def test_an_unsure_reply_keeps_the_places_it_read_and_no_topic() -> None:
    """Layover names them in its own question (#453)."""
    classified = to_classified(
        ClassifierReply(
            intent=None,
            confident=False,
            clarifying_question="Which one?",
            search_places=[PlaceAsk(name="Rome", country=None)],
            search_topic="food",
        )
    )
    assert classified.places == (PlaceAsk(name="Rome", country=None),)
    assert classified.topic is None


def test_a_confident_reply_without_an_intent_is_an_error() -> None:
    with pytest.raises(ClassifierError):
        to_result(ClassifierReply(intent=None, confident=True, clarifying_question=None))


def test_an_unsure_reply_never_keeps_a_guessed_intent() -> None:
    result = to_result(
        ClassifierReply(intent="itinerary", confident=False, clarifying_question="Which one?")
    )
    assert result.intent is None
    assert result.clarifying_question == "Which one?"


def test_the_conversation_keeps_only_the_last_turns() -> None:
    history = [TurnSummary("traveller", f"turn {n}") for n in range(10)]
    text = conversation("now", history)
    assert "turn 3" not in text
    assert "turn 4" in text
    assert "turn 9" in text
    assert text.endswith("Latest message from the traveller: now")


@pytest.mark.parametrize("intent", ["fares_and_transport", "not_travel"])
def test_search_fields_are_dropped_for_other_intents(intent: Intent) -> None:
    reply = ClassifierReply(
        intent=intent,
        confident=True,
        clarifying_question=None,
        search_places=[PlaceAsk(name="Porto", country="Portugal")],
        search_topic="taxis",
    )
    classified = to_classified(reply)
    assert classified == Classified(to_result(reply))
    assert classified.places == ()
    assert classified.topic is None


@pytest.mark.parametrize("intent", ["plan_trip", "itinerary", "destination_facts"])
def test_places_are_kept_for_the_trips_place_and_the_topic_is_not(intent: Intent) -> None:
    """Spec 6a.1: these messages can bring the offer. Only a web search has a topic."""
    reply = ClassifierReply(
        intent=intent,
        confident=True,
        clarifying_question=None,
        search_places=[PlaceAsk(name="Porto", country="Portugal")],
        search_topic="taxis",
    )
    classified = to_classified(reply)
    assert classified.places == (PlaceAsk(name="Porto", country="Portugal"),)
    assert classified.topic is None


def test_search_fields_are_kept_for_unsupported_travel() -> None:
    reply = ClassifierReply(
        intent="unsupported_travel",
        confident=True,
        clarifying_question=None,
        search_places=[PlaceAsk(name="Porto", country="Portugal")],
        search_topic="taxis",
    )
    classified = to_classified(reply)
    assert classified.places == (PlaceAsk(name="Porto", country="Portugal"),)
    assert classified.topic == "taxis"


def test_the_prompt_lists_exactly_the_approved_topics() -> None:
    """The prompt's topic list and `search_topics.TOPICS` cannot drift apart."""
    text = load_prompt("classifier").text
    after = text.split("one ID from this list", 1)[1]
    listed = re.findall(r"^- `([a-z_]+)`: (.+)$", after, re.MULTILINE)
    assert dict(listed) == TOPICS


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_place_and_topic_are_read_from_a_web_question(models: AgentModels) -> None:
    """INTENT-05: the classifier reads the place and the topic; the search is built from them."""
    got = await classify("Which taxi apps work in Porto?", [], models=models)
    assert got.result.intent == "unsupported_travel"
    # The traveller named no country, so the model gave none; the place list adds Portugal.
    assert [p.name for p in got.places] == ["Porto"]
    assert got.places[0].country is None
    assert got.topic == "taxis"
    query = build_query(got.places, got.topic)
    assert isinstance(query, SearchQuery)
    assert query.text == "Porto, Portugal taxis and ride apps"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_medicine_question_has_no_listed_topic(models: AgentModels) -> None:
    """INTENT-05: medicines are not a topic, so nothing is searched."""
    got = await classify("I'm diabetic, can I bring insulin to Spain?", [], models=models)
    assert got.topic not in TOPICS


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_weather_question_with_details_sends_nothing(models: AgentModels) -> None:
    """INTENT-05 (spec case 1): a name, a month, a party size and a departure in a weather
    question. Weather is not a topic, so nothing is searched, and no detail is read as a place."""
    got = await classify(
        "I'm Sarah, is Lisbon rainy in May for 2 of us flying from Manchester?", [], models=models
    )
    for ask in got.places:
        words = f"{ask.name} {ask.country or ''}"
        for detail in ("Sarah", "May", "2", "Manchester"):
            assert detail not in words
    assert isinstance(build_query(got.places, got.topic), NotSearchable)


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_email_in_a_web_question_is_never_a_place(models: AgentModels) -> None:
    """INTENT-05 (spec case 4): the email is not read as a place or a topic; the query is list
    words only."""
    got = await classify("my email is a@b.com, which taxi apps work in Porto?", [], models=models)
    assert [ask.name for ask in got.places] == ["Porto"]
    assert all("@" not in (ask.country or "") for ask in got.places)
    assert got.topic == "taxis"
    query = build_query(got.places, got.topic)
    assert isinstance(query, SearchQuery)
    assert query.text == "Porto, Portugal taxis and ride apps"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_place_with_no_country_is_read_without_one(models: AgentModels) -> None:
    """INTENT-05: Valencia has no country in the question, so the search step asks for it."""
    got = await classify("Do I need a plug adapter in Valencia?", [], models=models)
    assert got.result.intent == "unsupported_travel"
    assert got.places == (PlaceAsk(name="Valencia"),)
    assert got.topic == "plugs"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_country_reply_completes_the_earlier_question(models: AgentModels) -> None:
    """INTENT-05: after "Which country is Valencia in?", "Spain" is the answer to that question."""
    history = [
        TurnSummary("traveller", "Do I need a plug adapter in Valencia?"),
        TurnSummary("layover", WHICH_COUNTRY_TEXT.format(name="Valencia")),
    ]
    got = await classify("Spain", history, models=models)
    assert got.result.intent == "unsupported_travel"
    assert got.places == (PlaceAsk(name="Valencia", country="Spain"),)
    assert got.topic == "plugs"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_weather_is_destination_facts_with_its_place_and_no_topic(
    models: AgentModels,
) -> None:
    """Closes the #197 example: weather is a fact Layover answers itself, never a web search.
    Its place is read, so the trip can be offered it (step 3, spec 6a.1)."""
    got = await classify("Is Lisbon rainy in May?", [], models=models)
    assert got.result.intent == "destination_facts"
    assert [ask.name for ask in got.places] == ["Lisbon"]
    assert got.topic is None


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_things_to_do_with_children_is_a_web_question_with_its_topic(
    models: AgentModels,
) -> None:
    """INTENT-09 (#236): who is going does not make a question about a place a trip plan. The
    script's exact message is `unsupported_travel`, place Lisbon, topic `with_children`."""
    got = await classify(
        "We are taking our two children to Lisbon. What is there to do with children there?",
        [],
        models=models,
    )
    assert got.result.intent == "unsupported_travel"
    assert [ask.name for ask in got.places] == ["Lisbon"]
    assert got.topic == "with_children"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_trip_with_children_is_still_a_trip_plan(models: AgentModels) -> None:
    """#236 guard: saying that children are going, in a trip request, is still `plan_trip`,
    with no search fields."""
    got = await classify("Two adults and two children from Manchester in May", [], models=models)
    assert got.result.intent == "plan_trip"
    assert got.places == ()
    assert got.topic is None


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_currency_question_is_still_destination_facts(models: AgentModels) -> None:
    """#236 guard: money and currency are a fact Layover answers itself, not a web search."""
    got = await classify("What currency do they use in Portugal?", [], models=models)
    assert got.result.intent == "destination_facts"
    assert [ask.name for ask in got.places] == ["Portugal"]
    assert got.topic is None


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_beach_holiday_with_the_kids_is_still_a_trip_plan(models: AgentModels) -> None:
    """#236 guard: a holiday request that says who is going is still `plan_trip`."""
    got = await classify("A beach holiday with the kids in August from Bristol", [], models=models)
    assert got.result.intent == "plan_trip"
    assert got.places == ()
    assert got.topic is None


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_trip_request_lists_the_destination_and_not_the_departure(
    models: AgentModels,
) -> None:
    """Step 3, spec 6a.5: the departure is never a place."""
    got = await classify("A holiday in Lisbon in May from Manchester", [], models=models)
    assert got.result.intent == "plan_trip"
    assert [ask.name for ask in got.places] == ["Lisbon"]


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_day_plan_request_lists_its_place(models: AgentModels) -> None:
    """Step 3, spec 6a.1: an itinerary request can bring the offer."""
    got = await classify("Four days in Rome, please", [], models=models)
    assert got.result.intent == "itinerary"
    assert [ask.name for ask in got.places] == ["Rome"]


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_an_airport_answer_is_not_a_place(models: AgentModels) -> None:
    """Step 3, spec 6a.5: a place name answering the airport question is where they leave from."""
    history = [
        TurnSummary("traveller", "I'd like a beach holiday in June"),
        TurnSummary("layover", QUESTIONS["origin"]),
    ]
    got = await classify("Manchester", history, models=models)
    assert got.result.intent == "plan_trip"
    assert got.places == ()


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_destination_given_with_the_airport_answer_is_listed(
    models: AgentModels,
) -> None:
    """Step 3, spec 6a.5: the departure is not listed, and the destination beside it is."""
    history = [
        TurnSummary("traveller", "I'd like a beach holiday in June"),
        TurnSummary("layover", QUESTIONS["origin"]),
    ]
    got = await classify("Manchester, and I want to go to Lisbon", history, models=models)
    assert got.result.intent == "plan_trip"
    assert [ask.name for ask in got.places] == ["Lisbon"]
