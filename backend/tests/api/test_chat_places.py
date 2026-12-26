"""Agreeing, declining and changing a trip's place in the chat (build step 3, spec 6a; #430).

Real routes, database and graph, with a scripted team in place of the model calls. A message sent
with no script must be answered by code alone: a model call for it fails the run.

Today is fixed at 22 Dec 2026, so "May" is May 2027 (the month reader's rule: the next one).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.agents.brief import (
    CHOOSE_TEXT_WITH_PLACE,
    CONFIRMED_TEXT_WITH_PLACE,
    QUESTIONS,
    SUMMARY_TEXT_WITH_PLACE,
)
from app.agents.classifier import Classified, TurnSummary
from app.agents.place_steps import search_after_pick
from app.agents.research import nothing_found
from app.agents.supervisor import NOT_YET, WHICH_COUNTRY_TEXT, Reply, Team
from app.api import trips as trips_api
from app.brief.state import BriefState, Extracted
from app.chat import run as chat_run
from app.contract.common import SourceLabel
from app.contract.facts import FactKind
from app.contract.intent import Intent, IntentResult
from app.contract.place import PlaceRef
from app.contract.widgets.money import Money
from app.contract.widgets.not_known import NotKnown
from app.settings import Settings
from app.tools.airports import find_departure
from app.tools.place_match import listed_place
from app.tools.query_check import SearchRefused
from app.tools.search_query import PlaceAsk, SearchQuery
from app.tools.search_topics import TOPICS
from app.trips.stored_widgets import read_stored_widget

from .test_chat_run import body, parse, said

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 22)
LABEL = SourceLabel(status="fallback", source="A test")
NEXT_ORIGIN = QUESTIONS["origin"]


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"chat_replies": "agents"})


@pytest.fixture(autouse=True)
def today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_run, "_today", lambda: TODAY)
    monkeypatch.setattr(trips_api, "_today", lambda: TODAY)


@dataclass
class Said:
    """One answered message."""

    events: list[Any]
    trip: dict[str, Any]

    @property
    def text(self) -> str:
        return said(self.events)

    @property
    def widgets(self) -> list[Any]:
        return [e.content for e in self.events if e.type == "ACTIVITY_SNAPSHOT"]

    @property
    def kinds(self) -> list[str]:
        return [w.kind for w in self.widgets]

    @property
    def updates(self) -> list[Any]:
        return [e.value for e in self.events if e.type == "CUSTOM" and e.name == "trip_update"]

    @property
    def offer(self) -> Any:
        [widget] = [w for w in self.widgets if w.kind == "place_offer"]
        return widget

    @property
    def place(self) -> str | None:
        return self.trip["place"]["name"] if self.trip["place"] else None


@dataclass
class Chat:
    app: FastAPI
    client: httpx.AsyncClient
    trip_id: str | None = None
    count: int = 0
    calls: list[str] = field(default_factory=list)
    # What the research agent answers a question about a place with (tests/agents has the real
    # one).
    answer: Callable[[], Reply] = nothing_found
    lookups: tuple[FactKind, ...] = ()
    asked_about: list[str] = field(default_factory=list)  # the places the research step was given
    asked_in: list[str] = field(default_factory=list)  # and the country of each
    searched: list[str] = field(default_factory=list)  # what the web search was asked for
    questions: list[str] = field(default_factory=list)  # and the questions

    async def say(
        self,
        text: str,
        intent: Intent | None = None,
        places: Sequence[str | tuple[str, str]] = (),
        extracted: Extracted | None = None,
        message_id: str | None = None,
        topic: str | None = None,
    ) -> Said:
        asks = tuple(
            PlaceAsk(name=p) if isinstance(p, str) else PlaceAsk(name=p[0], country=p[1])
            for p in places
        )

        async def classify(said_text: str, history: Sequence[TurnSummary]) -> Classified:
            self.calls.append("classify")
            assert intent is not None, "the classifier was not expected to run"
            return Classified(IntentResult(intent=intent, confident=True), asks, topic)

        async def extract(said_text: str, state: BriefState, last: str | None) -> Extracted:
            self.calls.append(f"extract: {said_text}")
            assert extracted is not None, "the brief agent was not expected to run"
            return extracted

        async def research(*args: Any) -> Reply:
            self.calls.append("research")
            self.asked_about.append(args[1].name)
            self.asked_in.append(args[1].country)
            self.questions.append(args[0])
            on_tool = args[-1]
            for kind in self.lookups:
                on_tool(kind, True)
            return self.answer()

        async def search(query: SearchQuery) -> SearchRefused:
            self.searched.append(query.label)
            return SearchRefused(reason="no_trip")

        self.app.state.team = Team(classify, extract, search=search, research=research)
        self.calls.clear()
        if message_id is None:
            self.count += 1
            message_id = f"m-{self.count}"
        url = "/v1/chat" if self.trip_id is None else f"/v1/trips/{self.trip_id}/chat"
        events = parse((await self.client.post(url, json=body(text, message_id))).text)
        assert events[-1].type == "RUN_FINISHED", events[-1]
        self.trip_id = self.trip_id or events[0].thread_id
        trip = (await self.client.get(f"/v1/trips/{self.trip_id}")).json()
        return Said(events, trip)


@pytest.fixture
def chat(app: FastAPI, db_client: httpx.AsyncClient) -> Chat:
    return Chat(app, db_client)


async def plan(chat: Chat, text: str, *places: str | tuple[str, str], **fields: Any) -> Said:
    return await chat.say(text, "plan_trip", places, Extracted(**fields))


async def about_lisbon(chat: Chat) -> Said:
    """A trip about Lisbon, May 2027, asked for and agreed."""
    await plan(chat, "Lisbon in May", "Lisbon", when="May")
    return await chat.say("Yes, use Lisbon")


def full_brief(**more: Any) -> dict[str, Any]:
    return {
        "origin": find_departure("MAN"),
        "when": "May",
        "nights": 4,
        "adults": 2,
        "feel": "warm",
        **more,
    }


def budget() -> Any:
    from app.brief.budget import parse_budget

    return parse_budget("£800")


async def test_a_planning_message_with_a_place_gets_the_offer(chat: Chat) -> None:
    reply = await plan(chat, "A holiday in Lisbon in May", "Lisbon", when="May", adults=2)
    assert reply.kinds == ["place_offer"]
    assert reply.offer.question == "Plan this trip around Lisbon?"
    assert NEXT_ORIGIN not in reply.text
    assert (reply.trip["brief"]["when"], reply.trip["brief"]["adults"]) == ("May", 2)
    assert reply.place is None


async def test_yes_saves_the_place_and_asks_the_next_brief_question(chat: Chat) -> None:
    await plan(chat, "A holiday in Lisbon in May", "Lisbon", when="May")
    reply = await chat.say("yes")
    assert chat.calls == []
    assert reply.text == f"Your trip is now about Lisbon. {NEXT_ORIGIN}"
    assert reply.place == "Lisbon"
    assert reply.trip["place"]["country_code"] == "PT"
    assert reply.trip["name"] == "Lisbon, May 2027"
    [update] = reply.updates
    assert update.place.id == "Q597"
    assert (update.name, update.month_key) == ("Lisbon, May 2027", "2027-05")


async def test_the_trip_update_says_which_date_has_passed(chat: Chat) -> None:
    """Today is 22 December 2026, so November 2026 is over."""
    await plan(chat, "Lisbon in November 2026", "Lisbon", when="November 2026")
    reply = await chat.say("yes")
    [update] = reply.updates
    assert (update.month_key, update.passed_key) == (None, "2026-11")
    assert reply.trip["passed_key"] == "2026-11"


async def test_not_yet_saves_nothing_and_is_not_offered_again(chat: Chat) -> None:
    await chat.say("What's Lisbon like?", "destination_facts", ["Lisbon"])
    reply = await chat.say("Not yet")
    assert chat.calls == []
    assert reply.place is None
    assert "use Lisbon" in reply.text
    assert reply.text.endswith(NEXT_ORIGIN)
    assert reply.updates == []
    again = await chat.say("Is Lisbon hilly?", "destination_facts", ["Lisbon"])
    assert again.kinds == ["not_known"]


async def test_an_itinerary_request_offers_again(chat: Chat) -> None:
    await chat.say("What's Lisbon like?", "destination_facts", ["Lisbon"])
    await chat.say("Not yet")
    reply = await chat.say("Three days in Lisbon", "itinerary", ["Lisbon"])
    assert reply.text == NOT_YET["itinerary"][0]
    assert reply.kinds == ["not_known", "place_offer"]


async def test_yes_after_the_offer_is_answered_does_not_set_a_place(chat: Chat) -> None:
    await plan(chat, "Lisbon please", "Lisbon")
    await chat.say("Not yet")
    reply = await chat.say("yes", "plan_trip", extracted=Extracted())
    assert reply.place is None
    assert chat.calls[0] == "classify"


async def test_yes_to_the_summary_confirms_the_brief_only(chat: Chat) -> None:
    await plan(chat, "From Manchester", **full_brief(budget=budget()))
    reply = await chat.say("yes")
    assert chat.calls == []
    assert reply.trip["brief"]["brief_state"] == "confirmed"
    assert reply.place is None


async def test_the_offer_and_the_summary_are_never_open_together(chat: Chat) -> None:
    first = await plan(chat, "All of it, to Lisbon", "Lisbon", **full_brief(budget=budget()))
    assert first.kinds == ["place_offer"]
    assert first.trip["brief"]["brief_state"] == "editing"
    reply = await chat.say("yes")
    assert reply.kinds == ["brief_summary"]
    assert reply.trip["brief"]["brief_state"] == "waiting"
    assert reply.widgets[0].trip_name == "Lisbon, May 2027"


async def test_picking_barcelona_for_a_trip_sets_the_place(chat: Chat) -> None:
    asked = await plan(chat, "A week in Barcelona", "Barcelona")
    [choices] = asked.widgets
    assert choices.question == "Which Barcelona should this trip be about?"
    assert choices.sets_place
    reply = await chat.say("Barcelona, Spain")
    assert chat.calls == []
    assert reply.trip["place"]["country"] == "Spain"
    assert reply.text.startswith("Your trip is now about Barcelona.")


async def test_picking_barcelona_after_a_side_question_gets_the_offer(chat: Chat) -> None:
    asked = await chat.say("What's Barcelona like?", "destination_facts", ["Barcelona"])
    assert asked.kinds == ["choices"]
    assert not asked.widgets[0].sets_place
    reply = await chat.say("Barcelona, Spain")
    assert chat.calls == ["research"]
    assert reply.kinds == ["not_known", "place_offer"]
    assert reply.offer.place.country == "Spain"
    assert reply.place is None


async def test_not_yet_on_which_barcelona_sets_nothing(chat: Chat) -> None:
    await plan(chat, "A week in Barcelona", "Barcelona")
    reply = await chat.say("Not yet")
    assert chat.calls == []
    assert reply.place is None
    assert reply.text.endswith(NEXT_ORIGIN)


async def test_lisbon_in_may_from_manchester_offers_lisbon(chat: Chat) -> None:
    reply = await chat.say(
        "Lisbon in May from Manchester",
        "plan_trip",
        ["Lisbon", "Manchester"],
        Extracted(origin=find_departure("Manchester"), when="May"),
    )
    assert reply.kinds == ["place_offer"]
    assert reply.offer.place.name == "Lisbon"


async def test_the_departure_alone_is_never_offered(chat: Chat) -> None:
    reply = await chat.say(
        "Somewhere warm from Manchester",
        "plan_trip",
        ["Manchester"],
        Extracted(origin=find_departure("Manchester")),
    )
    assert reply.kinds == []


async def test_lisbon_or_porto_asks_which(chat: Chat) -> None:
    asked = await plan(chat, "Lisbon or Porto for a holiday", "Lisbon", "Porto")
    [choices] = asked.widgets
    assert [o.label for o in choices.options] == [
        "Lisbon, Portugal",
        "Porto, Portugal",
        "Not yet",
    ]
    reply = await chat.say("Porto")
    assert reply.place == "Porto"


async def test_an_ignored_offer_lapses_and_use_lisbon_still_works(chat: Chat) -> None:
    await plan(chat, "Lisbon maybe", "Lisbon")
    await chat.say("In June", "plan_trip", extracted=Extracted(when="June"))
    lapsed = await chat.say("yes", "plan_trip", extracted=Extracted())
    assert lapsed.place is None
    reply = await chat.say("use Lisbon")
    assert chat.calls == []
    assert reply.place == "Lisbon"


async def test_use_of_a_place_never_offered_is_offered_first(chat: Chat) -> None:
    reply = await plan(chat, "use Lisbon", "Lisbon")
    assert reply.kinds == ["place_offer"]
    assert reply.place is None


async def test_yes_but_in_june_sets_the_place_and_the_month(chat: Chat) -> None:
    await plan(chat, "Lisbon in May", "Lisbon", when="May")
    reply = await chat.say("Yes, but in June", extracted=Extracted(when="June"))
    assert chat.calls == ["extract: but in June"]
    assert reply.place == "Lisbon"
    assert reply.trip["month_key"] == "2027-06"
    assert reply.trip["name"] == "Lisbon, June 2027"


async def test_sorrento_after_positano_is_read_as_a_town_not_an_airport(chat: Chat) -> None:
    first = await plan(chat, "A trip to Positano", "Positano")
    assert "larger town nearby" in first.text
    assert first.widgets == []
    # Neither is on the list. The brief agent, which would read an airport, does not run.
    reply = await chat.say("Sorrento", "plan_trip", ["Sorrento"])
    assert chat.calls == ["classify"]
    assert reply.text == first.text
    listed = await chat.say("Porto")
    assert chat.calls == []
    assert listed.offer.place.name == "Porto"


async def test_carry_on_without_a_place(chat: Chat) -> None:
    await plan(chat, "A trip to Positano", "Positano")
    reply = await chat.say("carry on without a place")
    assert chat.calls == []
    assert reply.text == f"Carrying on without a place. {NEXT_ORIGIN}"
    assert reply.place is None


async def test_change_to_porto_in_september_replaces_may(chat: Chat) -> None:
    await about_lisbon(chat)
    reply = await plan(chat, "change to Porto in September", "Porto", when="September")
    assert reply.offer.question == "Change this trip from Lisbon to Porto?"
    assert (reply.place, reply.trip["month_key"]) == ("Lisbon", "2027-09")
    assert reply.trip["name"] == "Lisbon, September 2027"
    [update] = reply.updates
    assert update.month_key == "2027-09"
    swapped = await chat.say("Yes, change to Porto")
    assert swapped.place == "Porto"
    assert "Lisbon's cards are kept if you go back." in swapped.text
    assert swapped.trip["name"] == "Porto, September 2027"


async def test_a_month_given_later_sends_trip_update(chat: Chat) -> None:
    await plan(chat, "Lisbon please", "Lisbon")
    agreed = await chat.say("yes")
    assert agreed.trip["name"] == "Lisbon"
    reply = await plan(chat, "In May", when="May")
    [update] = reply.updates
    assert (update.place.name, update.name, update.month_key) == (
        "Lisbon",
        "Lisbon, May 2027",
        "2027-05",
    )
    nothing_new = await plan(chat, "Four nights", nights=4)
    assert nothing_new.updates == []


async def test_the_brief_text_with_a_place_makes_no_false_promise(chat: Chat) -> None:
    await about_lisbon(chat)
    choose = await plan(chat, "From London", origin=find_departure("London"))
    assert choose.text == CHOOSE_TEXT_WITH_PLACE
    summary = await plan(chat, "The rest", **full_brief(budget=budget()))
    confirmed = await chat.say("Confirm")
    assert summary.text.endswith(SUMMARY_TEXT_WITH_PLACE)
    assert confirmed.text == CONFIRMED_TEXT_WITH_PLACE.format(name="Lisbon")
    for text in (choose.text, summary.text, confirmed.text):
        assert "Nothing is searched" not in text
        assert "Comparing places" not in text


async def test_a_country_asks_which_town(chat: Chat) -> None:
    reply = await plan(chat, "A holiday in Portugal", "Portugal")
    assert reply.text == (
        "Which town in Portugal should this trip be about? "
        "You can also say “carry on without a place”."
    )
    assert reply.widgets == []
    town = await chat.say("Porto")
    assert chat.calls == []
    assert town.offer.place.name == "Porto"
    assert town.place is None


async def test_an_unknown_place_asks_for_a_larger_town(chat: Chat) -> None:
    reply = await chat.say("What's Positano like?", "destination_facts", ["Positano"])
    assert reply.kinds == ["not_known"]
    assert reply.text == (
        "Layover can't find that place. Try a larger town nearby, or say "
        "“carry on without a place”."
    )


async def test_changing_place_asks_first_and_keep_changes_nothing(chat: Chat) -> None:
    before = await about_lisbon(chat)
    asked = await chat.say("What's Porto like?", "destination_facts", ["Porto"])
    assert asked.offer.replaces == "Lisbon"
    assert asked.place == "Lisbon"
    reply = await chat.say("Keep Lisbon")
    assert chat.calls == []
    assert reply.text.startswith("Your trip stays about Lisbon.")
    assert (reply.place, reply.trip["name"]) == ("Lisbon", before.trip["name"])
    assert reply.updates == []


async def test_a_question_never_writes_the_month_but_a_yes_does(chat: Chat) -> None:
    asked = await chat.say("What's Lisbon like in May?", "destination_facts", ["Lisbon"])
    assert asked.trip["brief"] is None
    assert asked.trip["month_key"] is None
    reply = await chat.say("yes")
    assert reply.text.startswith("Your trip is now about Lisbon. Layover is using May 2027.")
    assert reply.trip["brief"]["when"] == "May 2027"
    assert reply.trip["month_key"] == "2027-05"


async def test_a_month_from_a_question_never_replaces_the_briefs(chat: Chat) -> None:
    await plan(chat, "A trip in June", when="June")
    await chat.say("What's Lisbon like in May?", "destination_facts", ["Lisbon"])
    reply = await chat.say("yes")
    assert reply.trip["month_key"] == "2027-06"
    assert "May" not in reply.text


async def test_a_departure_question_is_not_lost_behind_an_offer(chat: Chat) -> None:
    await plan(chat, "Lisbon from London", "Lisbon", origin=find_departure("London"))
    reply = await chat.say("yes")
    assert reply.kinds == ["choices"]
    assert CHOOSE_TEXT_WITH_PLACE in reply.text


async def test_a_resent_yes_replays_the_same_reply(chat: Chat) -> None:
    await plan(chat, "Lisbon please", "Lisbon")
    first = await chat.say("yes", message_id="yes-1")
    again = await chat.say("yes", message_id="yes-1")
    assert chat.calls == []
    assert again.text == first.text
    assert again.place == "Lisbon"
    assert [m["role"] for m in again.trip["messages"]] == [
        "traveller",
        "layover",
        "traveller",
        "layover",
    ]


async def test_the_summarys_confirm_button_never_sets_a_place(chat: Chat) -> None:
    await plan(chat, "From Manchester", **full_brief(budget=budget()))
    await chat.say("What's Porto like?", "destination_facts", ["Porto"])
    reply = await plan(chat, "Confirm", confirms=True)
    assert reply.place is None
    assert reply.kinds == ["brief_summary"]


async def test_a_month_is_kept_when_the_pick_is_the_yes(chat: Chat) -> None:
    await chat.say("Three days in Barcelona in May", "itinerary", ["Barcelona"])
    reply = await chat.say("Barcelona, Spain")
    assert reply.trip["month_key"] == "2027-05"


@pytest.mark.parametrize("text", ["What may I need in Lisbon?", "We march around Lisbon"])
async def test_may_and_march_as_verbs_give_no_month(chat: Chat, text: str) -> None:
    await chat.say(text, "destination_facts", ["Lisbon"])
    reply = await chat.say("yes")
    assert reply.place == "Lisbon"
    assert reply.trip["month_key"] is None


async def test_an_earlier_question_is_never_read_as_the_departure(chat: Chat) -> None:
    await chat.say("How long is the train from Manchester?", "fares_and_transport")
    await chat.say("What's Lisbon like?", "destination_facts", ["Lisbon"])
    reply = await chat.say("yes")
    assert reply.kinds == []
    assert reply.text.endswith(NEXT_ORIGIN)
    assert reply.trip["departure"] is None


# The review of #430: what is a clear yes, and what may never be written.


async def change_offered(chat: Chat) -> None:
    await about_lisbon(chat)
    await chat.say("What's Porto like?", "destination_facts", ["Porto"])


@pytest.mark.parametrize(
    "text",
    ["Yes, keep Lisbon", "Yes, but I'd rather go to Porto", "yes or no?", "yes, never mind"],
)
async def test_an_unclear_yes_shows_the_same_offer_and_writes_nothing(
    chat: Chat, text: str
) -> None:
    await change_offered(chat)
    reply = await chat.say(text)
    assert chat.calls == []
    assert reply.offer.question == "Change this trip from Lisbon to Porto?"
    assert reply.place == "Lisbon"
    assert reply.updates == []


async def test_a_side_question_never_replaces_a_saved_departure(chat: Chat) -> None:
    await plan(chat, "From Manchester", origin=find_departure("Manchester"))
    await chat.say("How far is Positano from London?", "destination_facts", ["Positano"])
    reply = await chat.say("Not yet")
    assert reply.trip["departure"]["codes"] == ["MAN"]
    assert reply.kinds == []


async def test_carrying_on_keeps_the_saved_departure(chat: Chat) -> None:
    await plan(chat, "From Manchester", origin=find_departure("Manchester"))
    # The brief agent reads no departure here; the words after "from" must not replace it.
    await plan(chat, "Positano, not far from London", "Positano")
    reply = await chat.say("carry on without a place")
    assert reply.trip["departure"]["codes"] == ["MAN"]
    assert reply.kinds == []


@pytest.mark.parametrize("answer", ["Not yet", "yes"])
async def test_a_side_question_never_gives_the_departure(chat: Chat, answer: str) -> None:
    await chat.say("How far is Lisbon from Manchester?", "destination_facts", ["Lisbon"])
    reply = await chat.say(answer)
    assert reply.trip["departure"] is None
    assert reply.text.endswith(NEXT_ORIGIN)


@pytest.mark.parametrize("answer", ["Manchester", "Manchester please", "Manchester, thanks"])
async def test_the_answer_to_the_airport_question_is_never_a_destination(
    chat: Chat, answer: str
) -> None:
    first = await plan(chat, "A holiday please")
    assert first.text == NEXT_ORIGIN
    reply = await plan(chat, answer, "Manchester", origin=find_departure("Manchester"))
    assert "place_offer" not in reply.kinds
    assert reply.trip["departure"]["codes"] == ["MAN"]


async def test_a_destination_given_with_the_airport_is_still_offered(chat: Chat) -> None:
    await plan(chat, "A holiday please")
    reply = await plan(
        chat,
        "Manchester, and I want to go to London",
        "London",
        origin=find_departure("Manchester"),
    )
    [choices] = reply.widgets  # several places are called London
    assert choices.question == "Which London should this trip be about?"


@pytest.mark.parametrize("typed", ["use Lisbon", "change to Lisbon", "Yes, use Lisbon"])
async def test_use_of_an_earlier_place_never_swaps_without_a_new_yes(
    chat: Chat, typed: str
) -> None:
    await plan(chat, "Lisbon please", "Lisbon")
    await chat.say("Not yet")
    await plan(chat, "Porto please", "Porto")
    await chat.say("yes")
    reply = await chat.say(typed)
    assert chat.calls == []
    assert reply.offer.question == "Change this trip from Porto to Lisbon?"
    assert reply.place == "Porto"


@pytest.mark.parametrize("typed", ["Yes, use Lisbon", "change to Lisbon"])
async def test_an_old_offers_label_shows_the_offer_again(chat: Chat, typed: str) -> None:
    await plan(chat, "Lisbon please", "Lisbon")
    await chat.say("In June", "plan_trip", extracted=Extracted(when="June"))
    reply = await chat.say(typed)
    assert chat.calls == []
    assert reply.offer.question == "Plan this trip around Lisbon?"
    assert reply.place is None
    agreed = await chat.say("yes")
    assert agreed.place == "Lisbon"


async def test_several_countries_ask_which_town(chat: Chat) -> None:
    reply = await plan(chat, "Spain or Portugal", "Spain", "Portugal")
    assert reply.text == (
        "Which town in Spain or Portugal should this trip be about? "
        "You can also say “carry on without a place”."
    )


async def test_too_many_named_places_asks_for_one(chat: Chat) -> None:
    names = ("Lisbon", "Barcelona", "Rome", "Paris")
    reply = await plan(chat, "Lisbon, Barcelona, Rome or Paris", *names)
    assert reply.text.startswith("Name one place at a time")
    assert "called" not in reply.text


async def test_a_replay_sends_the_trips_name_and_month_without_a_place(chat: Chat) -> None:
    await plan(chat, "In May", when="May")
    again = await plan(chat, "In May")
    replay = await chat.say("In May", message_id="m-2")
    assert again.updates == []
    [update] = replay.updates
    assert (update.place, update.month_key) == (None, "2027-05")


async def test_the_month_survives_an_offer_shown_again(chat: Chat) -> None:
    await chat.say("What's Lisbon like in May?", "destination_facts", ["Lisbon"])
    await chat.say("yes or no?")
    reply = await chat.say("yes")
    assert reply.trip["month_key"] == "2027-05"


# The second review of #430: where a yes takes its month, and what counts as the departure.


@pytest.mark.parametrize(
    ("first", "second", "month"), [("May", "June", "06"), ("June", "May", "05")]
)
async def test_a_yes_takes_the_month_of_the_message_the_offer_answered(
    chat: Chat, first: str, second: str, month: str
) -> None:
    await chat.say(f"What's Lisbon like in {first}?", "destination_facts", ["Lisbon"])
    await chat.say(f"And Lisbon in {second}?", "destination_facts", ["Lisbon"])
    reply = await chat.say("yes")
    assert reply.trip["month_key"] == f"2027-{month}"


@pytest.mark.parametrize(
    ("first", "second", "month"), [("May", "June", "06"), ("June", "May", "05")]
)
async def test_another_question_after_which_barcelona_is_not_a_pick(
    chat: Chat, first: str, second: str, month: str
) -> None:
    await chat.say(f"What's Barcelona like in {first}?", "destination_facts", ["Barcelona"])
    await chat.say(f"What's Lisbon like in {second}?", "destination_facts", ["Lisbon"])
    reply = await chat.say("yes")
    assert reply.trip["month_key"] == f"2027-{month}"


async def test_a_pick_takes_the_month_of_the_question_before_it(chat: Chat) -> None:
    await chat.say("What's Barcelona like in May?", "destination_facts", ["Barcelona"])
    await chat.say("Barcelona, Spain")
    await chat.say("yes?")
    reply = await chat.say("yes")
    assert reply.trip["month_key"] == "2027-05"


@pytest.mark.parametrize("text", ["What's Edinburgh like?", "Edinburgh for a weekend"])
async def test_a_place_asked_about_after_the_airport_question_is_still_offered(
    chat: Chat, text: str
) -> None:
    await plan(chat, "A holiday please")
    reply = await chat.say(text, "destination_facts", ["Edinburgh"])
    assert "place_offer" in reply.kinds or "choices" in reply.kinds


async def test_a_destination_given_with_the_departure_after_the_airport_question(
    chat: Chat,
) -> None:
    await plan(chat, "A holiday please")
    reply = await chat.say(
        "Edinburgh for a weekend, from Manchester",
        "plan_trip",
        ["Edinburgh", "Manchester"],
        Extracted(origin=find_departure("Manchester")),
    )
    assert reply.kinds in (["place_offer"], ["choices"])
    assert "Manchester" not in str(reply.widgets)


@pytest.mark.parametrize("origin", [None, find_departure("London Heathrow")])
async def test_a_name_after_from_is_not_asked_about_as_a_destination(
    chat: Chat, origin: Any
) -> None:
    """The classifier listed "London" from "from London Heathrow": no "Which London?"."""
    await plan(chat, "A holiday please")
    reply = await chat.say(
        "A holiday from London Heathrow", "plan_trip", ["London"], Extracted(origin=origin)
    )
    assert "choices" not in reply.kinds or "Which London" not in str(reply.widgets)
    assert "place_offer" not in reply.kinds


async def test_edinburgh_is_kept_when_no_departure_is_read(chat: Chat) -> None:
    await plan(chat, "A holiday please")
    reply = await chat.say(
        "Edinburgh for a weekend, from Manchester",
        "plan_trip",
        ["Edinburgh", "Manchester"],
        Extracted(),
    )
    assert "Edinburgh" in str(reply.widgets)
    assert "Manchester" not in str(reply.widgets)


@pytest.mark.parametrize("text", ["yes \U0001f44e", "yes \u274c", "yes?"])
async def test_a_doubtful_yes_shows_the_offer_again(chat: Chat, text: str) -> None:
    await plan(chat, "Lisbon please", "Lisbon")
    reply = await chat.say(text)
    assert reply.offer.question == "Plan this trip around Lisbon?"
    assert reply.place is None


@pytest.mark.parametrize("word", ["ok", "sure", "yeah"])
async def test_a_short_yes_after_another_question_is_read_as_before(chat: Chat, word: str) -> None:
    summary = await plan(chat, "From Manchester", **full_brief(budget=budget()))
    assert summary.kinds == ["brief_summary"]
    reply = await chat.say(word, "plan_trip", extracted=Extracted())
    assert chat.calls[0] == "classify"
    assert reply.trip["brief"]["brief_state"] == "waiting"


async def test_the_departure_in_the_message_that_brought_the_offer_survives_the_yes(
    chat: Chat,
) -> None:
    await plan(chat, "Plan Lisbon from London", "Lisbon", "London", origin=find_departure("London"))
    reply = await chat.say("yes")
    assert reply.kinds == ["choices"]
    assert reply.place == "Lisbon"


# A town question keeps the month of the question that led to it. Working: the test's today is
# 2026-12-22, so "May" is 2027-05 and "June" is 2027-06. Source: `travel_time` reads a month
# with no year as its next occurrence.


async def ask_about(chat: Chat, text: str, *places: str) -> Said:
    return await chat.say(text, "destination_facts", places)


async def agreed_month(chat: Chat, answer: str = "yes") -> str | None:
    reply = await chat.say(answer)
    assert reply.place is not None
    month: str | None = reply.trip["month_key"]
    return month


async def test_a_town_answer_keeps_the_questions_month(chat: Chat) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    offered = await chat.say("Porto")
    assert offered.trip["month_key"] is None  # a question alone never writes it
    assert await agreed_month(chat, "Yes, use Porto") == "2027-05"


async def test_a_town_answer_then_which_one_keeps_the_month(chat: Chat) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    which = await chat.say("Lagos")
    assert which.kinds == ["choices"]
    reply = await chat.say("Lagos, Portugal")
    if reply.place is None:  # a question's "which one?" is followed by the offer
        reply = await chat.say("yes")
    assert (reply.place, reply.trip["month_key"]) == ("Lagos", "2027-05")


async def test_two_town_questions_in_a_row_keep_the_month(chat: Chat) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    again = await chat.say("Sorrento", "plan_trip", ["Sorrento"])
    assert "larger town nearby" in again.text
    await chat.say("Porto")
    assert await agreed_month(chat) == "2027-05"


async def test_an_unknown_place_then_a_town_keeps_the_month(chat: Chat) -> None:
    await ask_about(chat, "What's Positano like in May?", "Positano")
    await chat.say("Porto")
    assert await agreed_month(chat) == "2027-05"


async def test_a_month_in_the_town_answer_wins(chat: Chat) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    await ask_about(chat, "Porto, in June", "Porto")
    assert await agreed_month(chat) == "2027-06"


@pytest.mark.parametrize("country", ["Portugal", "Japan"])
async def test_a_new_request_takes_no_month_from_an_earlier_town_question(
    chat: Chat, country: str
) -> None:
    await ask_about(chat, "What's Japan like in May?", "Japan")
    await plan(chat, f"A holiday in {country}", country)
    await chat.say("Porto")
    assert await agreed_month(chat) is None


async def test_another_country_as_the_answer_takes_no_month(chat: Chat) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    await chat.say("Spain")
    await chat.say("Seville")
    assert await agreed_month(chat) is None


async def test_a_pick_outside_the_country_asked_about_takes_no_month(chat: Chat) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    await chat.say("Lagos")
    reply = await chat.say("Lagos, Nigeria")
    if reply.place is None:
        reply = await chat.say("yes")
    assert (reply.place, reply.trip["month_key"]) == ("Lagos", None)


async def test_a_trip_with_a_place_takes_no_month_from_an_older_question(chat: Chat) -> None:
    await plan(chat, "Lisbon please", "Lisbon")
    await chat.say("yes")
    await ask_about(chat, "What's Japan like in May?", "Japan")
    await plan(chat, "A trip to Spain", "Spain")
    changed = await chat.say("Seville")
    assert changed.offer.question == "Change this trip from Lisbon to Seville?"
    swapped = await chat.say("yes")
    assert (swapped.place, swapped.trip["month_key"]) == ("Seville", None)


async def test_after_not_yet_a_new_request_takes_no_month(chat: Chat) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    await chat.say("Porto")
    await chat.say("Not yet")
    await plan(chat, "A trip to Porto", "Porto")
    assert await agreed_month(chat) is None


@pytest.mark.parametrize("answer", ["Porto, Portugal", "Porto in Portugal", "porto."])
async def test_a_town_written_with_its_country_keeps_the_month(chat: Chat, answer: str) -> None:
    await ask_about(chat, "What's Portugal like in May?", "Portugal")
    await chat.say(answer)
    assert await agreed_month(chat) == "2027-05"


# The newest month the traveller gave is the one in play. Working: today is 2026-12-22, so
# "June" is 2027-06 and "July" 2027-07. Source: `travel_time`, a month with no year.


@pytest.mark.parametrize("by_town", [False, True])
@pytest.mark.parametrize(
    ("says", "month"),
    [
        (["yes, maybe in June", "yes"], "2027-06"),
        (["yes, maybe in June", "yes, or maybe in July", "yes"], "2027-07"),
        (["yes, maybe in June", "yes?", "yes"], "2027-06"),
        (["yes, but not May", "yes"], None),
    ],
)
async def test_a_newer_month_in_an_unclear_yes_wins(
    chat: Chat, by_town: bool, says: list[str], month: str | None
) -> None:
    if by_town:
        await ask_about(chat, "What's Portugal like in May?", "Portugal")
        await chat.say("Porto")
    else:
        await ask_about(chat, "What's Lisbon like in May?", "Lisbon")
    for text in says[:-1]:
        assert (await chat.say(text)).place is None
    assert await agreed_month(chat, says[-1]) == month


async def test_a_month_in_a_clear_yes_wins(chat: Chat) -> None:
    await ask_about(chat, "What's Lisbon like in May?", "Lisbon")
    await chat.say("yes, maybe in July")
    reply = await chat.say("yes, but in June", extracted=Extracted(when="June"))
    assert reply.trip["month_key"] == "2027-06"


@pytest.mark.parametrize("by_town", [False, True])
async def test_a_month_in_an_unclear_yes_is_kept_after_a_planning_message(
    chat: Chat, by_town: bool
) -> None:
    if by_town:
        await plan(chat, "A holiday in Portugal", "Portugal")
        await chat.say("Porto")
    else:
        await plan(chat, "Lisbon please", "Lisbon")
    await chat.say("yes, maybe in June")
    assert await agreed_month(chat) == "2027-06"


# A planning message was read by the brief agent: what it left empty stays empty.


@pytest.mark.parametrize("by_town", [False, True])
async def test_a_departure_the_brief_did_not_take_is_not_filled_in(
    chat: Chat, by_town: bool
) -> None:
    place = "Portugal" if by_town else "Lisbon"
    await plan(chat, f"A holiday in {place} with friends from Manchester", place)
    if by_town:
        await chat.say("Porto")
    reply = await chat.say("yes")
    assert reply.place is not None
    assert "Manchester" not in str(reply.trip["brief"])


@pytest.mark.parametrize("by_town", [False, True])
async def test_a_month_the_brief_did_not_take_is_not_filled_in(chat: Chat, by_town: bool) -> None:
    place = "Portugal" if by_town else "Lisbon"
    await plan(chat, f"We went to {place} in May and loved it, plan another trip there", place)
    if by_town:
        await chat.say("Porto")
    assert await agreed_month(chat) is None


async def test_a_day_plan_is_not_read_by_the_brief_so_its_month_is_kept(chat: Chat) -> None:
    await chat.say("Plan my days in Lisbon in May", "itinerary", ["Lisbon"])
    assert await agreed_month(chat) == "2027-05"


@pytest.mark.parametrize("towns", [["Porto"], ["Sorrento", "Porto"]])
async def test_an_airport_choice_survives_town_questions(chat: Chat, towns: list[str]) -> None:
    await plan(
        chat, "A holiday in Portugal from London", "Portugal", origin=find_departure("London")
    )
    for town in towns:
        await chat.say(town, "plan_trip", [town], Extracted())
    reply = await chat.say("yes")
    assert reply.place == "Porto"
    assert "choices" in reply.kinds
    assert "London" in str(reply.widgets)


# Working: today is 2026-12-22, so "May" is 2027-05 and "June" 2027-06. Each sentence is an
# unclear yes to a place asked about with May. "or perhaps May?" is doubt and one date, May.
_SENTENCES = [
    ("yes, but I can't do May", None),
    ("yes, anything except May", None),
    ("yes, but in the autumn", None),
    ("yes, maybe next month", None),
    ("yes, or perhaps May?", "2027-05"),
    ("yes, but I'd rather go to Porto in June", None),
    ("yes, maybe", "2027-05"),
    ("yes, or no?", "2027-05"),
    ("yes, maybe in June", "2027-06"),
]


async def offered_by(chat: Chat, route: str) -> None:
    """An offer that came from a question about May."""
    if route == "direct":
        await ask_about(chat, "What's Lisbon like in May?", "Lisbon")
    elif route == "which one":
        await ask_about(chat, "What's Lagos like in May?", "Lagos")
        await chat.say("Lagos, Portugal")
    else:
        await ask_about(chat, "What's Portugal like in May?", "Portugal")
        await chat.say("Porto")


@pytest.mark.parametrize("route", ["direct", "which one", "town"])
@pytest.mark.parametrize(("sentence", "month"), _SENTENCES)
async def test_what_an_unclear_yes_leaves_of_the_month(
    chat: Chat, route: str, sentence: str, month: str | None
) -> None:
    await offered_by(chat, route)
    assert (await chat.say(sentence)).place is None
    assert await agreed_month(chat) == month


async def offered_with_may_held(chat: Chat, route: str) -> None:
    """An offer while the brief holds May, which the traveller gave in a planning message."""
    if route == "direct":
        await plan(chat, "Lisbon in May", "Lisbon", when="May")
    elif route == "which one":
        await plan(chat, "A trip in May", when="May")
        await ask_about(chat, "What's Lagos like?", "Lagos")
        await chat.say("Lagos, Portugal")
    else:
        await plan(chat, "A holiday in Portugal in May", "Portugal", when="May")
        await chat.say("Porto")


@pytest.mark.parametrize("route", ["direct", "which one", "town"])
@pytest.mark.parametrize(
    ("sentence", "month"),
    [
        ("yes, maybe in June", "2027-06"),
        ("yes, but not May", None),
        ("yes, but I can't do May", None),
        ("yes, anything except May", None),
        ("yes, but in the autumn", "2027-05"),
        ("yes, maybe next month", "2027-05"),
        ("yes, or perhaps May?", "2027-05"),
        ("yes, but I'd rather go to Porto in June", "2027-05"),
        ("yes, maybe", "2027-05"),
    ],
)
async def test_what_an_unclear_yes_does_to_a_held_month(
    chat: Chat, route: str, sentence: str, month: str | None
) -> None:
    await offered_with_may_held(chat, route)
    await chat.say(sentence)
    reply = await chat.say("yes")
    assert reply.place is not None
    assert reply.trip["month_key"] == month
    assert ("Layover is using June 2027." in reply.text) == (month == "2027-06")


@pytest.mark.parametrize("route", ["direct", "which one", "town"])
async def test_a_clear_yes_with_a_date_wins_when_the_brief_agent_returns_nothing(
    chat: Chat, route: str
) -> None:
    await offered_with_may_held(chat, route)
    reply = await chat.say("yes, but in June", extracted=Extracted())
    assert reply.trip["month_key"] == "2027-06"
    assert "Layover is using June 2027." in reply.text


# The held month. Working: today is 2026-12-22, so "12 to 17 May" is 2027-05-12/2027-05-17,
# "May" 2027-05 and "June" 2027-06. Source: `travel_time`.
_HELD_DATES = "2027-05-12/2027-05-17"


async def held(chat: Chat, when: str, *unclear: str) -> Said:
    """The reply to "yes" for a place offered while the brief holds `when`."""
    await plan(chat, "Lisbon then", "Lisbon", when=when)
    for text in unclear:
        await chat.say(text)
    return await chat.say("yes")


@pytest.mark.parametrize(
    ("unclear", "month"),
    [
        ("yes, perhaps in May?", _HELD_DATES),
        ("yes, maybe in June", "2027-06"),
        ("yes, maybe in May 2028", "2028-05"),
    ],
)
async def test_a_bare_month_that_is_the_held_one_keeps_the_exact_dates(
    chat: Chat, unclear: str, month: str
) -> None:
    assert (await held(chat, "12 to 17 May", unclear)).trip["month_key"] == month


@pytest.mark.parametrize(
    ("unclear", "month"),
    [
        ("Yes, may I bring my dog?", "2027-05"),
        ("yes, that may work for us", "2027-05"),
        ("yes, but I can't do May", None),
        ("yes, May is out", None),
    ],
)
async def test_may_as_a_verb_names_no_month(chat: Chat, unclear: str, month: str | None) -> None:
    assert (await held(chat, "May", unclear)).trip["month_key"] == month


async def test_clearing_the_month_of_a_confirmed_brief_reopens_it(chat: Chat) -> None:
    await plan(chat, "A trip", **full_brief(budget=budget()))
    confirmed = await chat.say("Confirm")
    assert confirmed.trip["brief"]["brief_state"] == "confirmed"
    await chat.say("What's Lisbon like?", "destination_facts", ["Lisbon"])
    await chat.say("yes, but not May")
    reply = await chat.say("yes")
    assert reply.trip["month_key"] is None
    assert reply.trip["brief"]["brief_state"] == "editing"


@pytest.mark.parametrize(
    ("when", "unclear", "month"),
    [
        # A later yes Layover can't read may take an earlier date back: it asks.
        ("May", ["yes, maybe in June", "yes, perhaps with my kids?"], None),
        ("May", ["yes, maybe in June", "yes, scrap that"], None),
        ("May", ["yes, maybe in June", "yes, maybe next month"], None),
        ("May", ["yes, maybe in June", "yes, not June", "yes, with my dog?"], None),
        ("May", ["yes, maybe in May 2028", "yes, with my dog?"], None),
        ("May", ["yes, but not May", "yes, perhaps with my kids?"], None),
        # Nothing said against the held month.
        ("May", ["yes, perhaps with my kids?"], "2027-05"),
        ("May", ["yes, not June", "yes, perhaps with my kids?"], "2027-05"),
        ("12 to 17 May", ["yes, perhaps in May?", "yes, perhaps with my kids?"], _HELD_DATES),
    ],
)
async def test_an_unreadable_newest_yes_never_takes_an_earlier_date(
    chat: Chat, when: str, unclear: list[str], month: str | None
) -> None:
    reply = await held(chat, when, *unclear)
    assert reply.trip["month_key"] == month
    # A brief whose only field was the month is gone once it is cleared.
    brief = reply.trip["brief"]
    assert brief is None or brief["brief_state"] == "editing"


async def test_with_no_held_month_a_later_unreadable_yes_saves_none(chat: Chat) -> None:
    """It may take the June back, and code cannot tell: Layover asks."""
    await ask_about(chat, "What's Lisbon like in May?", "Lisbon")
    await chat.say("yes, maybe in June")
    await chat.say("yes, perhaps with my kids?")
    assert await agreed_month(chat) is None


async def test_each_lookup_is_a_step_in_the_trace(chat: Chat) -> None:
    chat.lookups = ("money",)
    reply = await chat.say("What currency is used in Lisbon?", "destination_facts", ["Lisbon"])

    lines = [
        event.description
        for event in reply.events
        if event.type == "SUBAGENT_STARTED" and event.name == "place_fact"
    ]
    finished = [
        event.subagent_run_id for event in reply.events if event.type == "SUBAGENT_FINISHED"
    ]
    assert lines == ["Checked money in Lisbon"]
    assert any("place_fact" in sub_id for sub_id in finished)


async def test_a_yes_after_a_question_answered_with_a_card_keeps_its_month(chat: Chat) -> None:
    """A fact's card marks the message as a question, as `not_known` does: its month is saved
    only after the yes."""
    card = Money(
        kind="money",
        state="not_known",
        missing="a rate",
        sources=[SourceLabel(status="unavailable", source="A test")],
    )
    chat.answer = lambda: Reply("", [card])
    asked = await chat.say("What's Lisbon like in May?", "destination_facts", ["Lisbon"])
    assert asked.kinds == ["money", "place_offer"]
    assert asked.trip["brief"] is None

    reply = await chat.say("yes")

    assert reply.text.startswith("Your trip is now about Lisbon. Layover is using May 2027.")


async def test_a_follow_up_is_about_the_place_last_answered(chat: Chat) -> None:
    """A question that names no place is about the place Layover has just answered about, not the
    trip's: the classifier's prompt is unchanged, so code carries the place over."""
    await about_lisbon(chat)
    porto = listed_place("Q36433")
    assert porto is not None

    def about_porto() -> Reply:
        about = PlaceRef(id=porto.id, country=porto.country)
        card = Money(kind="money", state="error", sources=[LABEL], about=about)
        return Reply(text="About Porto.", widgets=[card])

    chat.answer = about_porto
    await chat.say("What's Porto like?", "destination_facts", ["Porto"])
    await chat.say("And in August?", "destination_facts")

    assert chat.asked_about == ["Porto", "Porto"]


async def test_a_follow_up_after_another_answer_is_about_the_trips_place(chat: Chat) -> None:
    await about_lisbon(chat)
    await chat.say("And in August?", "destination_facts")

    assert chat.asked_about == ["Lisbon"]


async def test_a_failed_card_keeps_the_place_for_the_next_question(chat: Chat) -> None:
    await about_lisbon(chat)
    porto = listed_place("Q36433")
    assert porto is not None

    def failed() -> Reply:
        about = PlaceRef(id=porto.id, country=porto.country)
        card = Money(kind="money", state="not_known", sources=[], missing="x", about=about)
        return Reply(text="About Porto.", widgets=[card])

    chat.answer = failed
    await chat.say("What's Porto like?", "destination_facts", ["Porto"])
    await chat.say("And in August?", "destination_facts")

    assert chat.asked_about == ["Porto", "Porto"]


@pytest.mark.parametrize(
    ("question", "places", "town", "name"),
    [
        ("What's Victoria like in May?", ["Victoria"], "Victoria, Canada", "Victoria"),
        ("What are Portugal and Spain like in May?", ["Portugal", "Spain"], "Lisbon", "Lisbon"),
    ],
)
async def test_the_month_of_a_question_answered_in_words_is_not_dropped(
    chat: Chat, question: str, places: list[str], town: str, name: str
) -> None:
    """The reply to a question holds a card, so the town and the yes that follow still lead
    back to its month (register, 23 Dec 2026). Working: May after 22 December 2026 is 2027-05."""
    first = await chat.say(question, "destination_facts", places)
    assert first.kinds == ["not_known"]
    assert first.text.count("one place at a time") <= 1
    assert first.text.count("many places called") <= 1
    offered = await chat.say(town)
    assert offered.offer.question == f"Plan this trip around {name}?"
    agreed = await chat.say("yes")

    assert agreed.place == name
    assert agreed.trip["month_key"] == "2027-05"


async def test_a_name_with_many_places_is_said_once(chat: Chat) -> None:
    reply = await chat.say("What's Victoria like?", "destination_facts", ["Victoria"])
    assert reply.text == (
        "Layover has many places called Victoria. Say the name and the country together, or "
        "say “carry on without a place”."
    )


# An airport question stays open while a question about the place takes its turn (#430).


def airports(reply: Said) -> list[str]:
    """The airport codes the reply's "which one?" offers."""
    return [
        option.departure.codes[0]
        for widget in reply.widgets
        if widget.kind == "choices"
        for option in widget.options
        if option.departure is not None and option.departure.kind == "airport"
    ]


async def from_london(chat: Chat) -> list[str]:
    first = await plan(chat, "A holiday from London", origin=find_departure("London"))
    assert "LHR" in airports(first)
    return airports(first)


@pytest.mark.parametrize("answer", ["yes", "Yes, use Lisbon", "Not yet"])
async def test_the_airport_question_comes_back_after_the_place_answer(
    chat: Chat, answer: str
) -> None:
    asked = await from_london(chat)
    await plan(chat, "A trip to Lisbon", "Lisbon")
    reply = await chat.say(answer)
    assert airports(reply) == asked
    assert chat.calls == []
    assert (await chat.say("Heathrow")).trip["brief"]["origin"] == "London Heathrow (LHR)"


@pytest.mark.parametrize(
    "between",
    [
        ["A trip to Barcelona", "Barcelona, Spain"],
        ["A trip to Portugal", "Porto", "yes"],
        ["A trip to Lisbon", "yes, maybe", "yes"],
        ["A trip to York", "York, United Kingdom"],
    ],
)
async def test_the_airport_question_survives_the_other_routes(
    chat: Chat, between: list[str]
) -> None:
    asked = await from_london(chat)
    first, *answers = between
    await plan(chat, first, first.removeprefix("A trip to "))
    for text in answers[:-1]:
        await chat.say(text)
    assert airports(await chat.say(answers[-1])) == asked


async def test_the_airport_question_survives_a_side_question_and_a_change(chat: Chat) -> None:
    asked = await from_london(chat)
    await plan(chat, "A trip to Lisbon", "Lisbon")
    await chat.say("yes")
    await chat.say("What's Porto like?", "destination_facts", ["Porto"])
    changed = await chat.say("Yes, change to Porto")
    assert changed.place == "Porto"
    assert airports(changed) == asked


async def test_a_side_question_answered_with_a_card_keeps_the_airport_question(
    chat: Chat,
) -> None:
    """The card marks the message as a question, as `not_known` does: the UK city it asks about
    is not a new departure."""
    asked = await from_london(chat)
    card = Money(
        kind="money",
        state="not_known",
        missing="a rate",
        sources=[SourceLabel(status="unavailable", source="A test")],
    )
    chat.answer = lambda: Reply("", [card])
    await chat.say("What's the weather like in Edinburgh?", "destination_facts", ["Edinburgh"])
    await plan(chat, "A trip to Lisbon", "Lisbon")
    assert airports(await chat.say("yes")) == asked


async def test_a_resent_yes_replays_the_airport_question(chat: Chat) -> None:
    asked = await from_london(chat)
    await plan(chat, "A trip to Lisbon", "Lisbon")
    first = await chat.say("yes", message_id="again")
    second = await chat.say("yes", message_id="again")
    assert airports(first) == airports(second) == asked


async def test_a_planning_message_after_the_offer_asks_the_airport_question_again(
    chat: Chat,
) -> None:
    asked = await from_london(chat)
    await plan(chat, "A trip to Lisbon", "Lisbon")
    assert airports(await plan(chat, "Four nights", nights=4)) == asked


@pytest.mark.parametrize(
    ("text", "origin"),
    [
        ("A trip to Lisbon, from Manchester", "Manchester"),
        ("A trip to Lisbon, from Dublin", "Dublin"),
        ("A trip to Lisbon, from Glasgow", "Glasgow"),
        ("Glasgow, and a trip to Lisbon", "Glasgow"),
    ],
)
async def test_a_newer_departure_closes_the_old_airport_question(
    chat: Chat, text: str, origin: str
) -> None:
    await from_london(chat)
    await plan(chat, text, "Lisbon", origin=find_departure(origin))
    reply = await chat.say("yes")
    assert "LHR" not in airports(reply)


@pytest.mark.parametrize(
    ("text", "intent"),
    [("yes, from Glasgow?", None), ("What's Porto like from Glasgow?", "destination_facts")],
)
async def test_a_departure_said_outside_a_planning_message_closes_it_too(
    chat: Chat, text: str, intent: Intent | None
) -> None:
    await from_london(chat)
    await plan(chat, "A trip to Lisbon", "Lisbon")
    await chat.say(text, intent, ["Porto"] if intent else [])
    assert airports(await chat.say("yes")) == []


async def test_a_picked_airport_does_not_come_back(chat: Chat) -> None:
    await from_london(chat)
    await chat.say("Heathrow")
    await plan(chat, "A trip to Lisbon", "Lisbon")
    reply = await chat.say("yes")
    assert airports(reply) == []
    assert reply.trip["brief"]["origin"] == "London Heathrow (LHR)"


# An airport question that isn't in Layover's latest reply can be shown again, never answered.


async def hidden_behind(chat: Chat, what: str) -> None:
    """London's airports asked, then another question in the latest reply."""
    await from_london(chat)
    if what == "an offer":
        await plan(chat, "A trip to Lisbon", "Lisbon")
    elif what == "which one":
        await plan(chat, "Lisbon or Porto", "Lisbon", "Porto")
    elif what == "a town question":
        await plan(chat, "A trip to Portugal", "Portugal")
    else:
        app_reply = Classified(
            IntentResult(intent=None, confident=False, clarifying_question="Which one?"), ()
        )

        async def classify(text: str, history: Sequence[TurnSummary]) -> Classified:
            return app_reply

        async def extract(text: str, state: BriefState, last: str | None) -> Extracted:
            raise AssertionError("a clarifying question reads no brief")

        chat.app.state.team = Team(classify, extract)
        chat.count += 1
        url = f"/v1/trips/{chat.trip_id}/chat"
        await chat.client.post(url, json=body("Hmm", f"m-{chat.count}"))


@pytest.mark.parametrize("text", ["either", "any"])
@pytest.mark.parametrize(
    "latest", ["an offer", "which one", "a town question", "a clarifying question"]
)
async def test_a_hidden_airport_question_is_never_answered(
    chat: Chat, latest: str, text: str
) -> None:
    await hidden_behind(chat, latest)
    reply = await chat.say(text, "plan_trip", extracted=Extracted())
    assert chat.calls[0] == "classify"
    assert (reply.trip["brief"] or {}).get("origin") is None


@pytest.mark.parametrize("airport", ["Heathrow", "Stansted"])
@pytest.mark.parametrize("latest", ["an offer", "a town question"])
async def test_an_airport_typed_at_a_place_question_goes_the_normal_route(
    chat: Chat, latest: str, airport: str
) -> None:
    await hidden_behind(chat, latest)
    reply = await chat.say(
        airport, "plan_trip", extracted=Extracted(origin=find_departure(airport))
    )
    assert chat.calls == ["classify", f"extract: {airport}"]
    assert airport in reply.trip["brief"]["origin"]


async def test_a_departure_said_in_a_newer_yes_drops_the_planned_one(chat: Chat) -> None:
    await plan(chat, "Lisbon from London", "Lisbon")
    await chat.say("yes, from Glasgow?")
    reply = await chat.say("yes")
    assert reply.place == "Lisbon"
    assert airports(reply) == []


def test_a_stored_not_known_card_without_a_place_still_reads() -> None:
    """A card saved before `about` was added. Working: it has no place, so the trip's is meant."""
    old = {
        "kind": "not_known",
        "state": "not_known",
        "sources": [],
        "missing": "A travel month",
    }
    card = read_stored_widget(old)
    assert isinstance(card, NotKnown)
    assert card.about is None


async def test_jerusalem_asks_and_the_trip_follows_the_country_chosen(chat: Chat) -> None:
    """One ID under Israel and Palestine (owner, 24 Dec 2026: "Both, and ask")."""
    asked = await plan(chat, "A week in Jerusalem", "Jerusalem")
    [choices] = asked.widgets
    assert [o.label for o in choices.options] == [
        "Jerusalem, Israel",
        "Jerusalem, Palestine",
        "Not yet",
    ]
    assert len({o.value for o in choices.options}) == 3
    reply = await chat.say("Jerusalem, Israel")
    assert chat.calls == []
    assert (reply.trip["place"]["country"], reply.trip["place"]["country_code"]) == ("Israel", "IL")

    other = await chat.say(
        "Plan Jerusalem, Palestine instead", "plan_trip", [("Jerusalem", "Palestine")], Extracted()
    )
    assert other.offer.place.country == "Palestine"
    assert other.offer.question == (
        "Change this trip from Jerusalem, Israel to Jerusalem, Palestine?"
    )
    swapped = await chat.say(other.offer.yes_label)
    assert chat.calls == []
    assert swapped.text.startswith("Your trip is now about Jerusalem, Palestine.")
    assert (swapped.trip["place"]["country"], swapped.trip["place"]["country_code"]) == (
        "Palestine",
        "PS",
    )
    assert "cards are kept" not in swapped.text


async def test_a_side_question_about_jerusalem_is_answered_for_the_country_picked(
    chat: Chat,
) -> None:
    asked = await chat.say("What's Jerusalem like?", "destination_facts", ["Jerusalem"])
    assert asked.kinds == ["choices"]
    seen: list[str] = []

    def answer() -> Reply:
        card = NotKnown(
            kind="not_known",
            state="not_known",
            sources=[],
            missing="That fact",
            about=PlaceRef(id="Q1218", country="Palestine"),
        )
        seen.append("answered")
        return Reply("Here.", [card])

    chat.answer = answer
    picked = await chat.say("Jerusalem, Palestine")
    assert seen == ["answered"]
    assert picked.offer.place.country == "Palestine"
    # The next question, naming no place, is about the listing just answered.
    await chat.say("Not yet")
    chat.answer = nothing_found
    await chat.say("And in August?", "destination_facts", [])
    assert chat.asked_in[-1] == "Palestine"


async def _trip_about_jerusalem(chat: Chat, country: str) -> None:
    await plan(chat, "A week in Jerusalem", "Jerusalem")
    await chat.say(f"Jerusalem, {country}")


async def test_keeping_one_jerusalem_says_which(chat: Chat) -> None:
    await _trip_about_jerusalem(chat, "Israel")
    await chat.say(
        "Plan Jerusalem, Palestine", "plan_trip", [("Jerusalem", "Palestine")], Extracted()
    )
    reply = await chat.say("Keep Jerusalem, Israel")
    assert chat.calls == []
    assert reply.text.startswith("Your trip stays about Jerusalem, Israel.")
    assert "use Jerusalem" not in reply.text
    assert reply.trip["place"]["country"] == "Israel"


@pytest.mark.parametrize("country", ["Israel", "Palestine"])
async def test_a_web_search_on_a_jerusalem_trip_uses_the_trip_s_listing(
    chat: Chat, country: str
) -> None:
    await _trip_about_jerusalem(chat, country)
    reply = await chat.say("taxis in Jerusalem", "unsupported_travel", ["Jerusalem"], topic="taxis")
    assert chat.searched == [f"Jerusalem, {country} · {TOPICS['taxis']}"]
    assert WHICH_COUNTRY_TEXT.format(name="Jerusalem") not in reply.text


async def test_a_web_search_for_jerusalem_with_no_trip_listing_asks_which(chat: Chat) -> None:
    reply = await chat.say("taxis in Jerusalem", "unsupported_travel", ["Jerusalem"], topic="taxis")
    assert chat.searched == []
    [choices] = [w for w in reply.widgets if w.kind == "choices"]
    assert choices.question == "Which Jerusalem do you mean?"
    assert [o.label for o in choices.options] == ["Jerusalem, Israel", "Jerusalem, Palestine"]


@pytest.mark.parametrize("pick", ["Jerusalem, Israel", "Israel", "Jerusalem in Israel"])
async def test_a_pick_after_a_web_search_question_runs_the_search(chat: Chat, pick: str) -> None:
    """The button sends the label; the others are typed. Each message is answered from the stored
    conversation, so the topic is read back from the saved question."""
    asked = await chat.say("taxis in Jerusalem", "unsupported_travel", ["Jerusalem"], topic="taxis")
    assert asked.kinds == ["choices"]
    assert chat.searched == []

    await chat.say(pick)  # no classifier and no research: a call of either fails the run
    assert chat.calls == []
    assert chat.searched == [f"Jerusalem, Israel · {TOPICS['taxis']}"]


async def test_a_pick_after_a_research_question_is_still_researched(chat: Chat) -> None:
    await chat.say("What's Jerusalem like?", "destination_facts", ["Jerusalem"])
    await chat.say("Jerusalem, Israel")
    assert chat.calls == ["research"]
    assert chat.searched == []


async def _trip_about_valencia(chat: Chat) -> None:
    await plan(chat, "A week in Valencia, Spain", "Valencia")
    agreed = await chat.say("Valencia, Spain")
    assert agreed.trip["place"]["country"] == "Spain"


async def test_a_web_search_on_a_valencia_spain_trip_searches_spain(chat: Chat) -> None:
    """Owner, 24 Dec 2026: "Use the trip's place"."""
    await _trip_about_valencia(chat)
    await chat.say("taxis in Valencia", "unsupported_travel", ["Valencia"], topic="taxis")
    assert chat.searched == [f"Valencia, Spain · {TOPICS['taxis']}"]


@pytest.mark.parametrize(
    ("asked", "listed", "country"),
    [("Victoria", "Victoria", "Seychelles"), ("San Jose", "San José", "Costa Rica")],
)
async def test_a_web_search_uses_the_trip_s_place_however_many_share_its_name(
    chat: Chat, asked: str, listed: str, country: str
) -> None:
    """Each name is listed in eight countries, more than one question can offer (`MAX_PLACES`)."""
    await plan(chat, f"A week in {asked}, {country}", (asked, country))
    agreed = await chat.say("yes")
    assert agreed.trip["place"]["country"] == country
    await chat.say(f"taxis in {asked}", "unsupported_travel", [asked], topic="taxis")
    assert chat.searched == [f"{listed}, {country} · {TOPICS['taxis']}"]


async def test_a_question_uses_the_trip_s_place_however_many_share_its_name(chat: Chat) -> None:
    await plan(chat, "A week in Victoria, Seychelles", ("Victoria", "Seychelles"))
    await chat.say("yes")
    await chat.say("What's Victoria like?", "destination_facts", ["Victoria"])
    assert (chat.asked_about, chat.asked_in) == (["Victoria"], ["Seychelles"])
    # A planning message that names it again asks nothing about the place.
    again = await plan(chat, "Plan four nights in Victoria", "Victoria", nights=4)
    assert "many places called" not in again.text
    assert again.trip["place"]["country"] == "Seychelles"


def test_a_search_finds_a_place_saved_under_its_former_country() -> None:
    """A trip saved as "Yalta, Russia" before #287 still searches Yalta."""
    yalta = listed_place("Q128499")
    assert yalta is not None
    assert yalta.country == "Ukraine"
    query = search_after_pick(yalta.model_copy(update={"country": "Russia"}), "taxis")
    assert query is not None
    assert (query.place.name, query.place.country) == ("Yalta", "Ukraine")


@pytest.mark.parametrize("on_a_trip", [True, False], ids=["a_lisbon_trip", "no_place"])
async def test_a_web_search_for_valencia_elsewhere_still_asks_which_country(
    chat: Chat, on_a_trip: bool
) -> None:
    if on_a_trip:
        await about_lisbon(chat)
    reply = await chat.say("taxis in Valencia", "unsupported_travel", ["Valencia"], topic="taxis")
    assert reply.text == WHICH_COUNTRY_TEXT.format(name="Valencia")
    assert chat.searched == []


async def test_changing_between_two_valencias_says_whose_cards_are_kept(chat: Chat) -> None:
    """Owner's wording, 24 Dec 2026."""
    await _trip_about_valencia(chat)
    offered = await chat.say(
        "Change to Valencia, Venezuela", "plan_trip", [("Valencia", "Venezuela")], Extracted()
    )
    reply = await chat.say(offered.offer.yes_label)
    assert reply.text.startswith("Your trip is now about Valencia, Venezuela.")
    assert "The cards for Valencia, Spain are kept if you go back." in reply.text


# The follow-ups of #451.


@pytest.mark.parametrize(("newer", "kept"), [("Glasgow", False), ("London Heathrow", True)])
async def test_a_clear_yes_naming_another_departure_drops_the_planned_one(
    chat: Chat, newer: str, kept: bool
) -> None:
    """The brief agent misses the departure in the yes. London's airports are asked again only
    when the newer words name one of them: nothing is saved either way (#451)."""
    await plan(chat, "Lisbon from London", "Lisbon")
    reply = await chat.say(f"yes, from {newer}", extracted=Extracted())
    assert reply.place == "Lisbon"
    assert ("LHR" in airports(reply)) is kept
    assert (NEXT_ORIGIN in reply.text) is not kept
    assert (reply.trip["brief"] or {}).get("origin") is None


@pytest.mark.parametrize("town", ["Portugal", "Lisbon"])
async def test_a_town_reply_in_the_trips_country_asks_the_airports_again(
    chat: Chat, town: str
) -> None:
    """The reply names the trip's own country, or its own place, so nothing about the place
    changes: the open airport choice is asked again, not the plain question (#451)."""
    asked = await from_london(chat)
    await plan(chat, "A trip to Lisbon", "Lisbon")
    await chat.say("yes")
    await plan(chat, "A trip to Spain", "Spain")
    reply = await chat.say(town)
    assert airports(reply) == asked
    assert NEXT_ORIGIN not in reply.text


async def test_a_place_offered_later_does_not_reread_an_earlier_message(chat: Chat) -> None:
    """ "use Edinburgh" before Edinburgh was offered went to the classifier, as a new departure
    might: offering Edinburgh afterwards must not bring London's airports back (#451)."""
    await from_london(chat)
    await plan(chat, "A trip to Lisbon", "Lisbon")
    await plan(chat, "use Edinburgh")
    await chat.say("What's it like in Edinburgh?", "destination_facts", ["Edinburgh"])
    await plan(chat, "A trip to Porto", "Porto")
    assert airports(await chat.say("yes")) == []


@pytest.mark.parametrize("intent", ["destination_facts", "plan_trip"])
async def test_a_shared_name_on_a_trip_with_a_place_keeps_the_questions_month(
    chat: Chat, intent: Intent
) -> None:
    """No town is asked for, but "Victoria, Canada" still answers the reply that asked for the
    country (#451). Working: May after 22 December 2026 is 2027-05."""
    await plan(chat, "A trip to Lisbon", "Lisbon")
    await chat.say("yes")
    first = await chat.say("What's Victoria like in May?", "destination_facts", ["Victoria"])
    assert first.text == (
        "Layover has many places called Victoria. Say the name and the country together."
    )
    offered = await chat.say(
        "Victoria, Canada",
        intent,
        [("Victoria", "Canada")],
        extracted=Extracted(),
    )
    assert offered.offer.question == "Change this trip from Lisbon to Victoria?"
    agreed = await chat.say("Yes, change to Victoria")

    assert agreed.place == "Victoria"
    assert agreed.trip["month_key"] == "2027-05"


# A town that follows a question answered only in words is still answered for that question.

VICTORIA = "What's Victoria like in May?"
EIGHT_TOWNS = ["Porto", "Faro", "Braga", "Coimbra", "Madrid", "Paris", "Rome", "Berlin"]


async def lisbon_trip(chat: Chat, month: str | None = None) -> None:
    await plan(chat, "A trip to Lisbon", "Lisbon", when=month)
    await chat.say("yes")


async def ask_victoria(chat: Chat) -> None:
    await chat.say(VICTORIA, "destination_facts", ["Victoria"])


async def victoria_canada(chat: Chat, text: str = "Victoria, Canada") -> Said:
    return await chat.say(text, "destination_facts", [("Victoria", "Canada")])


@pytest.mark.parametrize("month", [None, "June"])
async def test_the_town_named_next_is_researched_for_the_earlier_question(
    chat: Chat, month: str | None
) -> None:
    """The research step takes a month only from the question it is given, so May reaches the
    facts, whatever month the trip has (#451)."""
    await lisbon_trip(chat, month)
    await ask_victoria(chat)
    await victoria_canada(chat)
    assert chat.questions == [VICTORIA]


async def test_the_earlier_question_survives_the_name_asked_twice(chat: Chat) -> None:
    await lisbon_trip(chat)
    await ask_victoria(chat)
    await chat.say("Victoria", "destination_facts", ["Victoria"])
    await victoria_canada(chat)
    assert chat.questions == [VICTORIA]


@pytest.mark.parametrize(
    ("text", "places"),
    [
        ("Porto, Portugal", [("Porto", "Portugal")]),
        ("Victoria, Canada in August", [("Victoria", "Canada")]),
    ],
)
async def test_another_town_or_a_month_of_its_own_is_researched_as_written(
    chat: Chat, text: str, places: list[tuple[str, str]]
) -> None:
    await lisbon_trip(chat)
    await ask_victoria(chat)
    await chat.say(text, "destination_facts", places)
    assert chat.questions == [text]


async def test_another_town_after_the_question_takes_no_month(chat: Chat) -> None:
    await lisbon_trip(chat)
    await ask_victoria(chat)
    await chat.say("Porto, Portugal", "destination_facts", [("Porto", "Portugal")])
    agreed = await chat.say("yes")
    assert agreed.place == "Porto"
    assert agreed.trip["month_key"] is None


async def test_use_of_an_earlier_place_after_the_question_takes_no_month(chat: Chat) -> None:
    await lisbon_trip(chat)
    await chat.say("What's Porto like?", "destination_facts", ["Porto"])
    await ask_victoria(chat)
    await chat.say("use Porto")
    agreed = await chat.say("yes")
    assert agreed.place == "Porto"
    assert agreed.trip["month_key"] is None


async def test_the_trips_month_stays_after_the_yes(chat: Chat) -> None:
    """Working: June after 22 December 2026 is 2027-06; a question never replaces it."""
    await lisbon_trip(chat, "June")
    await ask_victoria(chat)
    await victoria_canada(chat)
    agreed = await chat.say("Yes, change to Victoria")
    assert agreed.place == "Victoria"
    assert agreed.trip["month_key"] == "2027-06"


async def test_a_question_in_between_ends_the_earlier_one(chat: Chat) -> None:
    await lisbon_trip(chat)
    await ask_victoria(chat)
    await chat.say("Is it hot?", "destination_facts")
    await victoria_canada(chat)
    agreed = await chat.say("Yes, change to Victoria")
    assert chat.questions == ["Is it hot?", "Victoria, Canada"]
    assert agreed.trip["month_key"] is None


@pytest.mark.parametrize(
    ("question", "places", "words"),
    [
        (
            "What are Porto, Faro, Braga, Coimbra, Madrid, Paris, Rome and Berlin like in May?",
            EIGHT_TOWNS,
            "Ask about one place at a time.",
        ),
        ("What's Zzyzx like in May?", ["Zzyzx"], "Layover can't find that place."),
        (
            "What are Portugal and Spain like in May?",
            ["Portugal", "Spain"],
            "Ask about one place at a time.",
        ),
    ],
)
async def test_a_town_after_other_words_alone_keeps_the_question(
    chat: Chat, question: str, places: list[str], words: str
) -> None:
    """Working: May after 22 December 2026 is 2027-05."""
    await lisbon_trip(chat)
    first = await chat.say(question, "destination_facts", places)
    assert first.text == words
    await chat.say("Porto", "destination_facts", ["Porto"])
    agreed = await chat.say("yes")
    assert chat.questions == [question]
    assert agreed.place == "Porto"
    assert agreed.trip["month_key"] == "2027-05"


@pytest.mark.parametrize(
    ("town", "places"),
    [("Tokyo, Japan", [("Tokyo", "Japan")]), ("Tokyo", ["Tokyo"])],
)
@pytest.mark.parametrize(("month", "kept"), [(None, None), ("June", "2027-06")])
async def test_a_town_the_earlier_question_never_named_takes_no_month(
    chat: Chat,
    town: str,
    places: list[str | tuple[str, str]],
    month: str | None,
    kept: str | None,
) -> None:
    """After "one place at a time", only a town the question named, or a town in a country it
    named, answers it. Working: June after 22 December 2026 is 2027-06."""
    await lisbon_trip(chat, month)
    first = await chat.say(
        "What are Portugal and Spain like in May?", "destination_facts", ["Portugal", "Spain"]
    )
    assert first.text == "Ask about one place at a time."
    await chat.say(town, "destination_facts", places)
    agreed = await chat.say("yes")
    assert chat.questions == [town]
    assert agreed.place == "Tokyo"
    assert agreed.trip["month_key"] == kept


async def test_two_unknown_names_in_a_row_keep_the_first_question(chat: Chat) -> None:
    """Working: May after 22 December 2026 is 2027-05."""
    await lisbon_trip(chat)
    question = "What's Zzyzx like in May?"
    await chat.say(question, "destination_facts", ["Zzyzx"])
    await chat.say("Qwxyz", "destination_facts", ["Qwxyz"])
    await chat.say("Porto", "destination_facts", ["Porto"])
    agreed = await chat.say("yes")
    assert chat.questions == [question]
    assert agreed.trip["month_key"] == "2027-05"


async def test_a_word_that_is_also_a_town_is_researched_as_written(chat: Chat) -> None:
    """The classifier read no place in "Nice", so it asks nothing again."""
    await lisbon_trip(chat)
    await chat.say("What's Zzyzx like in May?", "destination_facts", ["Zzyzx"])
    await chat.say("Nice", "destination_facts")
    assert chat.questions == ["Nice"]
    assert chat.asked_about == ["Lisbon"]


@pytest.mark.parametrize(
    ("pick", "month"), [("Lagos, Nigeria", None), ("Lagos, Portugal", "2027-05")]
)
async def test_a_shared_town_name_takes_the_month_only_in_a_country_named(
    chat: Chat, pick: str, month: str | None
) -> None:
    """Working: May after 22 December 2026 is 2027-05, asked about Portugal and Spain only."""
    await lisbon_trip(chat)
    await chat.say(
        "What are Portugal and Spain like in May?", "destination_facts", ["Portugal", "Spain"]
    )
    which = await chat.say("Lagos", "destination_facts", ["Lagos"])
    assert which.kinds == ["choices"]
    await chat.say(pick)
    agreed = await chat.say("yes")
    assert agreed.place == "Lagos"
    assert agreed.trip["month_key"] == month


MALARIA = "Do I need a vaccine for malaria?"


@pytest.mark.parametrize(
    ("on_a_trip", "place"),
    [(False, "Lisbon"), (True, "Porto")],
    ids=["no_place", "a_lisbon_trip_another_place"],
)
async def test_a_bare_place_after_which_place_carries_the_waiting_question(
    chat: Chat, on_a_trip: bool, place: str
) -> None:
    """Round 3 of the gate's review. The answer is about the place just named."""
    if on_a_trip:
        await lisbon_trip(chat)
    which = await chat.say(MALARIA, "fares_and_transport")
    assert which.text == "Which place do you mean?"
    await chat.say(place, "destination_facts", [place])
    assert chat.questions == [MALARIA]
    assert chat.asked_about == [place]


async def test_a_new_question_after_which_place_stays_a_new_question(chat: Chat) -> None:
    await chat.say(MALARIA, "fares_and_transport")
    await chat.say("Is it safe in Porto?", "destination_facts", ["Porto"])
    assert chat.questions == ["Is it safe in Porto?"]
