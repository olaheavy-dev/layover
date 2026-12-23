"""`sea_conditions`: typical sea temperature."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.contract.place import PlaceWidget


class SeaConditions(PlaceWidget):
    kind: Literal["sea_conditions"]
    place: str
    month: int | None = Field(default=None, ge=1, le=12)
    sea_temp_c: float | None = None
    averages_period: str | None = None  # the months the average covers, never a climate average
    # How far the sea reading is from the point used, only when it is over 15 km: the card then
    # says so. The backend decides, so the website holds no threshold.
    distance_km: int | None = Field(default=None, ge=15)
    measured_at: str | None = None  # the point the figure is for, when it is not `place`

    @model_validator(mode="after")
    def _temperature_names_its_period(self) -> Self:
        if self.sea_temp_c is not None and not self.averages_period:
            raise ValueError("a sea temperature needs averages_period")
        return self
