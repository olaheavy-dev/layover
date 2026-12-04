"""The brief agent (build plan 2, Task 10 step 2): the model's words always pass through
`find_departure` and `parse_budget`, and the wording comes from code.

Departures are read from backend/src/app/data/uk_airports.json (OurAirports, Wikidata P931).
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from mcp.server.mcpserver import MCPServer

from app.agents.brief import (
    CHOOSE_TEXT,
    CONFIRMED_TEXT,
    QUESTIONS,
    BriefExtraction,
    checked,
    extract,
    reply_for,
)
from app.agents.models import AgentModels
from app.brief.budget import OtherCurrency, Pounds, Unclear
from app.brief.state import BriefState, Extracted, next_step
from app.contract.common import MoneyValue
from app.contract.widgets.brief_summary import BriefSummary
from app.contract.widgets.choices import Choices
from app.tools.airports import Choose, Found, NotUK, find_departure

pytestmark = pytest.mark.anyio


MAN = find_departure("MAN")
assert isinstance(MAN, Found)


def waiting() -> BriefState:
    assert isinstance(MAN, Found)
    return BriefState(
        origin=MAN.departure,
        when="May 2027",
        nights=5,
        adults=2,
        budget=MoneyValue(amount_minor=80_000, currency="GBP"),
        feel="warm and relaxed",
        brief_state="waiting",
    )


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_whole_request_is_read_through_the_tools(
    models: AgentModels, server: MCPServer
) -> None:
    """Working: "about £800" is 800 pounds x 100 = 80,000 pence (parse_budget); "Manchester" has
    one UK airport, MAN (find_departure). Source: the traveller's words; uk_airports.json."""
    got = await extract(
        "Somewhere warm and relaxed in May 2027 for 5 nights, two of us, about £800, "
        "flying from Manchester",
        BriefState(),
        QUESTIONS["origin"],
        models=models,
        server=server,
    )
    assert got.origin == MAN
    assert got.budget == Pounds(MoneyValue(amount_minor=80_000, currency="GBP"))
    assert got.nights == 5
    assert got.adults == 2
    assert got.when
    assert "May" in got.when


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_city_with_several_airports_comes_back_as_a_choice(
    models: AgentModels, server: MCPServer
) -> None:
    got = await extract(
        "From London", BriefState(), QUESTIONS["origin"], models=models, server=server
    )
    assert isinstance(got.origin, Choose)
    assert got.origin.options[0].kind == "city_group"


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_budget_in_euros_is_never_converted(models: AgentModels, server: MCPServer) -> None:
    state = replace(waiting(), budget=None, brief_state="editing")
    got = await extract("800 euros", state, QUESTIONS["budget"], models=models, server=server)
    assert got.budget == OtherCurrency("EUR")


@pytest.mark.vcr
@pytest.mark.block_network
@pytest.mark.usefixtures("cassette_needed")
async def test_a_correction_to_the_summary_is_read(models: AgentModels, server: MCPServer) -> None:
    """BRIEF-02. Working: "£900" is 900 x 100 = 90,000 pence. Source: the traveller's words."""
    got = await extract(
        "Nearly, but make the budget £900",
        waiting(),
        "Is this summary right?",
        models=models,
        server=server,
    )
    assert got.budget == Pounds(MoneyValue(amount_minor=90_000, currency="GBP"))
    assert not got.confirms


def test_the_models_values_are_read_again_by_the_tools() -> None:
    """Whatever the model wrote, the departure and budget come from the tools."""
    got = checked(
        BriefExtraction(
            origin_text="Paris",
            when=None,
            nights=None,
            adults=None,
            children=None,
            budget_text="800",
            feel=None,
            confirms=False,
        )
    )
    assert isinstance(got.origin, NotUK)
    assert got.budget == Unclear("800")


def test_a_choice_is_a_choices_widget_backed_by_the_data() -> None:
    """WIDGET-21 (part): every option is a departure from the data file, with Cached sources."""
    london = find_departure("London")
    assert isinstance(london, Choose)
    reply = reply_for(next_step(BriefState(), Extracted(origin=london)))
    assert reply.text == CHOOSE_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, Choices)
    assert [o.departure for o in widget.options or []] == london.options
    assert widget.options
    assert widget.options[0].value == "any-london"
    assert {s.source for s in widget.sources} == {"OurAirports", "Wikidata"}
    assert all(s.status == "cached" and s.data_date for s in widget.sources)


def test_the_summary_restates_the_brief_from_its_values() -> None:
    """Working: 80,000 pence is £800 (format_pounds). Source: the brief's own values."""
    state = replace(waiting(), brief_state="editing", feel=None)
    reply = reply_for(next_step(state, Extracted(feel="warm and relaxed")))
    assert "Manchester (MAN)" in reply.text
    assert "£800 in total" in reply.text
    assert "5 nights" in reply.text
    assert "2 adults" in reply.text
    [widget] = reply.widgets
    assert isinstance(widget, BriefSummary)
    assert widget.brief_state == "waiting"


def test_confirming_keeps_the_brief_and_says_compare_is_not_built() -> None:
    reply = reply_for(next_step(waiting(), Extracted(confirms=True)))
    assert reply.text == CONFIRMED_TEXT
    [widget] = reply.widgets
    assert isinstance(widget, BriefSummary)
    assert widget.brief_state == "confirmed"


def test_a_problem_is_said_before_the_question_again() -> None:
    reply = reply_for(next_step(BriefState(), Extracted(origin=find_departure("Paris"))))
    assert reply.text.endswith(QUESTIONS["origin"])
    assert "UK airports only" in reply.text


def test_a_choice_says_the_budget_problem_first() -> None:
    london = find_departure("London")
    assert isinstance(london, Choose)
    reply = reply_for(
        next_step(BriefState(), Extracted(origin=london, budget=OtherCurrency("EUR")))
    )
    assert reply.text.startswith("Layover plans budgets in pounds only")
    assert reply.text.endswith(CHOOSE_TEXT)
