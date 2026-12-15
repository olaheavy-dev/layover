import { RowSources, UnavailableFigure } from "@/components/widgets/FactRow";
import { formatMoney, monthName } from "@/components/widgets/format";
import { NotKnownValue } from "@/components/widgets/NotKnown";
import type { components } from "@/lib/api/schema";
import type { Trip } from "@/lib/samples";

type Label = components["schemas"]["SourceLabel"];

// One compact row: the title and the figure on one line, and every source label under them (decision
// 0011, rule 2: no value without its label, so a row with two sources shows both). A missing figure
// is "Not known" and an error is "Unavailable", never zero (rule 4).
function Row({
  title,
  figure,
  unavailable = false,
  sources,
}: {
  title: string;
  figure: string | null;
  unavailable?: boolean;
  sources: Label[];
}) {
  return (
    <li
      data-ledger-row
      className="border-border-primary flex flex-col gap-0.5 border-b py-2 first:pt-0 last:border-b-0 last:pb-0"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        <p className="font-display text-lg font-semibold tabular-nums">
          {unavailable ? <UnavailableFigure /> : (figure ?? <NotKnownValue />)}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 text-xs">
        <RowSources labels={sources} />
      </div>
    </li>
  );
}

// The floating ledger on the hero map (Page 4 review v7): the sample trip's fare and its weather,
// each with its own source label, so a visitor sees how Layover labels a figure before planning.
// The figures are the sample's own (never typed here); a missing widget or an unreadable sample is a
// "Not known" row. It is small on purpose: the full cards ("Show details") are on the trip page.
// The caller wraps it in a `TimeProvider` at the sample's own "today", so the ages match the sample.
export function SampleLedger({ trip }: { trip: Trip | null }) {
  const fare = trip?.place_widgets.find((widget) => widget.kind === "fare_card");
  const climate = trip?.place_widgets.find((widget) => widget.kind === "climate_chart");

  const price = fare?.fare ? formatMoney(fare.fare.price) : null;
  // The fare's own label is used when the widget carries none (as the fare card does).
  const fareSources = fare
    ? fare.sources.length > 0 || !fare.fare
      ? fare.sources
      : [fare.fare.source]
    : [];

  const highlight = climate?.months?.find((month) => month.month === climate.highlight_month);
  const monthLabel = highlight ? monthName(highlight.month) : null;
  const high = highlight?.high_c != null ? `${highlight.high_c}°C` : null;

  return (
    <section
      aria-labelledby="ledger-title"
      className="bg-bg-secondary border-border-primary rounded-2xl border p-3 shadow-(--shadow-map-card) supports-[backdrop-filter]:bg-(--color-surface-frost) supports-[backdrop-filter]:backdrop-blur-md"
    >
      <h2 id="ledger-title" className="sr-only">
        A sample fare and weather
      </h2>
      <ul className="flex flex-col">
        {fare ? (
          <Row
            title="Flights"
            figure={price}
            unavailable={fare.state === "error"}
            sources={fareSources}
          />
        ) : (
          <Row title="Flights" figure={null} sources={[]} />
        )}
        {climate ? (
          <Row
            title={monthLabel ? `Weather in ${monthLabel}` : "Weather"}
            figure={high}
            unavailable={climate.state === "error"}
            sources={climate.sources}
          />
        ) : (
          <Row title="Weather" figure={null} sources={[]} />
        )}
      </ul>
    </section>
  );
}
