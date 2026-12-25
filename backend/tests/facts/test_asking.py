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
from app.facts import FactContext, FactSource, month_params, no_params, registry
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


def on(day: date) -> TravelTime:
    return TravelTime(day.year, day.month, day, None, dates_set=True)


@pytest.mark.parametrize(
    ("question", "asked", "got"),
    [
        # The year is beside the month.
        ("Public holidays in May or October 2028?", 10, month(2028, 10)),
        ("Public holidays in May 2028 or October 2029?", 5, month(2028, 5)),
        ("Public holidays in May 2028 or October 2029?", 10, month(2029, 10)),
        ("What are the holidays in October in 2028?", 10, month(2028, 10)),
        ("What are the holidays in October in 2028?", None, month(2028, 10)),
        ("Holidays in Oct '28?", 10, month(2028, 10)),
        ("Holidays in October, 2028?", 10, month(2028, 10)),
        ("Holidays in October next year?", 10, month(2027, 10)),
        ("Public holidays on 12 May or 3 October 2028?", 10, on(date(2028, 10, 3))),
        ("We may fly in March 2028 or May 2029. Which holidays?", 5, month(2029, 5)),
        ("We may fly on 3 April or 9 May 2028. Which holidays?", 5, on(date(2028, 5, 9))),
        ("Public holidays in May 2025 or May 2028?", 5, month(2028, 5)),
        (f"{'We are a family of four. ' * 9}Holidays in October 2028?", 10, month(2028, 10)),
        # No year at all: the next such month.
        ("Holidays in May or October?", 10, month(2027, 10)),
        ("Holidays on 12 May or 3 October?", 10, on(date(2027, 10, 3))),
        # Numbers and years that are not the year of a trip.
        ("Is it a holiday in May, and warm at 2000 metres?", 5, month(2027, 5)),
        ("Holidays in May, and is it warm at 2000m?", 5, month(2027, 5)),
        ("I have 2000 yen. Holidays in May?", 5, month(2027, 5)),
        ("Holidays in October with our 3 year old and £2000?", 10, month(2027, 10)),
        ("Holidays in October, and is €2050 enough?", 10, month(2027, 10)),
    ],
)
async def test_a_month_has_the_year_written_beside_it(
    fakes: Fakes, client: httpx.AsyncClient, question: str, asked: int | None, got: TravelTime
) -> None:
    """Working: today is 22 December 2026; each year is the one the question says beside the
    month, else the next one to come.
    Source: the owner's rule of 24 December 2026 (register)."""
    bound = binding(when=None, question=question)
    await ask(server(fakes, client), bound, {"kind": "public_holidays", "month": asked})

    assert fakes.asked == [("public_holidays", got)]
    assert not bound.needs_year


@pytest.mark.parametrize(
    ("question", "asked"),
    [
        ("Public holidays in May or October 2028?", 5),
        ("Public holidays in May 2028 or October?", 10),
        ("Public holidays in April 2028 or May?", 5),
        ("Public holidays in April 2028, or May?", 5),
        ("Public holidays in April 2028 vs May?", 5),
        ("In 2028, which holidays are there in May and October?", 10),
        ("We're going in 2028. Holidays in May or October?", 5),
        ("We're going in 2028. Which holidays are there?", None),
        ("Holidays between October 2027 and May?", 5),
        ("Holidays between October and May 2028?", 10),
        ("Holidays between October and May 2028?", None),
        ("What are the holidays in June? My passport expires in March 2028", 6),
        ("My passport expires in March 2028, June holidays?", 6),
        ("Holidays in October or May next year?", 10),
        ("I went in May 2026, what about holidays in October?", 10),
        ("Holidays in May or October the year after next?", 10),
    ],
)
async def test_a_year_that_is_not_beside_the_month_is_asked_for(
    fakes: Fakes, client: httpx.AsyncClient, question: str, asked: int | None
) -> None:
    """Never a guess, and never the trip's own month instead (May 2027 here)."""
    bound = binding(question=question)
    (answer,) = await ask(server(fakes, client), bound, {"kind": "public_holidays", "month": asked})

    assert answer == {"status": "needs_month"}
    assert fakes.asked == []
    assert bound.needs_year


@pytest.mark.parametrize(
    ("question", "asked", "passed"),
    [
        ("Holidays in May 2019?", 5, True),
        ("Holidays in May or October 2025?", 10, True),
        ("Holidays on 12 May 2026?", 5, True),
        # Today is 22 December 2026: a day of this month that has passed is past too.
        ("Is 3 December 2026 a holiday?", 12, True),
        ("Holidays in May last year?", 5, True),
        ("Holidays last year in May?", 5, True),
        ("Holidays in December last year?", 12, True),
        # A mention with no year of its own: which year is meant is still the question.
        ("We went in May 2019. Are there holidays in May?", 5, False),
    ],
)
async def test_only_a_question_that_gives_just_a_past_month_has_passed(
    fakes: Fakes, client: httpx.AsyncClient, question: str, asked: int, passed: bool
) -> None:
    bound = binding(when=None, question=question)
    (answer,) = await ask(server(fakes, client), bound, {"kind": "public_holidays", "month": asked})

    assert answer == {"status": "needs_month"}
    assert fakes.asked == []
    assert (bound.month_passed, bound.needs_year) == (passed, not passed)


async def test_a_call_with_no_month_does_not_leave_a_past_month_beside_a_good_one(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    question = "We went in May 2019. Holidays in October 2027?"
    bound = binding(when=None, question=question)
    calls: list[dict[str, Any]] = [
        {"kind": "public_holidays"},
        {"kind": "public_holidays", "month": 10},
    ]
    await ask(server(fakes, client), bound, *calls)

    assert list(bound.cards) == [("public_holidays", "2027-10")]
    assert not bound.month_passed


MAY_2028 = month(2028, 5)
LATE_MAY_2028 = TravelTime(2028, 5, date(2028, 5, 28), date(2028, 6, 3), dates_set=True)
NEW_YEAR_2028 = TravelTime(2028, 12, date(2028, 12, 28), date(2029, 1, 3), dates_set=True)


@pytest.mark.parametrize(
    ("trip", "question", "asked", "got"),
    [
        (MAY_2028, "Public holidays in May?", 5, MAY_2028),
        (MAY_2028, "Public holidays in May?", None, MAY_2028),
        (MAY_2028, "Is 3 May a holiday?", 5, on(date(2028, 5, 3))),
        (
            MAY_2028,
            "Holidays from 12 to 17 May?",
            5,
            TravelTime(2028, 5, date(2028, 5, 12), date(2028, 5, 17), dates_set=True),
        ),
        (MAY_2028, "Holidays in May or October?", 5, MAY_2028),
        # Another month is still the next one, and a year in the question still wins.
        (MAY_2028, "Holidays in May or October?", 10, month(2027, 10)),
        (MAY_2028, "Holidays in May 2027?", 5, month(2027, 5)),
        # "This" and "next" say which one, whatever the trip's year is.
        (month(2027, 12), "Public holidays this December?", 12, month(2026, 12)),
        (MAY_2028, "Public holidays next May?", 5, month(2027, 5)),
        (month(2026, 12), "Public holidays next December?", 12, month(2027, 12)),
        # The trip's own days are kept, and each month the stay runs into has the stay's year.
        (LATE_MAY_2028, "Holidays in May?", 5, LATE_MAY_2028),
        (LATE_MAY_2028, "Holidays in June?", 6, month(2028, 6)),
        (NEW_YEAR_2028, "Holidays in January?", 1, month(2029, 1)),
    ],
)
async def test_the_trips_own_month_has_the_trips_year(
    fakes: Fakes,
    client: httpx.AsyncClient,
    trip: TravelTime,
    question: str,
    asked: int | None,
    got: TravelTime,
) -> None:
    """Working: today is 22 December 2026, so the next May is in 2027 and the trip's in 2028.
    Source: the owner's rule of 24 December 2026 (register)."""
    bound = binding(when=trip, question=question)
    await ask(server(fakes, client), bound, {"kind": "public_holidays", "month": asked})

    assert fakes.asked == [("public_holidays", got)]


async def test_a_past_year_leaves_the_trips_month_for_the_time_difference(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    question = "We went in May 2019. What's the time difference in Lisbon?"
    bound = binding(when=month(2027, 10), question=question)
    await ask(server(fakes, client), bound, {"kind": "time_difference"})

    assert fakes.asked == [("time_difference", month(2027, 10))]


async def test_a_month_with_its_year_is_shown_and_the_other_is_still_asked_for(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(when=None, question="Public holidays in May or October 2028?")
    calls = [{"kind": "public_holidays", "month": number} for number in (5, 10)]
    await ask(server(fakes, client), bound, *calls)

    assert list(bound.cards) == [("public_holidays", "2028-10")]
    assert bound.needs_year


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

    assert fakes.asked == [("time_difference", on(TODAY))]
    assert not bound.needs_year


async def test_the_time_difference_in_a_past_month_is_not_answered_with_todays(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    bound = binding(when=None, question="What was the time difference in May 2025?")
    (answer,) = await ask(server(fakes, client), bound, {"kind": "time_difference", "month": 5})

    assert answer == {"status": "needs_month"}
    assert fakes.asked == []
    assert bound.month_passed
    assert not bound.needs_year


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


async def test_travel_advice_is_not_fetched_for_the_model_though_it_has_a_source(
    client: httpx.AsyncClient,
) -> None:
    """The trip panel reads it; a question about entry or safety is answered by code."""
    access = FactAccess(
        sources=lambda: registry.SOURCES,
        client=lambda: client,
        cache=lambda: None,  # type: ignore[arg-type,return-value]  # nothing is read
    )

    (answer,) = await ask(build_server(no_search, facts=access), binding(), {"kind": "advice_card"})

    assert answer == {"status": "not_available"}
