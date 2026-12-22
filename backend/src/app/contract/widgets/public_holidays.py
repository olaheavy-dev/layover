"""`public_holidays`: national holidays in the trip month."""

from datetime import date
from typing import Literal, Self

from pydantic import Field, model_validator

from app.contract.place import PlaceWidget
from app.contract.widgets._parts import Part


class Holiday(Part):
    day: date
    name: str


class PublicHolidays(PlaceWidget):
    kind: Literal["public_holidays"]
    place: str
    country: str | None = None
    year: int | None = Field(default=None, ge=1900, le=2200)
    month: int | None = Field(default=None, ge=1, le=12)
    # Set only when the dates touch a later month than `year` and `month`.
    end_year: int | None = Field(default=None, ge=1900, le=2200)
    end_month: int | None = Field(default=None, ge=1, le=12)
    holidays: list[Holiday] = Field(default_factory=list)
    # National holidays only: local or regional ones may be missing, and the card says so.
    national_only: Literal[True] = True
    # The library lists subdivisions (for example the four nations of GB), so an empty month does
    # not mean no holiday anywhere in the country: the card says regional ones may still apply.
    has_regions: bool = False

    @model_validator(mode="after")
    def _a_later_end(self) -> Self:
        if self.end_year is None and self.end_month is None:
            return self
        if self.end_year is None or self.end_month is None:
            raise ValueError("end_year and end_month come together")
        if self.year is None or self.month is None:
            raise ValueError("an end month needs a start year and month")
        if (self.end_year, self.end_month) <= (self.year, self.month):
            raise ValueError("the end month is later than the start month")
        return self
