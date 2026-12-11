import type { components } from "@/lib/api/schema";

import { currencySymbol, formatMoney, shortDate } from "./format";
import { NotKnown } from "./NotKnown";
import { ErrorNote, frameState } from "./PlaceParts";
import { SourceLabel } from "./SourceLabel";
import { WidgetFrame } from "./WidgetFrame";

// The approved edge-states board's line (docs/design/boards/screens/edge-gbp.html).
const POUNDS_LINE = "This place uses pounds sterling, so there is no exchange rate to show.";

type MoneyWidget = components["schemas"]["Money"];

// The exchange rate with its date, and a conversion only when the contract carries one. The
// frontend does no conversion: every figure is the contract's (decision 0011 rule 3).
export function Money({ widget }: { widget: MoneyWidget }) {
  // A place that uses pounds has no rate: none is ever built, whatever a stored trip carries.
  const poundsOnly = widget.to_currency === "GBP";
  const rate =
    !poundsOnly && widget.rate && widget.to_currency
      ? `${currencySymbol(widget.from_currency)}1 = ${currencySymbol(widget.to_currency)}${widget.rate}`
      : null;
  const date = !poundsOnly && widget.rate_date ? shortDate(widget.rate_date) : null;
  const amount = !poundsOnly && widget.conversion ? formatMoney(widget.conversion.amount) : null;
  const converted =
    !poundsOnly && widget.conversion ? formatMoney(widget.conversion.converted) : null;
  // "Portugal uses the euro", only with the country, the name and its source label together.
  const currencyLine =
    widget.country && widget.currency_name && widget.currency_source ? (
      <p className="text-text-secondary flex flex-col gap-0.5 text-sm">
        <span>
          {widget.country} uses the {widget.currency_name}
        </span>
        <SourceLabel label={widget.currency_source} />
      </p>
    ) : null;
  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = (
      <ErrorNote message="Layover could not check the exchange rate just now. No rate is shown." />
    );
  } else if (widget.state === "filled") {
    body = poundsOnly ? (
      // The board's line (edge-gbp): nothing to convert, so no rate and no Not known.
      <div className="flex flex-col gap-2">
        <p className="text-sm">{POUNDS_LINE}</p>
        {/* The frame's footer already shows the same Wikidata label, so it is not drawn twice. */}
        {widget.country && widget.currency_name ? (
          <p className="text-text-secondary text-sm">
            {widget.country} uses the {widget.currency_name}
          </p>
        ) : null}
      </div>
    ) : !rate ? (
      <div className="flex flex-col gap-2">
        <NotKnown missing={widget.missing ?? "the exchange rate"} />
        {currencyLine}
      </div>
    ) : (
      <div className="flex flex-col gap-2">
        {amount && converted ? (
          <>
            <p className="font-display flex flex-col text-3xl font-semibold">
              {amount}
              <span className="text-text-secondary font-sans text-sm font-normal">
                is about {converted} at {rate}
              </span>
            </p>
            <p className="text-text-secondary text-sm">
              Worked out by Layover&apos;s code, not by the model.
            </p>
          </>
        ) : (
          <>
            <p className="font-display text-3xl font-semibold">{rate}</p>
            {widget.conversion ? <NotKnown missing="the converted amount" /> : null}
          </>
        )}
        {date ? (
          <p className="text-text-secondary text-sm">
            {widget.rate_publisher ? `${widget.rate_publisher} rate` : "Rate"} for {date}
          </p>
        ) : null}
        {currencyLine}
      </div>
    );
  } else if (widget.state === "not_known" && currencyLine) {
    // The frame's own not-known body has no room for the currency line, so this card draws both.
    body = (
      <div className="flex flex-col gap-2">
        <NotKnown missing={widget.missing ?? "the exchange rate"} />
        {currencyLine}
      </div>
    );
  }
  return (
    <WidgetFrame
      title="Money"
      state={frameState(widget.state === "not_known" && currencyLine ? "filled" : widget.state)}
      sources={widget.sources}
      missing={widget.missing}
    >
      {body}
    </WidgetFrame>
  );
}
