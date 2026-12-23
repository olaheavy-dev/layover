import type { components } from "@/lib/api/schema";

import { FactRow, RowSources, UnavailableFigure } from "./FactRow";
import { currencySymbol, formatMoney, shortDate } from "./format";
import { NotKnown, NotKnownValue } from "./NotKnown";
import { ErrorNote, frameState } from "./PlaceParts";
import { SourceLabel } from "./SourceLabel";
import { WidgetFrame } from "./WidgetFrame";

// Frankfurter's other rates are its own calculation, which must not read as official (spec 6b).
const AVERAGE_LINE = "Worked out by Frankfurter, not an official rate";

// The approved edge-states board's line (docs/design/boards/screens/edge-gbp.html).
const POUNDS_LINE = "This place uses pounds sterling, so there is no exchange rate to show.";

type MoneyWidget = components["schemas"]["Money"];

// The exchange rate with its date, and a conversion only when the contract carries one. The
// frontend does no conversion: every figure is the contract's (decision 0011 rule 3).
// The figures the card and the row both show, as the contract gives them.
function figuresOf(widget: MoneyWidget) {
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
  // The Bank publishes euro rates only, so a pound rate is worked out from them and says so
  // (register, 22 Dec 2026).
  const rateWords =
    widget.rate_kind === "official" && widget.rate_publisher
      ? `Worked out from ${widget.rate_publisher} rates`
      : widget.rate_publisher
        ? `${widget.rate_publisher} rate`
        : "Rate";
  return { poundsOnly, rate, date, rateWords, amount, converted };
}

export function Money({
  widget,
  variant = "card",
}: {
  widget: MoneyWidget;
  variant?: "card" | "row";
}) {
  if (variant === "row") return <MoneyRow widget={widget} />;
  const { poundsOnly, rate, date, rateWords, amount, converted } = figuresOf(widget);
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
      // The board's line (edge-gbp): nothing to convert, so no rate and no Not known. The fact is
      // said once: its Wikidata label is in the frame's footer, which the contract guarantees
      // (currency_source is one of sources). Owner, 11 Dec 2026: "One line, with its source".
      <p className="text-sm">{POUNDS_LINE}</p>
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
            {rateWords} for {date}
          </p>
        ) : null}
        {widget.rate_kind === "average" ? (
          <p className="text-text-secondary text-sm">{AVERAGE_LINE}</p>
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

// The same exchange rate as one row: the rate as the figure, the dated publisher and the amount
// the contract converted under it, and the full card behind "Show details". Nothing is converted
// here (decision 0011 rule 3).
function MoneyRow({ widget }: { widget: MoneyWidget }) {
  const { poundsOnly, rate, date, rateWords, amount, converted } = figuresOf(widget);
  const source = <RowSources labels={widget.sources} />;
  const more = <Money widget={widget} />;
  const currencyLine =
    widget.country && widget.currency_name && widget.currency_source ? (
      <span className="flex flex-col gap-0.5">
        <span>
          {widget.country} uses the {widget.currency_name}
        </span>
        <SourceLabel label={widget.currency_source} touch />
      </span>
    ) : null;
  if (widget.state === "loading") {
    return (
      <FactRow
        label="Money"
        loading
        figure={null}
        source={null}
        placeholder={{
          // The shape of a live rate: the converted amount, then whose rate it is.
          detail: [
            "£500 is about €575",
            "Worked out by Layover's code, not by the model.",
            "Worked out from European Central Bank rates for 18 Nov 2026",
            {
              group: ["Portugal uses the euro", { source: ["Cached", "Wikidata", "link"] }],
            },
          ],
          figure: "£1 = €1.15",
          sources: [["Live", "Frankfurter"]],
        }}
      />
    );
  }
  if (widget.state === "error") {
    return (
      <FactRow
        label="Money"
        detail="Layover could not check the exchange rate just now. No rate is shown."
        figure={<UnavailableFigure />}
        source={source}
        more={more}
      />
    );
  }
  if (widget.state === "filled" && poundsOnly) {
    return (
      <FactRow
        label="Money"
        detail={POUNDS_LINE}
        figure={<span className="font-sans text-sm font-medium">No rate needed</span>}
        source={source}
        more={more}
      />
    );
  }
  if (widget.state === "filled" && rate) {
    return (
      <FactRow
        label="Money"
        detail={
          <span className="flex flex-col gap-0.5">
            {amount && converted ? (
              <>
                <span>
                  {amount} is about {converted}
                </span>
                <span>Worked out by Layover&apos;s code, not by the model.</span>
              </>
            ) : widget.conversion ? (
              <NotKnownValue label="The converted amount" />
            ) : null}
            {date ? (
              <span>
                {rateWords} for {date}
              </span>
            ) : null}
            {widget.rate_kind === "average" ? <span>{AVERAGE_LINE}</span> : null}
            {currencyLine}
          </span>
        }
        figure={rate}
        source={source}
        more={more}
      />
    );
  }
  return (
    <FactRow
      label="Money"
      detail={
        <span className="flex flex-col gap-0.5">
          <span>{widget.missing ?? "the exchange rate"}</span>
          {currencyLine}
        </span>
      }
      figure={null}
      source={source}
      more={more}
    />
  );
}
