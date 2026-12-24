"""The research agent's one tool behind the server (build step 3, spec 6c; #434): the place is
bound by tested code, a question reuses saved facts, at most four calls are made, and "£500 is"
is worked out by code.

The sources are fakes: nothing here goes outside. Every figure is worked by hand."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.brief.travel_time import TravelTime
from app.contract.common import MoneyValue, SourceLabel
from app.contract.facts import FactKind
from app.contract.widgets import Widget
from app.contract.widgets.climate_chart import ClimateChart
from app.contract.widgets.money import Conversion, Money
from app.contract.widgets.public_holidays import PublicHolidays
from app.contract.widgets.time_difference import TimeDifference
from app.facts import FactContext, FactSource, month_params, no_params
from app.facts.asking import FactAccess, PlaceBinding, bind_place
from app.mcp.server import build_server
from app.trips.store import StoredFact
from mcp import Client
from tests.facts.places import LISBON, month

pytestmark = pytest.mark.anyio

TODAY = date(2026, 12, 22)
MAY = month(2027, 5)
LABEL = SourceLabel(status="live", source="A test", captured_at=datetime(2026, 12, 22, tzinfo=UTC))
PORTUGAL = LISBON.model_copy(
    update={"id": "Q45", "name": "Portugal", "kind": "country", "position": None}
)


class Fakes:
    """Fake fact sources that record what they were asked."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, TravelTime | None]] = []

    def card(self, kind: FactKind, ctx: FactContext) -> Widget:
        place = ctx.place.name
        if kind == "climate_chart":
            return ClimateChart(
                kind=kind,
                state="filled",
                place=place,
                highlight_month=ctx.when.month if ctx.when else None,
                sources=[LABEL],
            )
        if kind == "time_difference":
            assert ctx.when is not None
            return TimeDifference(
                kind=kind,
                state="filled",
                place=place,
                on_date=ctx.when.day,
                dates_set=ctx.when.dates_set,
                sources=[LABEL],
            )
        if kind == "public_holidays":
            return PublicHolidays(kind=kind, state="filled", place=place, sources=[LABEL])
        return Money(
            kind="money",
            state="filled",
            to_currency="EUR",
            country="Portugal",
            rate=Decimal("1.1712"),
            rate_date=date(2026, 12, 21),
            rate_kind="official",
            conversion=Conversion(
                amount=MoneyValue(amount_minor=10000, currency="GBP"),
                converted=MoneyValue(amount_minor=11712, currency="EUR"),
            ),
            sources=[LABEL],
        )

    def source(self, kind: FactKind, *, dated: bool = False) -> FactSource:
        async def fetch(ctx: FactContext) -> Widget | None:
            self.asked.append((kind, ctx.when))
            if kind == "sea_conditions":
                return None  # inland
            return self.card(kind, ctx)

        return FactSource(
            kind=kind,
            needs_month=dated,
            max_age=None,
            timeout_s=5,
            params=month_params if dated else no_params,
            fetch=fetch,
            unavailable=lambda ctx: self.card(kind, ctx),
        )

    def sources(self) -> Sequence[FactSource]:
        return (
            self.source("climate_chart", dated=True),
            self.source("public_holidays", dated=True),
            self.source("time_difference", dated=True),
            self.source("sea_conditions", dated=True),
            self.source("money"),
        )


@pytest.fixture
def fakes() -> Fakes:
    return Fakes()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(500))
    ) as made:
        yield made


async def no_search(query: Any) -> Any:
    raise AssertionError("no search here")


def server(fakes: Fakes, client: httpx.AsyncClient) -> Any:
    access = FactAccess(sources=fakes.sources, client=lambda: client, cache=lambda: None)  # type: ignore[arg-type,return-value]
    return build_server(no_search, facts=access)


def binding(**changes: Any) -> PlaceBinding:
    return PlaceBinding(**{"place": LISBON, "when": MAY, "today": TODAY, **changes})


async def ask(made: Any, bound: PlaceBinding, *calls: dict[str, Any]) -> list[dict[str, Any]]:
    answers = []
    with bind_place(bound):
        async with Client(made) as connected:
            for arguments in calls:
                result = await connected.call_tool("place_fact", arguments)
                assert not result.is_error, result.content
                answers.append(result.structured_content)
    return answers


async def test_the_tool_takes_no_place(fakes: Fakes, client: httpx.AsyncClient) -> None:
    async with Client(server(fakes, client)) as connected:
        tools = (await connected.list_tools()).tools
    tool = next(t for t in tools if t.name == "place_fact")
    assert sorted(tool.input_schema["properties"]) == ["amount", "kind", "month"]


async def test_a_client_with_no_bound_place_gets_nothing(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    async with Client(server(fakes, client)) as connected:
        result = await connected.call_tool("place_fact", {"kind": "money"})
    assert result.structured_content == {"status": "no_place"}
    assert fakes.asked == []


async def test_a_card_is_fetched_for_the_bound_place(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding()
    (answer,) = await ask(server(fakes, client), bound, {"kind": "climate_chart"})

    assert answer["status"] == "shown"
    assert answer["card"]["highlight_month"] == 5
    assert "sources" not in answer["card"]
    assert fakes.asked == [("climate_chart", MAY)]
    card = bound.cards[("climate_chart", "2027-05")]
    assert isinstance(card, ClimateChart)
    assert card.about is not None
    assert card.about.id == "Q597"
    assert bound.asked == [("climate_chart", True)]


async def test_at_most_four_calls_reach_the_sources(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding()
    answers = await ask(server(fakes, client), bound, *[{"kind": "money"}] * 6)

    assert [a["status"] for a in answers] == ["shown"] * 4 + ["limit"] * 2
    assert len(fakes.asked) == 4
    assert len(bound.asked) == 4


async def test_a_saved_fact_is_reused_and_reads_back_as_cached(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    saved = StoredFact(
        "climate_chart",
        "2027-05",
        ClimateChart(kind="climate_chart", state="filled", place="Lisbon", sources=[LABEL]),
        datetime.now(UTC),
    )
    bound = binding(saved=(saved,))
    await ask(server(fakes, client), bound, {"kind": "climate_chart"})

    assert fakes.asked == []
    assert bound.cards[("climate_chart", "2027-05")].sources[0].status == "cached"
    assert bound.asked == [("climate_chart", True)]


async def test_another_month_is_not_answered_from_the_saved_month(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    saved = StoredFact(
        "climate_chart",
        "2027-05",
        ClimateChart(kind="climate_chart", state="filled", place="Lisbon", sources=[LABEL]),
        datetime.now(UTC),
    )
    bound = binding(saved=(saved,), question="And in September?")
    await ask(server(fakes, client), bound, {"kind": "climate_chart", "month": 9})

    # September after 22 December 2026 is September 2027.
    assert fakes.asked == [("climate_chart", month(2027, 9))]


async def test_the_month_in_the_question_beats_the_models(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(question="What's Lisbon like in June?")
    await ask(server(fakes, client), bound, {"kind": "climate_chart", "month": 2})

    assert fakes.asked == [("climate_chart", month(2027, 6))]


async def test_a_dated_fact_with_no_month_asks_for_one(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(when=None)
    (answer,) = await ask(server(fakes, client), bound, {"kind": "climate_chart"})

    assert answer == {"status": "needs_month"}
    assert fakes.asked == []
    assert bound.needs_month


async def test_a_country_refuses_weather_and_answers_money(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(place=PORTUGAL)
    weather, money = await ask(
        server(fakes, client), bound, {"kind": "climate_chart"}, {"kind": "money"}
    )

    assert weather == {"status": "needs_town"}
    assert money["status"] == "shown"
    assert [kind for kind, _ in fakes.asked] == ["money"]
    assert bound.needs_town


async def test_travel_advice_is_never_fetched(fakes: Fakes, client: httpx.AsyncClient) -> None:
    (answer,) = await ask(server(fakes, client), binding(), {"kind": "advice_card"})

    assert answer == {"status": "not_available"}
    assert fakes.asked == []


@pytest.mark.parametrize(("asked", "got"), [(5, 5), (10, 10), (2, 5)])
async def test_only_a_month_the_question_names_is_taken_from_the_model(
    fakes: Fakes, client: httpx.AsyncClient, asked: int, got: int
) -> None:
    bound = binding(when=None, question="May or October?")
    await ask(server(fakes, client), bound, {"kind": "climate_chart", "month": asked})

    # After 22 December 2026 both months are in 2027; February is not named, so May, the first.
    assert fakes.asked == [("climate_chart", month(2027, got))]


async def test_two_months_keep_a_card_each(fakes: Fakes, client: httpx.AsyncClient) -> None:
    bound = binding(when=None, question="May or October?")
    await ask(
        server(fakes, client),
        bound,
        {"kind": "climate_chart", "month": 5},
        {"kind": "climate_chart", "month": 10},
    )

    assert list(bound.cards) == [("climate_chart", "2027-05"), ("climate_chart", "2027-10")]


@pytest.mark.parametrize(
    ("question", "asked", "got"),
    [
        ("Public holidays in May or October 2028?", 5, month(2028, 5)),
        ("Public holidays in May or October 2028?", 10, month(2028, 10)),
        ("Public holidays in May 2028 or October?", 10, month(2028, 10)),
        ("Public holidays in May or October next year?", 10, month(2027, 10)),
        # January comes after that December, so it is in the year that follows.
        ("Public holidays in December 2028 or January?", 1, month(2029, 1)),
        # The year beside October is October's own.
        ("Public holidays in May 2028 or October 2029?", 10, month(2029, 10)),
        (
            "Public holidays on 12 May or 3 October 2028?",
            10,
            TravelTime(2028, 10, date(2028, 10, 3), None, dates_set=True),
        ),
        # "May" and "March" are months here, however they are joined to the one with the year.
        ("Public holidays in April 2028 or May?", 5, month(2028, 5)),
        ("Public holidays in April 2028, or May?", 5, month(2028, 5)),
        ("Public holidays in April 2028 vs May?", 5, month(2028, 5)),
        ("Public holidays in February 2028 or March?", 3, month(2028, 3)),
        # The verb "may" is not the month when the month is written too.
        ("We may fly in March 2028 or May 2029. Which holidays?", 5, month(2029, 5)),
        (
            "We may fly on 3 April or 9 May 2028. Which holidays?",
            5,
            TravelTime(2028, 5, date(2028, 5, 9), None, dates_set=True),
        ),
        # A past trip's year is not the year of the month asked about.
        ("I went in May 2026, what about holidays in October?", 10, month(2027, 10)),
        ("We loved it in October 2025. Any holidays in May?", 5, month(2027, 5)),
        (
            "I went in May 2026, what about holidays on 3 December?",
            12,
            TravelTime(2027, 12, date(2027, 12, 3), None, dates_set=True),
        ),
        # The same month twice: the one still to come.
        ("Public holidays in May 2025 or May 2028?", 5, month(2028, 5)),
        # Longer than the brief's words for "when": the year is still read.
        (f"{'We are a family of four. ' * 9}Public holidays in October 2028?", 10, month(2028, 10)),
    ],
)
async def test_a_month_keeps_the_year_the_question_gives_it(
    fakes: Fakes, client: httpx.AsyncClient, question: str, asked: int, got: TravelTime
) -> None:
    """Working: today is 22 December 2026; each year is the one the question says.
    Source: Codex's review of #462."""
    bound = binding(when=None, question=question)
    await ask(server(fakes, client), bound, {"kind": "public_holidays", "month": asked})

    assert fakes.asked == [("public_holidays", got)]


@pytest.mark.parametrize("asked", [5, 10])
async def test_a_month_in_a_past_year_is_not_moved_to_another_year(
    fakes: Fakes, client: httpx.AsyncClient, asked: int
) -> None:
    bound = binding(question="Public holidays in May or October 2025?")
    (answer,) = await ask(server(fakes, client), bound, {"kind": "public_holidays", "month": asked})

    assert answer == {"status": "needs_month"}
    assert fakes.asked == []


@pytest.mark.parametrize(
    "question",
    [
        "I may fly to Lisbon, what's the time difference?",
        "We went in May 2019. What's the time difference in Lisbon?",
    ],
)
async def test_words_that_give_no_travel_month_get_todays_time_difference(
    fakes: Fakes, client: httpx.AsyncClient, question: str
) -> None:
    bound = binding(when=None, question=question)
    await ask(server(fakes, client), bound, {"kind": "time_difference"})

    assert fakes.asked == [("time_difference", TravelTime(2026, 12, TODAY, None, dates_set=True))]


async def test_the_time_difference_in_a_past_month_is_not_answered_with_todays(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(when=None, question="What was the time difference in May 2025?")
    (answer,) = await ask(server(fakes, client), bound, {"kind": "time_difference", "month": 5})

    assert answer == {"status": "needs_month"}
    assert fakes.asked == []
    assert bound.needs_month


@pytest.mark.parametrize(
    "order", [("climate_chart", "time_difference"), ("time_difference", "climate_chart")]
)
async def test_todays_time_difference_does_not_answer_the_month_the_weather_needs(
    fakes: Fakes, client: httpx.AsyncClient, order: tuple[str, str]
) -> None:
    bound = binding(when=None, question="What's the weather and the time difference in Lisbon?")
    await ask(server(fakes, client), bound, *({"kind": kind} for kind in order))

    assert [kind for kind, _ in fakes.asked] == ["time_difference"]
    assert bound.needs_month


async def test_the_time_difference_with_no_month_is_todays(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(when=None)
    await ask(server(fakes, client), bound, {"kind": "time_difference"})

    assert fakes.asked == [("time_difference", TravelTime(2026, 12, TODAY, None, dates_set=True))]
    assert not bound.needs_month


async def test_a_dated_card_answers_the_month_that_was_needed(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(when=None, question="And in May?")
    bound.needs_month = bound.needs_town = True
    await ask(server(fakes, client), bound, {"kind": "climate_chart", "month": 5})

    assert (bound.needs_month, bound.needs_town) == (False, False)


async def test_a_source_with_no_card_is_noted_as_missing(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding()
    (answer,) = await ask(server(fakes, client), bound, {"kind": "sea_conditions"})

    assert answer == {"status": "not_available"}
    assert bound.asked == [("sea_conditions", False)]
    assert bound.missing == ["sea_conditions"]
