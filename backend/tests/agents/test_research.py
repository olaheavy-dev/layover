"""The research agent through the supervisor (build step 3, spec 6c; #434).

The model is scripted (`app.llm.maf.scripted`): it asks for the tools a test names and gives the
test's structured answer, so the real gateway, MAF's tool loop, Layover's MCP server and the
code that writes the sentences all run. The facts are the made-up fixtures of
`app.facts.scripted`: highs of 20°C,
lows of 10°C and 5 rainy days, and one euro to the pound.

No recorded model answer is read here; those tests are marked `vcr`, at the end.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import UTC, date, datetime
from typing import Any

import httpx
import pytest
from mcp.server.mcpserver import MCPServer

from app.agents import advice
from app.agents.advice import ADVICE_TEXT, WHOLE_TEXT
from app.agents.classifier import Classified, TurnSummary
from app.agents.models import AgentModels
from app.agents.place_steps import WHICH_PLACE_TEXT, asked_place
from app.agents.research import (
    NEEDS_TOWN_TEXT,
    NOT_KNOWN_TEXT,
    Looked,
    ResearchError,
    asks_advice,
    research,
)
from app.agents.supervisor import Reply, Supervisor, Team, Turn
from app.brief.state import BriefState, Extracted
from app.chat.offer import ASK_ONE_TEXT, PlaceState
from app.contract.common import SourceLabel
from app.contract.facts import FactKind
from app.contract.intent import IntentResult
from app.contract.place import PlaceRef, PlaceWidget, TripPlace
from app.contract.widgets.choices import Choices
from app.contract.widgets.climate_chart import ClimateChart, ClimateMonth
from app.contract.widgets.money import Money
from app.contract.widgets.not_known import TRAVEL_ADVICE, NotKnown
from app.facts import scripted as scripted_facts
from app.facts.asking import FactAccess
from app.llm.maf import scripted
from app.mcp.server import build_server
from app.tools.place_match import PlaceAsk, about_place, places
from app.trips.store import StoredFact
from tests.advice_pages import Pages
from tests.facts.places import LISBON, month

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 22)


def listed(name: str, country: str) -> TripPlace:
    return about_place(next(p for p in places() if p.name == name and p.country == country))


PORTO = listed("Porto", "Portugal")


@pytest.fixture
async def facts_server() -> AsyncIterator[MCPServer]:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError("nothing goes outside")

    async def no_search(query: Any) -> Any:
        raise AssertionError("no web search")

    async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as client:
        access = FactAccess(
            sources=lambda: scripted_facts.SOURCES,
            client=lambda: client,
            cache=lambda: None,  # type: ignore[arg-type,return-value]  # fixtures read no cache
            guides=scripted_facts.read_guide,
        )
        yield build_server(no_search, facts=access)


def calls(*asked: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"name": "place_fact", "arguments": arguments} for arguments in asked]


def answers(
    *show: FactKind, about: str = "facts", tools: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    return {
        "show": list(show),
        "about": about,
        "tool_calls": calls(*({"kind": kind} for kind in show)) if tools is None else tools,
    }


class Run:
    """One message through the supervisor, with a fake classifier and a scripted research model."""

    def __init__(self, models: AgentModels, server: MCPServer) -> None:
        self.models, self.server = models, server
        self.asked: list[str] = []  # the tool calls reported for the trace
        self.pages = Pages()  # the GOV.UK pages read

    async def __call__(
        self,
        text: str,
        script: dict[str, Any] | None,
        *named: str,
        current: TripPlace | None = LISBON,
        when: str | None = "May",
        saved: Sequence[StoredFact] = (),
        brief: BriefState | None = None,
        answered: TripPlace | None = None,
    ) -> Reply:
        gateway = await self.models.gateway("research")
        # The guide picker's scripted answers are the script file's own.
        picks = scripted.load_script()["guide"]
        entries = {} if script is None else {text: script}
        scripted.install(gateway, {"research": entries, "guide": picks})

        async def classify(message: str, history: Sequence[TurnSummary]) -> Classified:
            result = IntentResult(intent="destination_facts", confident=True)
            return Classified(result, tuple(PlaceAsk(name=name) for name in named))

        async def extract(message: str, state: BriefState, last: str | None) -> Extracted:
            raise AssertionError("a side question reads nothing for the brief")

        async def ask(*args: Any) -> Reply:
            question, place, travel, held, history, today, on_tool = args

            def noted(kind: Looked, got: bool) -> None:
                self.asked.append(kind)
                on_tool(kind, got)

            return await research(
                question,
                place,
                travel,
                models=self.models,
                server=self.server,
                on_tool=noted,
                saved=held,
                history=history,
                today=today,
                advise=advice.answerer(self.pages),
            )

        team = Team(
            classify=classify,
            extract=extract,
            research=ask,
            advise=advice.answerer(self.pages),
        )
        turn = Turn(
            text,
            [],
            brief or BriefState(when=when),
            places=PlaceState(current=current, answered=answered),
            today=TODAY,
            saved=tuple(saved),
        )
        reply: Reply | None = None
        async for event in Supervisor(team).run(turn):
            if event.kind == "output":
                reply = event.value
        assert reply is not None
        return reply


@pytest.fixture
def run(models: AgentModels, facts_server: MCPServer) -> Run:
    return Run(models, facts_server)


def kinds(reply: Reply) -> list[str]:
    return [widget.kind for widget in reply.widgets]


MAY_WEATHER = (
    "In May, Lisbon typically has highs of 20°C, lows of 10°C and 5 rainy days "
    "(averages for 1991 to 2020)."
)
MARKER = "zqxjkv"


async def test_the_words_are_layovers_own_from_the_card(run: Run) -> None:
    """Working: the fixture's May has a high of 20, a low of 10 and 5 rainy days.
    Source: data/scripted_facts.json."""
    reply = await run("What's Lisbon like in May?", answers("climate_chart"), "Lisbon")

    assert reply.text == MAY_WEATHER
    assert kinds(reply) == ["climate_chart"]


def everything(reply: Reply) -> str:
    cards = (widget.model_dump_json() for widget in reply.widgets)
    return " ".join([reply.text, *reply.checked, *cards])


async def test_nothing_the_model_writes_reaches_the_traveller(run: Run) -> None:
    """The one free text a model can send the team is a tool's `amount`; code reads a sum from
    it or nothing."""
    tools = calls({"kind": "money", "amount": f"£500 {MARKER}"}, {"kind": "climate_chart"})
    reply = await run(
        "How much is £500 in Lisbon in May?",
        answers("money", "climate_chart", tools=tools),
        "Lisbon",
    )

    assert MARKER not in everything(reply)
    assert kinds(reply) == ["money", "climate_chart"]


@pytest.mark.parametrize("field_name", ["sentences", "answer"])
async def test_a_reply_with_words_of_its_own_is_refused(run: Run, field_name: str) -> None:
    script = {**answers("climate_chart"), field_name: f"Expect 35°C {MARKER}."}

    with pytest.raises(ResearchError) as error:
        await run("What's Lisbon like in May?", script, "Lisbon")
    assert MARKER not in str(error.value)


async def test_only_a_card_that_is_shown_has_a_sentence(run: Run) -> None:
    """Working: the fixtures' money card says one euro to the pound; only the weather is shown.
    Source: data/scripted_facts.json."""
    tools = calls({"kind": "money"}, {"kind": "climate_chart"})
    script = answers("climate_chart", tools=tools)
    reply = await run("What's Lisbon like in May?", script, "Lisbon")

    assert reply.text == MAY_WEATHER
    assert kinds(reply) == ["climate_chart"]


async def test_a_choice_of_nothing_shows_every_card_fetched(run: Run) -> None:
    script = answers(tools=calls({"kind": "climate_chart"}))
    reply = await run("What's Lisbon like in May?", script, "Lisbon")

    assert reply.text == MAY_WEATHER
    assert kinds(reply) == ["climate_chart"]


async def test_two_months_get_a_card_and_a_sentence_each(run: Run) -> None:
    """Working: the fixtures give every month the same figures.
    Source: data/scripted_facts.json."""
    tools = calls({"kind": "climate_chart", "month": 5}, {"kind": "climate_chart", "month": 10})
    script = answers("climate_chart", tools=tools)
    reply = await run("Lisbon in May or October?", script, "Lisbon", when=None)

    assert kinds(reply) == ["climate_chart", "climate_chart"]
    assert reply.text == f"{MAY_WEATHER} {MAY_WEATHER.replace('May', 'October')}"
    assert reply.checked == ("Checked typical weather for Lisbon",)


async def test_the_time_difference_with_no_month_is_todays(run: Run) -> None:
    """Working: the fixtures put the place 60 minutes ahead; today is 22 December.
    Source: data/scripted_facts.json."""
    question = "What's the time difference for Porto?"
    reply = await run(question, answers("time_difference"), "Porto", when=None)

    assert reply.text.startswith("Today, 22 December, Porto is 1 hour ahead of the UK.")


async def test_a_month_without_its_year_is_asked_for_beside_the_other_months_card(run: Run) -> None:
    tools = calls({"kind": "climate_chart", "month": 5}, {"kind": "climate_chart", "month": 10})
    script = answers("climate_chart", tools=tools)
    reply = await run("Porto's weather in May or October 2028?", script, "Porto", when=None)

    assert kinds(reply)[0] == "climate_chart"
    assert reply.text.startswith("In October, Porto typically has ")
    assert (
        "Which year do you mean? Say the month and year together, for example May 2028."
        in reply.text
    )


async def test_a_source_with_nothing_does_not_hide_the_year_that_is_needed(run: Run) -> None:
    madrid = listed("Madrid", "Spain")
    tools = calls({"kind": "sea_conditions"}, {"kind": "public_holidays", "month": 5})
    script = answers("sea_conditions", "public_holidays", tools=tools)
    question = "How warm is the sea in Madrid in August 2027? Any holidays there in May?"
    reply = await run(question, script, "Madrid", current=madrid)

    assert reply.text == (
        "Layover has no sea temperature for Madrid. "
        "Which year do you mean? Say the month and year together, for example May 2028."
    )


async def test_a_year_that_is_not_beside_the_month_is_asked_for(run: Run) -> None:
    script = answers("climate_chart", tools=calls({"kind": "climate_chart", "month": 5}))
    reply = await run("We go in 2028. Is Porto warm in May?", script, "Porto", when=None)

    assert reply.text == (
        "Which year do you mean? Say the month and year together, for example May 2028."
    )
    card = reply.widgets[0]
    assert isinstance(card, NotKnown)
    assert card.missing == "The year you mean"


AHEAD = (
    "Layover can only look up months to come. "
    "Say the month and year together, for example May 2028."
)


async def test_a_past_month_and_year_is_told_that_layover_looks_ahead(run: Run) -> None:
    """Today is 22 December 2026, so May 2019 has passed."""
    script = answers("climate_chart", tools=calls({"kind": "climate_chart", "month": 5}))
    reply = await run(
        "What was the weather in Porto in May 2019?", script, "Porto", current=PORTO, when=None
    )

    assert reply.text == AHEAD
    [card] = reply.widgets
    assert isinstance(card, NotKnown)
    assert (card.missing, card.instead) == ("A month to come", "Say the month and year")


@pytest.mark.parametrize(
    "question",
    ["Was 3 December 2026 warm in Porto?", "What was the weather in Porto in May last year?"],
)
async def test_a_past_day_and_last_year_are_told_that_layover_looks_ahead(
    run: Run, question: str
) -> None:
    """Today is 22 December 2026, so 3 December 2026 and May 2025 have passed."""
    month_number = 12 if "December" in question else 5
    tools = calls({"kind": "climate_chart", "month": month_number})
    script = answers("climate_chart", tools=tools)
    reply = await run(question, script, "Porto", current=PORTO, when=None)

    assert reply.text == AHEAD


async def test_a_past_month_is_said_beside_the_month_that_can_be_answered(run: Run) -> None:
    tools = calls({"kind": "climate_chart", "month": 5}, {"kind": "climate_chart", "month": 10})
    script = answers("climate_chart", tools=tools)
    question = "Porto's weather in May 2019 and October 2027?"
    reply = await run(question, script, "Porto", current=PORTO, when=None)

    assert kinds(reply) == ["climate_chart"]
    assert reply.text.startswith("In October, Porto typically has ")
    assert reply.text.endswith(f"(averages for 1991 to 2020). {AHEAD}")


async def test_a_past_month_beside_one_with_no_year_is_told_that_layover_looks_ahead(
    run: Run,
) -> None:
    """One thing is asked at a time, and this one explains why and asks for month and year."""
    tools = calls({"kind": "climate_chart", "month": 5}, {"kind": "climate_chart", "month": 10})
    script = answers("climate_chart", tools=tools)
    reply = await run("Porto in May 2019, or October?", script, "Porto", current=PORTO, when=None)

    assert reply.text == AHEAD


async def test_weather_and_time_with_no_month_gives_the_time_and_asks_for_the_month(
    run: Run,
) -> None:
    tools = calls({"kind": "climate_chart"}, {"kind": "time_difference"})
    script = answers("climate_chart", "time_difference", tools=tools)
    question = "What's the weather and the time difference in Porto?"
    reply = await run(question, script, "Porto", when=None)

    assert kinds(reply)[0] == "time_difference"
    assert reply.text.startswith("Today, 22 December, Porto is 1 hour ahead of the UK.")
    assert "Tell Layover when you would go to see the weather, daylight and holidays." in reply.text


async def test_a_follow_up_is_about_the_place_just_answered(run: Run) -> None:
    tools = calls({"kind": "climate_chart", "month": 8})
    script = answers("climate_chart", tools=tools)
    reply = await run("And in August?", script, answered=PORTO)

    assert reply.text.startswith("In August, Porto typically has ")


async def test_a_source_with_nothing_is_said_and_traced(run: Run) -> None:
    madrid = listed("Madrid", "Spain")
    question = "How warm is the sea in Madrid in August?"
    tools = calls({"kind": "sea_conditions", "month": 8})
    script = answers("sea_conditions", tools=tools)
    reply = await run(question, script, "Madrid", current=madrid)

    assert kinds(reply)[0] == "not_known"
    assert reply.text.startswith("Layover has no sea temperature for Madrid.")
    assert reply.checked == ("Couldn't get the sea temperature for Madrid",)


async def test_no_place_named_uses_the_trips_place(run: Run) -> None:
    reply = await run("What's the weather like?", answers("climate_chart"))

    (card,) = reply.widgets
    assert isinstance(card, ClimateChart)
    assert card.about is not None
    assert card.about.id == LISBON.id


async def test_no_place_at_all_asks_which_place(run: Run) -> None:
    reply = await run("What's the weather like?", None, current=None)

    assert reply.text == WHICH_PLACE_TEXT
    assert kinds(reply) == ["not_known"]


async def test_another_place_is_answered_and_offered_and_nothing_changes(run: Run) -> None:
    reply = await run("What currency is used in Porto?", answers("money"), "Porto")

    assert kinds(reply) == ["money", "place_offer"]
    card = reply.widgets[0]
    assert isinstance(card, Money)
    assert card.about is not None
    assert card.about.id == PORTO.id
    assert reply.set_place is None


async def test_a_country_question_answers_its_currency(run: Run) -> None:
    reply = await run("What currency does Portugal use?", answers("money"), "Portugal")

    card = reply.widgets[0]
    assert isinstance(card, Money)
    assert card.about is not None
    assert card.about.country == "Portugal"
    assert reply.set_place is None


async def test_a_country_question_refuses_weather_and_asks_for_a_town(run: Run) -> None:
    reply = await run(
        "What's the weather in Portugal?",
        answers("climate_chart"),
        "Portugal",
        current=None,
    )

    assert reply.text.startswith(NEEDS_TOWN_TEXT.format(name="Portugal"))
    assert "Which town in Portugal" in reply.text
    assert kinds(reply) == ["not_known"]
    assert reply.ask_town


async def test_an_entry_question_is_answered_from_the_official_page(run: Run) -> None:
    """INTENT-08. No script entry: the model is never asked."""
    reply = await run("Do I need a visa for Portugal?", None, "Portugal")

    assert reply.text == ADVICE_TEXT.format(name="Portugal")
    assert kinds(reply) == ["advice_card", "passages"]
    assert reply.checked == ("Checked travel advice for Portugal",)
    assert run.pages.asked == ["portugal"]
    assert run.asked == ["advice_card"]


async def test_the_model_can_also_say_a_question_is_about_entry(run: Run) -> None:
    said = answers(about="entry_or_safety", tools=[])
    reply = await run("How are things for visitors there?", said)

    assert reply.text == WHOLE_TEXT.format(name="Portugal")
    assert kinds(reply) == ["advice_card", "passages"]


async def test_an_advice_question_about_the_trips_own_place_asks_no_country(run: Run) -> None:
    """Valencia is a name many places share; a trip about Spain's means that one (#287)."""
    reply = await run("Is Valencia safe?", None, "Valencia", current=listed("Valencia", "Spain"))

    assert kinds(reply) == ["advice_card"]  # no recording for Spain: the link alone
    assert run.pages.asked == ["spain"]


async def test_a_trip_saved_under_an_old_country_gets_todays_page(run: Run) -> None:
    yalta = listed("Yalta", "Ukraine").model_copy(update={"country": "Russia"})

    reply = await run("Is it safe?", None, current=yalta)

    assert run.pages.asked == ["ukraine"]
    assert reply.widgets[0].about == PlaceRef(id=yalta.id, country="Russia")  # type: ignore[union-attr]


@pytest.mark.parametrize("named", [(), ("Victoria",), ("Positano",)])
async def test_an_advice_question_with_no_place_still_links_to_the_advice(
    run: Run, named: tuple[str, ...]
) -> None:
    reply = await run("Do I need a visa?", None, *named, current=None)

    (widget,) = [w for w in reply.widgets if isinstance(w, NotKnown)]
    assert str(widget.link) == TRAVEL_ADVICE
    assert run.pages.asked == []


@pytest.mark.parametrize(
    "script",
    [
        answers(tools=[]),
        answers(about="other", tools=[]),
    ],
)
async def test_nothing_found_is_not_known_with_no_web_search(
    run: Run, script: dict[str, Any]
) -> None:
    reply = await run("How many trams does Lisbon have?", script, "Lisbon")

    assert reply.text == NOT_KNOWN_TEXT
    assert kinds(reply) == ["not_known"]


async def test_a_side_question_leaves_the_brief_place_and_pins_unchanged(run: Run) -> None:
    """INTENT-07. The research step returns nothing to save: no brief, no place, no refusal.
    A pin is only made by "Add to trip" (tests/api), never by a reply."""
    brief = BriefState(when="May", nights=4, brief_state="editing")
    reply = await run(
        "What's Porto like in August?",
        answers("climate_chart", tools=calls({"kind": "climate_chart", "month": 8})),
        "Porto",
        brief=brief,
    )

    assert (reply.brief, reply.set_place, reply.declined) == (None, None, ())
    card = reply.widgets[0]
    assert isinstance(card, ClimateChart)
    assert card.highlight_month == 8


async def test_a_waiting_summary_no_longer_waits_after_an_offer(run: Run) -> None:
    brief = BriefState(when="May", brief_state="waiting")
    reply = await run("What currency is used in Porto?", answers("money"), "Porto", brief=brief)

    assert reply.brief is not None
    assert reply.brief.brief_state == "editing"


async def test_each_tool_call_shows_in_the_trace(run: Run) -> None:
    reply = await run("Weather and money in Lisbon?", answers("climate_chart", "money"), "Lisbon")

    assert run.asked == ["climate_chart", "money"]
    assert reply.checked == (
        "Checked typical weather for Lisbon",
        "Checked money in Lisbon",
    )


async def test_at_most_four_calls_are_answered(run: Run) -> None:
    asked = ["map", "place_intro", "climate_chart", "money", "daylight", "public_holidays"]
    script = answers("map", tools=calls(*({"kind": kind} for kind in asked)))
    reply = await run("Tell me everything about Lisbon", script, "Lisbon")

    assert len(reply.checked) == 4


async def test_a_question_about_the_trips_place_reuses_its_saved_facts(run: Run) -> None:
    """Working: the saved card's high is 24, the fixtures' is 20, so 24 can only be the saved
    one. Source: the card below."""
    saved = StoredFact(
        "climate_chart",
        "2027-05",
        ClimateChart(
            kind="climate_chart",
            state="filled",
            place="Lisbon",
            highlight_month=5,
            months=[ClimateMonth(month=5, high_c=24, low_c=14, rainy_days=3)],
            sources=[
                SourceLabel(
                    status="live", source="A test", captured_at=datetime(2026, 12, 22, tzinfo=UTC)
                )
            ],
        ),
        datetime.now(UTC),
    )
    reply = await run(
        "What's Lisbon like in May?",
        answers("climate_chart"),
        "Lisbon",
        saved=[saved],
    )

    assert reply.text.startswith("In May, Lisbon typically has highs of 24°C, lows of 14°C")
    assert reply.widgets[0].sources[0].status == "cached"


async def test_saved_facts_are_not_used_for_another_place(run: Run) -> None:
    """Working: the trip's saved card has a high of 31 and is about Lisbon; Porto is asked, and
    the fixtures' high is 20. Source: the card below and data/scripted_facts.json."""
    label = SourceLabel(
        status="live", source="A test", captured_at=datetime(2026, 12, 22, tzinfo=UTC)
    )
    card = ClimateChart(
        kind="climate_chart",
        state="filled",
        place="Lisbon",
        highlight_month=5,
        months=[ClimateMonth(month=5, high_c=31)],
        sources=[label],
    )
    saved = StoredFact("climate_chart", "2027-05", card, datetime.now(UTC))
    question = "What's Porto like in May?"
    reply = await run(question, answers("climate_chart"), "Porto", saved=[saved])

    assert reply.text.startswith("In May, Porto typically has highs of 20°C")


@pytest.mark.parametrize(
    "question",
    [
        "Do I need ETIAS for Spain?",
        "What documents do I need for Turkey?",
        "How long can I stay in Morocco?",
        "Is Naples dodgy?",
        "Are there pickpockets in Rome?",
        "Is Cairo risky?",
        "Do I need any injections for Kenya?",
        "Can I get into France with an ID card?",
        "Can I walk alone at night in Lisbon?",
        "Is it fine for solo travellers at night?",
        "Do I need a v\u200bisa?",
        "Is Lisbon s\u0430fe?",
        "\uff36\uff29\uff33\uff21 for Turkey?",
    ],
)
def test_an_entry_or_safety_question_is_caught(question: str) -> None:
    assert asks_advice(question)


@pytest.mark.parametrize(
    "question",
    [
        "What's Lisbon like in May?",
        "How long is daylight in Reykjavik?",
        "What money do they use in Turkey?",
        "How warm is the sea at night in August?",
    ],
)
def test_an_ordinary_question_is_not(question: str) -> None:
    assert not asks_advice(question)


async def test_two_sums_get_a_card_and_a_sentence_each(run: Run) -> None:
    """Working: the fixtures give one euro to the pound, so £500 is €500 and £600 is €600.
    Source: data/scripted_facts.json."""
    tools = calls({"kind": "money", "amount": "£500"}, {"kind": "money", "amount": "£600"})
    question = "What is £500 to £600 in Lisbon?"
    reply = await run(question, answers("money", tools=tools), "Lisbon")

    assert kinds(reply) == ["money", "money"]
    assert "£500 is about €500." in reply.text
    assert "£600 is about €600." in reply.text


@pytest.mark.parametrize(
    ("question", "script", "when"),
    [
        ("What's the weather in Porto?", answers(tools=calls({"kind": "climate_chart"})), None),
        ("How warm is it in Porto?", answers(tools=[]), "May"),
        ("Porto?", answers(about="other", tools=[]), "May"),
    ],
    ids=["month-question", "no-call", "other"],
)
async def test_a_not_known_card_about_one_place_says_which(
    run: Run, question: str, script: dict[str, Any], when: str | None
) -> None:
    reply = await run(question, script, "Porto", when=when)

    (card,) = reply.widgets[:1]
    assert isinstance(card, NotKnown)
    assert card.about is not None
    assert (card.about.id, card.about.country) == (PORTO.id, "Portugal")


async def test_the_town_question_and_a_missing_fact_say_which_place(run: Run) -> None:
    portugal = await run(
        "What's the weather in Portugal?", answers("climate_chart"), "Portugal", current=None
    )
    madrid = listed("Madrid", "Spain")
    tools = calls({"kind": "sea_conditions", "month": 8})
    inland = await run(
        "How warm is the sea in Madrid in August?",
        answers("sea_conditions", tools=tools),
        "Madrid",
        current=madrid,
    )

    for reply, country in ((portugal, "Portugal"), (inland, "Spain")):
        card = reply.widgets[0]
        assert isinstance(card, NotKnown)
        assert card.about is not None
        assert card.about.country == country
        assert not isinstance(card, PlaceWidget)  # never counted as a card of facts


async def test_two_places_of_one_name_ask_which(run: Run) -> None:
    reply = await run("What's Barcelona like?", None, "Barcelona", current=None)

    (card,) = reply.widgets
    assert card.kind == "choices"
    assert card.sets_place is False
    assert card.question == "Which Barcelona do you mean?"
    assert run.asked == []


async def test_a_place_layover_does_not_have_is_not_answered_about_another(run: Run) -> None:
    reply = await run("What's the weather in Positano?", None, "Positano")

    assert kinds(reply) == ["not_known"]
    assert reply.text == "Layover can't find that place."
    assert run.asked == []


async def test_every_scripted_question_has_a_scripted_choice(run: Run) -> None:
    """The website's browser tests need both, and each answer shows a card."""
    script = scripted.load_script()
    asked = {
        text
        for text, entry in script["classifier"].items()
        if entry["intent"] == "destination_facts"
    }
    assert asked == set(script["research"])
    for text, entry in script["research"].items():
        name = "Barcelona" if "Barcelona" in text else "Lisbon"
        current = listed("Barcelona", "Spain") if name == "Barcelona" else LISBON
        reply = await run(text, entry, name, current=current)
        # No fact named: a question for the travel guide.
        assert (entry["show"] or ["passages"])[0] in kinds(reply), text


# --- The real model (recorded; `make record-agents`) ---------------------------------------------
# These prove what a script can't: that the model calls the tool for the right fact and answers in
# the structured form. Every word the traveller reads is code's.


async def recorded(
    models: AgentModels, server: MCPServer, question: str, place: TripPlace
) -> tuple[Reply, list[str]]:
    asked: list[str] = []
    reply = await research(
        question,
        place,
        month(2027, 5),
        models=models,
        server=server,
        on_tool=lambda kind, got: asked.append(kind),
        today=TODAY,
        advise=advice.answerer(Pages()),
    )
    return reply, asked


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_the_model_gets_the_weather_for_the_question(
    models: AgentModels, facts_server: MCPServer
) -> None:
    reply, asked = await recorded(models, facts_server, "What's the weather like in May?", LISBON)

    assert "climate_chart" in asked
    assert "climate_chart" in kinds(reply)


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_the_model_answers_a_countrys_currency(
    models: AgentModels, facts_server: MCPServer
) -> None:
    portugal = about_place(next(p for p in places() if p.name == "Portugal"))

    reply, asked = await recorded(
        models, facts_server, "What currency does Portugal use?", portugal
    )

    assert asked == ["money"]
    assert kinds(reply) == ["money"]


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_the_model_passes_an_amount_in_pounds_to_the_tool(
    models: AgentModels, facts_server: MCPServer
) -> None:
    """Working: the fixtures give one euro to the pound, so 500 pounds is 500 euros: 50000
    cents. Source: data/scripted_facts.json."""
    reply, _ = await recorded(models, facts_server, "How much is £500 in Lisbon?", LISBON)

    (card,) = reply.widgets
    assert isinstance(card, Money)
    assert card.conversion is not None
    assert card.conversion.amount.amount_minor == 50000
    assert card.conversion.converted.amount_minor == 50000


# --- A name several countries' pages answer to (#435) ----------------------------------------
# An advice question never quotes one country's page for a name another country also has:
# regions and countries count, not only towns. Working: the listings are in data/places.json.


def pages_offered(reply: Reply) -> set[str]:
    (choices,) = [w for w in reply.widgets if isinstance(w, Choices)]
    return {option.place.country for option in choices.options or [] if option.place}


@pytest.mark.parametrize(
    ("name", "countries"),
    [
        ("Goa", {"India", "Philippines"}),
        ("Boa Vista", {"Brazil", "Cape Verde"}),
        ("Arizona", {"Honduras", "United States"}),
        (
            "Florida",
            {"Argentina", "Colombia", "Cuba", "Honduras", "United States", "Uruguay"},
        ),
        ("Colorado", {"Brazil", "United States"}),
        ("Montana", {"Bulgaria", "United States"}),
        ("Saba", {"Honduras", "Netherlands"}),
        ("New Brunswick", {"Canada", "United States"}),
        ("Asturias", {"Philippines", "Spain"}),
        ("Georgia", {"Georgia", "United States"}),
        # A country's short form is also a town's own name elsewhere.
        ("Salvador", {"Brazil", "El Salvador", "Philippines"}),
        ("Van", {"Turkey", "Vanuatu"}),
    ],
)
async def test_a_shared_name_asks_which_country_and_quotes_nothing(
    run: Run, name: str, countries: set[str]
) -> None:
    reply = await run(f"Is {name} safe?", None, name, current=None)

    assert pages_offered(reply) == countries
    assert kinds(reply) == ["choices"]
    assert run.pages.asked == []
    # The official link goes with the question (design 6c.5).
    assert str(reply.widgets[0].link) == TRAVEL_ADVICE  # type: ignore[union-attr]


async def test_holland_is_the_netherlands(run: Run) -> None:
    reply = await run("Is Holland safe?", None, "Holland", current=None)

    assert run.pages.asked == ["netherlands"]
    assert not [w for w in reply.widgets if isinstance(w, Choices)]


async def test_kashmir_never_quotes_iran(run: Run) -> None:
    """The list's only Kashmir is a town in Iran, so Layover asks, with the official link."""
    reply = await run("Is Kashmir safe?", None, "Kashmir", current=None)

    assert run.pages.asked == []
    (card,) = reply.widgets
    assert isinstance(card, NotKnown)
    assert str(card.link) == TRAVEL_ADVICE
    assert "Iran" not in everything(reply)


async def test_the_sahel_is_not_a_town_in_morocco(run: Run) -> None:
    """GOV.UK gives "Sahel" as another name of some twenty countries."""
    reply = await run("Is the Sahel safe?", None, "Sahel", current=None)

    assert kinds(reply) == ["not_known"]
    assert run.pages.asked == []


async def test_the_trips_own_place_answers_its_own_shared_name(run: Run) -> None:
    goa = listed("Goa", "Philippines")

    await run("Is Goa safe?", None, "Goa", current=goa)

    assert run.pages.asked == ["philippines"]


async def test_the_model_saying_entry_asks_which_country_too(run: Run) -> None:
    """Words the code does not catch: the model says the question is about entry or safety, and
    the name is still not guessed."""
    said = answers(about="entry_or_safety", tools=[])
    reply = await run("Any advice for gay couples in Goa?", said, "Goa", current=None)

    assert pages_offered(reply) == {"India", "Philippines"}
    assert kinds(reply) == ["choices"]  # nothing quoted
    assert reply.checked == ()


# Two names in one question (#435): each is worked out as one name is, and a page is quoted
# only when they all lead to it.
TBILISI = listed("Tbilisi", "Georgia")
NEW_DELHI = listed("New Delhi", "India")


@pytest.mark.parametrize(
    "names",
    [
        ("Goa", "Kerala"),
        ("Kashmir", "Ladakh"),
        ("Holland", "Belgium"),
        ("Colorado", "Utah"),
        ("Asturias", "Cantabria"),
        ("Arizona", "Nevada"),
        ("France", "Spain"),
    ],
)
async def test_names_on_different_pages_are_asked_about_one_at_a_time(
    run: Run, names: tuple[str, str]
) -> None:
    question = f"Is {names[0]} or {names[1]} safe?"

    reply = await run(question, None, *names, current=None)

    assert reply.text == ASK_ONE_TEXT
    assert kinds(reply) == ["not_known"]  # nothing quoted, and no offer of either
    assert str(reply.widgets[0].link) == TRAVEL_ADVICE  # type: ignore[union-attr]
    assert run.pages.asked == []


# A name beside a country means its listing there only when the traveller's words join them.
@pytest.mark.parametrize(
    ("question", "names", "current", "page"),
    [
        ("Is Goa or Kerala safe?", ("Goa", "Kerala"), NEW_DELHI, "india"),
        ("Is Goa in India safe?", ("Goa", "India"), None, "india"),
        ("Is Goa, India safe?", ("Goa", "India"), LISBON, "india"),
        ("Is Goa (India) safe?", ("Goa", "India"), None, "india"),
        ("Goa India: is it safe?", ("Goa", "India"), None, "india"),
        ("Is India's Goa safe?", ("Goa", "India"), None, "india"),
        ("Is  góa,  INDIA safe?", ("Goa", "India"), None, "india"),
        ("Is Kashmir, India safe?", ("Kashmir", "India"), None, "india"),
        ("Is Paris in the USA safe?", ("Paris", "USA"), None, "usa"),
        ("Do I need a visa for Georgia, USA?", ("Georgia", "USA"), None, "usa"),
    ],
)
async def test_names_that_lead_to_one_page_quote_it_and_offer_nothing(
    run: Run, question: str, names: tuple[str, str], current: TripPlace | None, page: str
) -> None:
    reply = await run(question, None, *names, current=current)

    assert run.pages.asked == [page]
    assert kinds(reply)[0] == "advice_card"
    assert "place_offer" not in kinds(reply)


@pytest.mark.parametrize(
    ("question", "names"),
    [
        ("Is Paris or the USA safer?", ("Paris", "USA")),
        ("Is Goa or India safer?", ("Goa", "India")),
        ("Goa vs India, which is safer?", ("Goa", "India")),
        ("Is India or Goa safer?", ("India", "Goa")),
        ("Is India, Goa safe?", ("India", "Goa")),
        ("Are Kashmir and Portugal safe?", ("Kashmir", "Portugal")),
        ("Are Kashmir and India safe?", ("Kashmir", "India")),
        ("Is Georgia or Armenia safer?", ("Georgia", "Armenia")),
        # The model's spelling is not in the message: not joined.
        ("Is Goa, Bharat safe?", ("Goa", "India")),
    ],
)
async def test_two_places_side_by_side_are_asked_about_one_at_a_time(
    run: Run, question: str, names: tuple[str, str]
) -> None:
    reply = await run(question, None, *names, current=None)

    assert reply.text == ASK_ONE_TEXT
    assert kinds(reply) == ["not_known"]
    assert str(reply.widgets[0].link) == TRAVEL_ADVICE  # type: ignore[union-attr]
    assert run.pages.asked == []


# Georgia is a country and a US state: the trip decides, else Layover asks.
@pytest.mark.parametrize(
    ("name", "current", "page"),
    [
        ("Georgia", TBILISI, "georgia"),
        ("Georgia", listed("Atlanta", "United States"), "usa"),
        ("Florida", listed("Miami", "United States"), "usa"),
    ],
)
async def test_a_meaning_on_the_trips_own_page_answers(
    run: Run, name: str, current: TripPlace, page: str
) -> None:
    await run(f"Is {name} safe?", None, name, current=current)

    assert run.pages.asked == [page]


# The trip's page settles a name only for a region or a country on it, never a town.
NEW_YORK = listed("New York City", "United States")


@pytest.mark.parametrize(
    ("name", "current"),
    [
        ("Paris", NEW_YORK),
        ("Barcelona", listed("Manila", "Philippines")),
        ("Boston", listed("London", "United Kingdom")),
    ],
)
async def test_a_town_on_the_trips_page_is_not_taken_for_the_name(
    run: Run, name: str, current: TripPlace
) -> None:
    reply = await run(f"Is {name} safe?", None, name, current=current)

    assert kinds(reply) == ["choices"]
    assert len(pages_offered(reply)) > 1
    assert run.pages.asked == []


async def test_two_towns_on_the_trips_page_are_not_taken_for_the_names(run: Run) -> None:
    reply = await run("Is Paris or Rome safe?", None, "Paris", "Rome", current=NEW_YORK)

    assert reply.text == ASK_ONE_TEXT
    assert run.pages.asked == []


async def test_a_trip_with_no_gov_uk_page_settles_no_name(run: Run) -> None:
    """Jersey has none, and nor has Christmas Island: having none in common settles nothing."""
    helier = listed("Saint Helier", "Jersey")

    reply = await run("Is Saint Peter safe?", None, "Saint Peter", current=helier)

    assert pages_offered(reply) == {"Antigua and Barbuda", "Barbados", "Jersey"}
    assert run.pages.asked == []


# A town elsewhere with a country's own name does not put the country in question.
@pytest.mark.parametrize(("name", "page"), [("Lebanon", "lebanon"), ("Jamaica", "jamaica")])
async def test_a_countrys_own_name_means_the_country(run: Run, name: str, page: str) -> None:
    await run(f"Is {name} safe?", None, name, current=None)

    assert run.pages.asked == [page]


@pytest.mark.parametrize("name", ["USA", "America"])
@pytest.mark.parametrize("current", [None, LISBON], ids=["no-trip", "on-a-trip"])
async def test_usa_and_america_are_the_united_states(
    run: Run, name: str, current: TripPlace | None
) -> None:
    reply = await run(f"Do I need a visa for {name}?", None, name, current=current)

    assert run.pages.asked == ["usa"]
    assert kinds(reply)[0] == "advice_card"


def test_usa_with_its_country_is_still_the_japanese_town() -> None:
    target = asked_place([PlaceAsk(name="Usa", country="Japan")], PlaceState(), advice=True)

    assert isinstance(target, TripPlace)
    assert (target.name, target.country) == ("Usa", "Japan")


@pytest.mark.parametrize(
    ("name", "country", "found"),
    [
        ("Kashmir", "India", "India"),
        ("Holland", "Netherlands", "Netherlands"),
        ("Sahel", "Mali", "Mali"),
    ],
)
def test_a_reviewed_name_with_its_country_takes_that_countrys_page(
    name: str, country: str, found: str
) -> None:
    target = asked_place([PlaceAsk(name=name, country=country)], PlaceState(), advice=True)

    assert isinstance(target, TripPlace)
    assert target.country == found


async def test_other_questions_about_a_shared_name_are_as_before(run: Run) -> None:
    """Weather for "Goa" is the town's, as it was: only advice asks."""
    reply = await run("What's Goa like in May?", answers("climate_chart"), "Goa", current=None)

    assert kinds(reply)[0] == "climate_chart"
