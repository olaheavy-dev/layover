"""The trip: every section of one planned holiday, each optional until it is planned."""

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.contract.widgets import (
    BookingApproval,
    BriefSummary,
    ComparisonTable,
    HotelList,
    ItineraryDay,
    Widget,
)


class ShareSettings(BaseModel):
    """What a shared link shows. Budget and travellers are hidden unless the owner opts in."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    as_of: AwareDatetime | None = None
    include_budget_and_travellers: bool = False


class Pin(BaseModel):
    """A side answer pinned to the trip's place. It points at a stored widget (the message's
    position and the widget's index in it) and never copies it, so the card keeps its own source
    label and age. `kind` is the widget's kind when it was pinned."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    message_seq: int = Field(ge=1)
    widget_index: int = Field(ge=0)
    kind: str
    pinned_at: AwareDatetime
    # The trip's place when the card was pinned; null when the trip had none.
    place_id: str | None = None
    place_name: str | None = None


class Trip(BaseModel):
    """One trip. An empty trip has only its identity and share settings."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_id: str
    is_sample: bool
    name: str
    brief: BriefSummary | None = None
    comparison: ComparisonTable | None = None
    chosen_place: str | None = None
    place_widgets: list[Widget] = []  # the facts about the chosen place
    stay: HotelList | None = None
    days: list[ItineraryDay] = []
    booking: BookingApproval | None = None
    pinned: list[Pin] = []  # "Added from the chat": pointers to stored widgets
    share: ShareSettings
