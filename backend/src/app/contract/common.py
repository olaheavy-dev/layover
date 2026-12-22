"""Source labels, the widget base and money values.

Every value that comes from outside Layover carries a source label (decision 0011, rule 2, with
the fifth label, Web search, added by decision 0017). Money is held as integer minor units, never
a float.
"""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, model_validator

# "web_search" (decision 0017) is used only by `web_results`: shown as "From a web search, not
# checked by Layover" with the retrieval date, never as Live or Cached.
# What a label's `data_date` is: "released" is the publisher's own date (an exchange rate's day, a
# release date); "downloaded" is the day Layover downloaded a data file (OurAirports, Wikidata).
# The default keeps every saved trip reading as before (#263).
DateKind = Literal["downloaded", "released"]
SourceStatus = Literal["live", "cached", "fallback", "unavailable", "web_search"]
WidgetState = Literal["loading", "filled", "empty", "error", "not_known"]

# Kinds whose content is the traveller's own or Layover's, so they need no source label.
NO_OUTSIDE_SOURCE: frozenset[str] = frozenset({"brief_summary", "not_known", "place_offer"})


class SourceLabel(BaseModel):
    """Where a value came from, and how fresh it is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: SourceStatus
    source: Annotated[str, Field(min_length=1)]
    source_url: HttpUrl | None = None
    captured_at: AwareDatetime | None = None
    data_date: date | None = None
    date_kind: DateKind = "released"

    @model_validator(mode="after")
    def _cached_needs_a_date(self) -> Self:
        if self.status == "cached" and self.captured_at is None and self.data_date is None:
            raise ValueError("a cached label needs captured_at or data_date")
        if self.status == "web_search" and self.captured_at is None:
            raise ValueError("a web_search label needs captured_at, the retrieval date")
        return self


class WidgetBase(BaseModel):
    """Fields every widget shares. Subclasses add their own `kind` and content."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    state: WidgetState
    sources: list[SourceLabel]
    missing: str | None = None

    @model_validator(mode="after")
    def _check_state(self) -> Self:
        if self.missing is not None and not self.missing.strip():
            raise ValueError("missing must say what is missing, never an empty string")
        if self.state == "not_known" and not self.missing:
            raise ValueError("a not_known widget needs a missing reason")
        kind = getattr(self, "kind", None)
        if kind != "web_results" and any(s.status == "web_search" for s in self.sources):
            raise ValueError("the web_search label is used only by web_results (decision 0017)")
        if self.state == "filled" and not self.sources and kind not in NO_OUTSIDE_SOURCE:
            raise ValueError("a filled widget needs at least one source")
        return self


class Part(BaseModel):
    """Base for the small models inside a widget: strict and immutable."""

    model_config = ConfigDict(extra="forbid", frozen=True)


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class GeoPoint(Part):
    """A position in WGS84 decimal degrees: `lat` north is positive, `lon` east is positive.

    Both numbers come together. A position we do not have is `null` for the whole point, never
    0, 0 (decision 0011, rule 4): that point is in the sea off West Africa, so no airport, place,
    stop or hotel has it. Rounding (4 places for places and airports, 5 for stops and hotels)
    is done once, by the refresh tools or adapters, not here.
    """

    lat: Latitude
    lon: Longitude

    @model_validator(mode="after")
    def _not_zero_zero(self) -> Self:
        if self.lat == 0 and self.lon == 0:
            raise ValueError("a position of 0, 0 is a missing value: send null instead")
        return self


class MoneyValue(BaseModel):
    """An amount in integer minor units (pence, cents) and a currency code."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    amount_minor: Annotated[int, Field(strict=True)]
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class MoneyEstimate(BaseModel):
    """A money figure: an estimate rounded for display, or an exact value shown as it is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    exact: MoneyValue
    shown: MoneyValue
    is_estimate: bool  # required: False only for an exact value, such as a cached fare

    @model_validator(mode="after")
    def _same_currency(self) -> Self:
        if self.exact.currency != self.shown.currency:
            raise ValueError("exact and shown must use the same currency")
        if not self.is_estimate and self.exact != self.shown:
            raise ValueError("a value that is not an estimate must show its exact amount")
        return self
