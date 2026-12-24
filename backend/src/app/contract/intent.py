"""The intent result the supervisor returns, and the departure the brief holds.

`Departure` is one airport (`MAN`) or a group of a city's airports, so "from" a city
can search all of them. Codes are IATA, three capital letters.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Intent = Literal[
    "plan_trip",
    "destination_facts",
    "itinerary",
    "fares_and_transport",
    "unsupported_travel",
    "not_travel",
]

IataCode = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class IntentResult(BaseModel):
    """What the traveller asked for. When the classifier is unsure it names no intent and asks.

    `clarifying_question` is the model's own and is never shown: Layover writes the question
    the traveller sees (app/agents/clarify.py)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    intent: Intent | None
    confident: bool
    clarifying_question: str | None = None

    @model_validator(mode="after")
    def _unsure_asks_a_question(self) -> Self:
        if self.confident:
            if self.intent is None:
                raise ValueError("a confident result must name an intent")
            return self
        if self.intent is not None:
            raise ValueError("an unsure result names no intent: it would be a guess")
        if not self.clarifying_question or not self.clarifying_question.strip():
            raise ValueError("an unsure result needs a clarifying question")
        return self


class Departure(BaseModel):
    """Where the traveller flies from: one airport, or every airport of a city."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["airport", "city_group"]
    codes: Annotated[list[IataCode], Field(min_length=1)]
    label: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _code_count_fits_the_kind(self) -> Self:
        if self.kind == "airport" and len(self.codes) != 1:
            raise ValueError("an airport departure has exactly one code")
        if self.kind == "city_group" and len(self.codes) < 2:
            raise ValueError("a city group has two or more codes")
        return self
