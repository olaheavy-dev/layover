import { SampleBanner } from "@/components/layout/SampleBanner";
import { ClimateChart } from "@/components/widgets/ClimateChart";
import { FareCard } from "@/components/widgets/FareCard";
import { FactRow } from "@/components/widgets/FactRow";
import { SourceNotKnown } from "@/components/widgets/SourceLabel";
import type { Trip } from "@/lib/samples";

// The floating ledger over the hero map (Page 4 review v7): the sample trip's fare and its weather
// as two rows, each with its own source label, so a visitor sees how Layover labels a figure before
// planning. The figures are the sample's own (never typed here); a missing widget or an unreadable
// sample is a "Not known" row (decision 0011, rule 4). The caller wraps it in a `TimeProvider` at
// the sample's own "today", so the ages match the sample.
export function SampleLedger({ trip }: { trip: Trip | null }) {
  const fare = trip?.place_widgets.find((widget) => widget.kind === "fare_card");
  const climate = trip?.place_widgets.find((widget) => widget.kind === "climate_chart");
  return (
    <section
      aria-label="A sample fare and weather"
      className="bg-bg-secondary border-border-primary flex flex-col gap-3 rounded-2xl border p-4 shadow-(--shadow-map-card) supports-[backdrop-filter]:bg-(--color-surface-frost) supports-[backdrop-filter]:backdrop-blur-md"
    >
      <div>
        <SampleBanner />
      </div>
      <ul className="flex flex-col">
        {fare ? (
          <FareCard widget={fare} variant="row" />
        ) : (
          <FactRow label="Flights" figure={null} source={<SourceNotKnown />} />
        )}
        {climate ? (
          <ClimateChart widget={climate} variant="row" />
        ) : (
          <FactRow label="Weather" figure={null} source={<SourceNotKnown />} />
        )}
      </ul>
    </section>
  );
}
