import type { components } from "@/lib/api/schema";

import { FactRow, RowSources, UnavailableFigure } from "./FactRow";
import { monthName } from "./format";
import { NotKnown } from "./NotKnown";
import { ErrorNote, frameState } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";

type Sea = components["schemas"]["SeaConditions"];

// The sea temperature as the contract gives it, for the place and month it names. An inland place
// gets no widget at all (the backend does not send one), so there is no empty card here.
export function SeaConditions({
  widget,
  variant = "card",
}: {
  widget: Sea;
  variant?: "card" | "row";
}) {
  if (variant === "row") return <SeaRow widget={widget} />;
  const month = widget.month != null ? monthName(widget.month) : null;
  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = (
      <ErrorNote message="Layover could not check the sea temperature just now. No figure is shown." />
    );
  } else if (widget.state === "filled") {
    body =
      widget.sea_temp_c == null ? (
        <NotKnown missing={widget.missing ?? "sea temperature for this coast"} />
      ) : (
        <p className="font-display flex flex-col text-3xl font-semibold">
          {widget.sea_temp_c}°C
          <span className="text-text-secondary font-sans text-sm font-normal">
            {seaOff(widget, month)}
          </span>
          {widget.averages_period ? (
            <span className="text-text-secondary font-sans text-xs font-normal">
              Averages for {widget.averages_period}
            </span>
          ) : null}
        </p>
      );
  }
  return (
    <WidgetFrame
      title="Sea temperature"
      state={frameState(widget.state)}
      sources={widget.sources}
      missing={widget.missing}
    >
      {body}
    </WidgetFrame>
  );
}

// Where the figure is from. The backend sends `distance_km` only when the sea reading is far
// enough to say so, measured from the town named (`measured_at`) or the place.
function seaOff(widget: Sea, month: string | null): string {
  const from = widget.measured_at ?? widget.place;
  if (widget.distance_km == null) {
    return `the sea off ${from}${month ? ` in ${month}` : ""}`;
  }
  const far = `the nearest sea to ${from}, about ${widget.distance_km} km away`;
  return month ? `${far}, in ${month}` : far;
}

const ERROR_MESSAGE = "Layover could not check the sea temperature just now. No figure is shown.";

// The same sea temperature as one row, with the full card behind "Show details".
function SeaRow({ widget }: { widget: Sea }) {
  const month = widget.month != null ? monthName(widget.month) : null;
  const source = <RowSources labels={widget.sources} />;
  const more = <SeaConditions widget={widget} />;
  if (widget.state === "loading") {
    return (
      <FactRow
        label="Sea temperature"
        loading
        figure={null}
        source={null}
        placeholder={{
          detail: [
            "the sea off Lisbon in May",
            { small: "Averages for December 2022 to October 2026" },
          ],
          figure: "17°C",
          sources: [["Live", "Open-Meteo Marine"]],
        }}
      />
    );
  }
  if (widget.state === "error") {
    return (
      <FactRow
        label="Sea temperature"
        detail={ERROR_MESSAGE}
        figure={<UnavailableFigure />}
        source={source}
        more={more}
      />
    );
  }
  if (widget.state === "filled" && widget.sea_temp_c != null) {
    return (
      <FactRow
        label="Sea temperature"
        detail={
          <span className="flex flex-col gap-0.5">
            <span>{seaOff(widget, month)}</span>
            {widget.averages_period ? (
              <span className="text-xs">Averages for {widget.averages_period}</span>
            ) : null}
          </span>
        }
        figure={`${widget.sea_temp_c}°C`}
        source={source}
        more={more}
      />
    );
  }
  return (
    <FactRow
      label="Sea temperature"
      detail={widget.missing ?? "sea temperature for this coast"}
      figure={null}
      source={source}
      more={more}
    />
  );
}
