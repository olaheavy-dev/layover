"""`money`: an exchange rate, and optionally a conversion of an amount."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.contract.common import MoneyValue, SourceLabel, WidgetBase
from app.contract.widgets._parts import Part

Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Conversion(Part):
    amount: MoneyValue
    converted: MoneyValue


class Money(WidgetBase):
    kind: Literal["money"]
    from_currency: Currency = "GBP"
    to_currency: Currency | None = None
    rate: Decimal | None = Field(default=None, gt=0)
    rate_date: date | None = None
    conversion: Conversion | None = None
    # "Portugal uses the euro": the country, the currency's English name and where Layover learned
    # it (the Wikidata lookup, `app.sources.currency`). The name never travels without its label.
    country: Annotated[str, Field(min_length=1, pattern=r"\S")] | None = None
    currency_name: Annotated[str, Field(min_length=1, pattern=r"\S")] | None = None
    currency_source: SourceLabel | None = None
    # Who publishes the rate ("European Central Bank"), set by the rate's adapter; a field, not text
    # parsed from the source label's name. Null when the adapter does not name one.
    rate_publisher: Annotated[str, Field(min_length=1, pattern=r"\S")] | None = None

    @model_validator(mode="after")
    def _currency_line_is_sourced(self) -> Self:
        if self.currency_name is not None and self.currency_source is None:
            raise ValueError("currency_name needs currency_source (decision 0011 rules 1 and 2)")
        if self.currency_name is None and self.currency_source is not None:
            raise ValueError("currency_source without a currency_name says nothing")
        if self.currency_name is not None and self.country is None:
            raise ValueError("currency_name needs the country it is used in")
        # Only a Live or Cached label stands behind a stated fact: Web search belongs to
        # web_results only (0017), and Unavailable or Fallback vouch for nothing (Codex on #268).
        if self.currency_source is not None and self.currency_source.status not in ("live", "cached"):
            raise ValueError("currency_source must be a live or cached label (decision 0011 rule 2)")
        return self
