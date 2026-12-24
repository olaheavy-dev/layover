import { shownMoney } from "@/components/widgets/format";
import { NotKnownValue } from "@/components/widgets/NotKnown";
import { SourceLabel, SourceNotKnown } from "@/components/widgets/SourceLabel";
import type { Trip } from "@/lib/samples";

// The comparison strip over the Lisbon photo (Page 4 review v7): one column for each place the sample
// compares, with its known costs as the contract shows them ("about £780"), its own source label
// and, when the stay has no figure, "Stay Not known". Nothing is typed here: no total is added up
// (the backend did it) and a missing figure is "Not known", never zero (decision 0011, rules 3 and 4).
// Three columns at every width, with a small type ramp, so on a phone the photo still shows above it.
// The caller wraps it in a `TimeProvider` at the sample's own "today".
export function ComparisonStrip({ trip }: { trip: Trip | null }) {
  const cards = trip?.comparison?.cards ?? [];
  return (
    <section
      aria-labelledby="strip-title"
      className="bg-bg-secondary border-border-primary rounded-2xl border p-3 shadow-(--shadow-map-card) supports-[backdrop-filter]:bg-(--color-surface-frost) supports-[backdrop-filter]:backdrop-blur-md sm:p-4"
    >
      <h2 id="strip-title" className="sr-only">
        A sample comparison of places
      </h2>
      {cards.length === 0 ? (
        <p className="text-sm">
          <NotKnownValue />
        </p>
      ) : (
        <ul className="grid grid-cols-3 gap-2 sm:gap-4">
          {cards.map((card) => {
            const total = card.known_costs?.amount ? shownMoney(card.known_costs.amount) : null;
            const stayKnown = card.stay?.amount ? shownMoney(card.stay.amount) !== null : false;
            return (
              <li key={card.place} className="flex min-w-0 flex-col gap-0.5">
                <h3 className="text-xs font-semibold sm:text-sm">{card.place}</h3>
                <p className="font-display text-base font-semibold tabular-nums sm:text-xl">
                  {total ?? <NotKnownValue />}
                </p>
                {stayKnown ? null : (
                  <p className="text-text-secondary text-[0.6875rem] sm:text-xs">
                    <span>Stay</span> <NotKnownValue />
                  </p>
                )}
                {/* The name is often on its own row here: no padding between it and the status. */}
                <div className="flex flex-col text-[0.6875rem] leading-snug sm:text-xs [&>span]:flex-wrap [&>span]:text-[0.6875rem] sm:[&>span]:text-xs [&>span>span]:min-h-0 [&>span>span]:pb-0">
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
