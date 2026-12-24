"""`daylight`: sunrise, sunset and day length for one day."""

from datetime import date, time
from typing import Literal, Self

from pydantic import Field, model_validator

from app.contract.place import PlaceWidget


class Daylight(PlaceWidget):
    kind: Literal["daylight"]
    place: str
    day: date | None = None
    dates_set: bool  # False: the day is the middle of the month
    # "always_up" and "always_down": the sun does not rise or set that day, so there are no times.
    sun: Literal["rises", "always_up", "always_down"] = "rises"
    sunrise: time | None = None
    sunset: time | None = None
    # With `sun` "rises", the only one of the two that happens on this day. "sunrise": the sun
    # rises and does not set after that before the day ends. "sunset": the sun is already up when
    # the day starts, then sets, and does not rise. None: both happen, so a missing time is one
    # Layover does not know.
    only: Literal["sunrise", "sunset"] | None = None
    day_length_minutes: int | None = Field(default=None, ge=0, le=1440)
    measured_at: str | None = None  # the point the times are for, when it is not `place`

    @model_validator(mode="after")
    def _no_times_without_a_sunrise(self) -> Self:
        times = (self.sunrise, self.sunset, self.day_length_minutes)
        if self.sun != "rises" and any(value is not None for value in times):
            raise ValueError("when the sun stays up or down there are no times or day length")
        return self

    @model_validator(mode="after")
    def _only_one_of_the_two(self) -> Self:
        if self.only is None:
            return self
        there, other = (
            (self.sunrise, self.sunset) if self.only == "sunrise" else (self.sunset, self.sunrise)
        )
        if self.sun != "rises" or there is None:
            raise ValueError("`only` names a time the card has, on a day the sun rises")
        if other is not None or self.day_length_minutes is not None:
            raise ValueError("with `only`, the other time and the day length have no value")
        return self

    @model_validator(mode="after")
    def _middle_of_the_month(self) -> Self:
        # The card says "the middle of the month" as fact, so with no dates the day is the 15th.
        if not self.dates_set and self.day is not None and self.day.day != 15:
            raise ValueError("with dates_set false the day is the 15th, the middle of the month")
        return self
