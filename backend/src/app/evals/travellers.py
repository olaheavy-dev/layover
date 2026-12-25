"""Scripted travellers: one JSON file per evaluation trip (format in evals/travellers/README.md)."""

from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.contract.intent import Intent

# What the traveller types to confirm the brief: it reaches `is_confirmation` (tested code).
CONFIRM_TEXT = "Yes"

# The brief's fields (the keys of `BriefSummary`), in the order the brief agent asks for them.
BRIEF_FIELDS: tuple[str, ...] = ("origin", "when", "nights", "adults", "children", "budget", "feel")


class ScriptedTraveller(BaseModel):
    """Answers the brief questions, picks a place, and approves or rejects the booking."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    description: str = ""
    # What the traveller types, one message per turn, in order. The first starts the trip.
    messages: list[Annotated[str, Field(min_length=1)]] = Field(default_factory=list)
    # Brief field -> the traveller's answer, sent when Layover asks for that field.
    answers: dict[str, str] = Field(default_factory=dict)
    # The intent a message should get (INTENT-01). The case's expected outcome, never typed.
    expect: Intent | None = None
    # The place a search should name (INTENT-05, -09, -10: `query.place.name`), or the trip's place
    # at the end (INTENT-07, PLACE-03, PLACE-04), as the place list spells it.
    expect_place: str | None = Field(default=None, min_length=1)
    # Words a quoted guide passage must hold (GUIDE-01), as the stored guide has them.
    expect_quote: str | None = Field(default=None, min_length=1)
    confirm: bool = False  # send CONFIRM_TEXT ("Yes") when Layover shows the brief to confirm
    place_to_pick: str | None = Field(default=None, min_length=1)
    approve: bool = False

    @model_validator(mode="after")
    def _has_something_to_send(self) -> Self:
        if not self.messages and not self.answers:
            raise ValueError("a script needs messages or answers")
        return self

    @field_validator("answers")
    @classmethod
    def _keys_are_brief_fields(cls, answers: dict[str, str]) -> dict[str, str]:
        unknown = sorted(set(answers) - set(BRIEF_FIELDS))
        if unknown:
            raise ValueError(f"not brief fields: {', '.join(unknown)}")
        return answers


def load_traveller(path: Path) -> ScriptedTraveller:
    try:
        return ScriptedTraveller.model_validate_json(path.read_bytes())
    except ValidationError as error:
        raise ValueError(f"{path.name}: {error}") from error
