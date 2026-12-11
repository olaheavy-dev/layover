"""`daylight`: sunrise, sunset and day length for one day."""

from datetime import date, time
from typing import Literal, Self

from pydantic import Field, HttpUrl, model_validator

from app.contract.common import WidgetBase


class Daylight(WidgetBase):
    kind: Literal["daylight"]
    place: str
    day: date | None = None
    dates_set: bool  # False: the day is the middle of the month
    sunrise: time | None = None
    sunset: time | None = None
    day_length_minutes: int | None = Field(default=None, ge=0, le=1440)
    credit_url: HttpUrl | None = None  # visible link to sunrise-sunset.org

    @model_validator(mode="after")
    def _middle_of_the_month(self) -> Self:
        # The card says "the middle of the month" as fact, so with no dates the day is the 15th.
        if not self.dates_set and self.day is not None and self.day.day != 15:
            raise ValueError("with dates_set false the day is the 15th, the middle of the month")
        return self
