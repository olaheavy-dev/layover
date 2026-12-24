""" "£500 is" in the research agent's tool is worked out by code, never by the model (spec 6c;
decision 0011, rule 3). The sources are the fakes of `test_asking`; every figure is worked by
hand."""

from __future__ import annotations

import httpx
import pytest

from app.contract.common import MoneyValue
from app.contract.widgets.money import Money
from app.facts.asking import PlaceBinding
from tests.facts.test_asking import Fakes, ask, binding, client, fakes, server

__all__ = ["client", "fakes"]  # fixtures

pytestmark = pytest.mark.anyio

ASKED = "How much is £500?"


async def test_an_amount_in_pounds_is_converted_by_code(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    """Working: 500 pounds at 1.1712 euros to the pound is 585.60 euros: 58560 cents.
    Source: the fake card's rate."""
    bound = binding(question=ASKED)
    (answer,) = await ask(server(fakes, client), bound, {"kind": "money", "amount": "£500"})

    [card] = bound.cards.values()
    assert isinstance(card, Money)
    assert card.conversion is not None
    assert card.conversion.amount == MoneyValue(amount_minor=50000, currency="GBP")
    assert card.conversion.converted == MoneyValue(amount_minor=58560, currency="EUR")
    assert answer["card"]["conversion"]["converted"]["amount_minor"] == 58560


@pytest.mark.parametrize("amount", ["500 euros", "a lot", "£" + "9" * 40])
async def test_an_amount_code_cannot_read_leaves_the_card_as_it_is(
    fakes: Fakes, client: httpx.AsyncClient, amount: str
) -> None:
    """Working: the card's own conversion is 100 pounds, 10000 pence.
    Source: the fake card."""
    bound = binding(question=ASKED)
    (answer,) = await ask(server(fakes, client), bound, {"kind": "money", "amount": amount})

    card = bound.cards[("money", "")]
    assert isinstance(card, Money)
    assert card.conversion is not None
    assert card.conversion.amount.amount_minor == 10000
    assert answer["amount"] == "not_converted"


async def test_a_sum_the_model_worked_out_is_not_converted(
    fakes: Fakes, client: httpx.AsyncClient
) -> None:
    """Working: 7 days at £50 is £350, which the question never writes, so the card keeps its
    own 100 pounds, 10000 pence.
    Source: the fake card."""
    bound = binding(question="£50 a day for 7 days, what is that there?")
    (answer,) = await ask(server(fakes, client), bound, {"kind": "money", "amount": "£350"})

    card = bound.cards[("money", "")]
    assert isinstance(card, Money)
    assert card.conversion is not None
    assert card.conversion.amount.amount_minor == 10000
    assert answer["amount"] == "not_converted"


@pytest.mark.parametrize(
    "question", ["How much is 500 pounds?", "Is £500.00 much?", "I have 500 quid"]
)
async def test_a_sum_written_another_way_is_converted(
    fakes: Fakes, client: httpx.AsyncClient, question: str
) -> None:
    """Working: 500 pounds is 50000 pence, and 500 x 1.1712 = 585.60 euros, 58560 cents.
    Source: the fake card's rate."""
    bound = binding(question=question)
    await ask(server(fakes, client), bound, {"kind": "money", "amount": "£500"})

    [card] = bound.cards.values()
    assert isinstance(card, Money)
    assert card.conversion is not None
    assert card.conversion.converted.amount_minor == 58560


@pytest.mark.parametrize(
    ("question", "written", "pence", "cents"),
    [
        ("I have £500, what is that in euros?", "£500", 50000, 58560),
        ("£1,500, please", "£1,500", 150000, 175680),
        ("What would I get for £500.", "£500", 50000, 58560),
        ("We have £1,500.50, roughly", "£1,500.50", 150050, 175739),
        ("Our spending money (£500) in euros", "£500", 50000, 58560),
    ],
)
async def test_punctuation_after_a_sum_is_not_part_of_it(
    fakes: Fakes, client: httpx.AsyncClient, question: str, written: str, pence: int, cents: int
) -> None:
    """Working: pounds x 1.1712, half up: 500 is 585.60, 1500 is 1756.80 and 1500.50 is
    1757.3856, so 1757.39.
    Source: the fake card's rate."""
    bound = binding(question=question)
    await ask(server(fakes, client), bound, {"kind": "money", "amount": written})

    [card] = bound.cards.values()
    assert isinstance(card, Money)
    assert card.conversion is not None
    assert card.conversion.amount.amount_minor == pence
    assert card.conversion.converted.amount_minor == cents


def converted(bound: PlaceBinding) -> list[int]:
    return [
        card.conversion.converted.amount_minor
        for card in bound.cards.values()
        if isinstance(card, Money) and card.conversion is not None
    ]


async def test_two_sums_keep_a_card_each(fakes: Fakes, client: httpx.AsyncClient) -> None:
    """Working: 500 x 1.1712 = 585.60 and 600 x 1.1712 = 702.72 euros.
    Source: the fake card's rate."""
    bound = binding(question="What is £500 to £600 there?")
    await ask(
        server(fakes, client),
        bound,
        {"kind": "money", "amount": "£500"},
        {"kind": "money", "amount": "£600"},
    )

    assert converted(bound) == [58560, 70272]


@pytest.mark.parametrize("amounts", [(None, "£500"), ("£500", None)])
async def test_a_bare_rate_never_sits_beside_a_converted_one(
    fakes: Fakes, client: httpx.AsyncClient, amounts: tuple[str | None, str | None]
) -> None:
    """Working: one card, 500 x 1.1712 = 585.60 euros.
    Source: the fake card's rate."""
    bound = binding(question=ASKED)
    calls = [{"kind": "money"} | ({"amount": a} if a else {}) for a in amounts]
    await ask(server(fakes, client), bound, *calls)

    assert len(bound.cards) == 1
    assert converted(bound) == [58560]
