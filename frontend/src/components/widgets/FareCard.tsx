import { ArrowUpRight } from "lucide-react";

import type { components } from "@/lib/api/schema";

import { FactRow, RowSources, UnavailableFigure } from "./FactRow";
import { formatMoney } from "./format";
import { NotKnown } from "./NotKnown";
import { WidgetFrame } from "./WidgetFrame";
import { ErrorNote } from "./PlaceParts";
import { ActionLink } from "./WidgetParts";

type Fare = components["schemas"]["FareCard"];

const LINK_ICON = <ArrowUpRight className="size-4" aria-hidden="true" />;

// A cached return fare per person (the contract's `Fare`), its age and the Aviasales link.
// Error and Not known keep the link, so the traveller can still check the live price.
export function FareCard({ widget, variant = "card" }: { widget: Fare; variant?: "card" | "row" }) {
  if (variant === "row") return <FareRow widget={widget} />;
  const link = (text: string) => (
    <ActionLink href={widget.search_url} icon={LINK_ICON} paragraph>
      {text}
    </ActionLink>
  );

  let body: React.ReactNode = null;
  let state: "loading" | "filled" | "empty" = widget.state === "loading" ? "loading" : "filled";
  if (widget.state === "error") {
    body = (
      <ErrorNote message="Layover could not check fares for this route just now. No fare is shown.">
        {link("Search flights on Aviasales")}
      </ErrorNote>
    );
  } else if (
    widget.state === "not_known" ||
    (widget.state === "filled" && (!widget.fare || formatMoney(widget.fare.price) === null))
  ) {
    body = (
      <div className="flex flex-col gap-2">
        <NotKnown missing={widget.missing ?? `the fare to ${widget.destination}`} />
        {link("Check the live price on Aviasales")}
      </div>
    );
  } else if (widget.state === "empty") {
    state = "empty";
  } else if (widget.fare) {
    body = (
      <div className="flex flex-col gap-2">
        <p className="font-display flex flex-col text-3xl font-semibold">
          {formatMoney(widget.fare.price)}
          <span className="text-text-secondary font-sans text-sm font-normal">
            return, per person, from {widget.origin}
          </span>
        </p>
        <p className="text-text-secondary text-sm">A cached fare can have changed since.</p>
        {link("Check the live price on Aviasales")}
      </div>
    );
  }

  // The fare's own source label sits in the footer with the widget's sources.
  const sources = widget.sources.length > 0 || !widget.fare ? widget.sources : [widget.fare.source];
  return (
    <WidgetFrame title="Flights" state={state} sources={sources}>
      {body}
    </WidgetFrame>
  );
}

const ERROR_MESSAGE = "Layover could not check fares for this route just now. No fare is shown.";

// The same fare as one row of the trip panel: the figure and its labels, the link where there is no
// figure, and the full card behind "Show details".
function FareRow({ widget }: { widget: Fare }) {
  const link = (text: string) => (
    <ActionLink href={widget.search_url} icon={LINK_ICON} paragraph>
      {text}
    </ActionLink>
  );
  const price = widget.fare ? formatMoney(widget.fare.price) : null;
  const sources = widget.sources.length > 0 || !widget.fare ? widget.sources : [widget.fare.source];
  const more = <FareCard widget={widget} />;
  if (widget.state === "loading") {
    return (
      <FactRow
        label="Flights"
        loading
        figure={null}
        source={null}
        placeholder={{
          detail: ["return, per person, from Manchester (MAN)"],
          figure: "£96",
          sources: [
            ["Cached, 3 days old", "Travelpayouts"],
            ["Cached, downloaded 11 Dec 2026", "OurAirports"],
          ],
        }}
      />
    );
  }
  if (widget.state === "error") {
    return (
      <FactRow
        label="Flights"
        detail={ERROR_MESSAGE}
        figure={<UnavailableFigure />}
        source={<RowSources labels={sources} />}
        extra={link("Search flights on Aviasales")}
        more={more}
      />
    );
  }
  if (widget.state === "empty") {
    return (
      <FactRow
        label="Flights"
        detail="Nothing to show yet"
        figure={null}
        source={<RowSources labels={sources} />}
      />
    );
  }
  if (widget.state === "not_known" || price === null) {
    return (
      <FactRow
        label="Flights"
        detail={widget.missing ?? `the fare to ${widget.destination}`}
        figure={null}
        source={<RowSources labels={sources} />}
        extra={link("Check the live price on Aviasales")}
        more={more}
      />
    );
  }
  return (
    <FactRow
      label="Flights"
      detail={`return, per person, from ${widget.origin}`}
      figure={price}
      source={<RowSources labels={sources} />}
      more={more}
    />
  );
}
