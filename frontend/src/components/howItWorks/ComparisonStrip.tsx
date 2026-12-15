import { SampleBanner } from "@/components/layout/SampleBanner";
import { shownMoney } from "@/components/widgets/format";
import { NotKnownValue } from "@/components/widgets/NotKnown";
import { SourceLabel, SourceNotKnown } from "@/components/widgets/SourceLabel";
import type { Trip } from "@/lib/samples";

// The comparison strip over the Lisbon photo (Page 4 review v7): one pill for each place the sample
// compares, with its known costs as the contract shows them ("about £780"), its own source label
// and, when the stay has no figure, "Stay Not known". Nothing is typed here: no total is added up
// (the backend did it) and a missing figure is "Not known", never zero (decision 0011, rules 3 and 4).
// The caller wraps it in a `TimeProvider` at the sample's own "today".
export function ComparisonStrip({ trip }: { trip: Trip | null }) {
  const cards = trip?.comparison?.cards ?? [];
  return (
    <section
      aria-label="A sample comparison of three places"
      className="bg-bg-secondary border-border-primary flex flex-col gap-3 rounded-2xl border p-4 shadow-(--shadow-map-card) supports-[backdrop-filter]:bg-(--color-surface-frost) supports-[backdrop-filter]:backdrop-blur-md"
    >
      <div>
        <SampleBanner />
      </div>
      {cards.length === 0 ? (
        <p className="text-sm">
          <NotKnownValue />
        </p>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-3">
          {cards.map((card) => {
            const total = card.known_costs?.amount ? shownMoney(card.known_costs.amount) : null;
            const stayKnown = card.stay?.amount ? shownMoney(card.stay.amount) !== null : false;
            return (
              <li key={card.place} className="flex min-w-0 flex-col gap-1">
                <h3 className="text-sm font-semibold">{card.place}</h3>
                <p className="font-display text-xl font-semibold tabular-nums">
                  {total ?? <NotKnownValue />}
                </p>
                {stayKnown ? null : (
                  <p className="text-text-secondary text-xs">
                    <span>Stay</span> <NotKnownValue />
                  </p>
                )}
                <div className="flex flex-col text-xs [&>span]:flex-wrap">
                  {card.known_costs?.source ? (
                    <SourceLabel label={card.known_costs.source} />
                  ) : (
                    <SourceNotKnown />
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
