"""`money`: an exchange rate, and optionally a conversion of an amount."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.contract.common import MoneyValue, SourceLabel
from app.contract.place import PlaceWidget
from app.contract.widgets._parts import Part

Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Conversion(Part):
    amount: MoneyValue
    converted: MoneyValue


class Money(PlaceWidget):
    kind: Literal["money"]
    from_currency: Currency = "GBP"
    to_currency: Currency | None = None
    rate: Decimal | None = Field(default=None, gt=0)
    rate_date: date | None = None
    # "official": the European Central Bank's reference rate, or a par with sterling its government
    # states. "average": Frankfurter's own rate, and the card says it is not an official one.
    rate_kind: Literal["official", "average"] | None = None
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
        # web_results only (0017), and Unavailable or Fallback vouch for nothing (Codex, #268).
        source = self.currency_source
        if source is not None and source.status not in ("live", "cached"):
            raise ValueError("currency_source must be a live or cached label (0011 rule 2)")
        return self

    @model_validator(mode="after")
    def _pounds_have_no_rate(self) -> Self:
        # A place that uses pounds has nothing to convert to: no rate, no rate date, no conversion.
        # The card then says so, and can never show "£1 = £1" (decision 0011 rule 4, #64).
        no_rate = self.rate is None and self.rate_date is None and self.conversion is None
        if self.to_currency == "GBP":
            if not no_rate:
                raise ValueError("a place that uses pounds has no rate, rate date or conversion")
            if self.state == "not_known":
                raise ValueError("a place that uses pounds has no rate to be not known")
            if self.state == "filled":
                # The card states a fact (the place uses pounds), so it carries the sourced line,
                # and the footer shows that same source (the card draws it only once).
                source = self.currency_source
                if source is None or self.country is None or self.currency_name is None:
                    raise ValueError(
                        "a filled pounds card needs country, currency_name and currency_source"
                    )
                if source not in self.sources:
                    raise ValueError("a pounds card's currency_source must be one of its sources")
        elif (
            self.to_currency == self.from_currency
            and self.to_currency is not None
            and (self.rate is not None or self.conversion is not None)
        ):
            raise ValueError("a rate or conversion needs two currencies, not the same currency")
        return self

    @model_validator(mode="after")
    def _rate_says_its_kind(self) -> Self:
        if self.rate is not None and self.rate_kind is None:
            raise ValueError("a rate needs rate_kind: official or average")
        return self
