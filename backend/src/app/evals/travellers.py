"""Scripted travellers: one JSON file per evaluation trip (format in evals/travellers/README.md)."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

# The brief's fields (the keys of `BriefSummary`), in the order the brief agent asks for them.
BRIEF_FIELDS: tuple[str, ...] = ("origin", "when", "nights", "adults", "children", "budget", "feel")


class ScriptedTraveller(BaseModel):
    """Answers the brief questions, picks a place, and approves or rejects the booking."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    description: str = ""
    answers: dict[str, str] = Field(min_length=1)  # brief field -> the traveller's answer
    place_to_pick: str = Field(min_length=1)
    approve: bool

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
