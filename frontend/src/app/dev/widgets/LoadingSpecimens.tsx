import { TraceRow } from "@/components/chat/TraceRow";
import { ComparisonTable } from "@/components/widgets/ComparisonTable";
import { FactRow, RowSources } from "@/components/widgets/FactRow";
import type { components } from "@/lib/api/schema";

type Table = components["schemas"]["ComparisonTable"];
type Label = components["schemas"]["SourceLabel"];

// Each specimen is a loading placeholder and the filled content that replaces it, side by side, so
// a browser test can measure that the height does not change (#324, e2e/loading.spec.ts). The
// figures are the sample's, never real fares.
export function LoadingSpecimens({ comparison, source }: { comparison: Table; source: Label }) {
  const first = comparison.cards?.[0];
  const table = (state: "loading" | "ready"): Table => ({
    ...comparison,
    state: "filled",
    chosen_place: null,
    cards: first ? [{ ...first, card_state: state === "loading" ? "loading" : "ready" }] : [],
  });
  const trace = [{ name: "Travelpayouts", label: source }];
  return (
    <>
      <Specimen name="fact row" title="fact row · loading, then filled">
        <ul data-specimen="fact-row-loading">
          <FactRow label="Flights" loading figure={null} source={null} />
        </ul>
        <ul data-specimen="fact-row-filled">
          <FactRow
            label="Flights"
            detail="return, per person"
            figure="£96"
            source={<RowSources labels={[source]} />}
            more={<p>The fare in full.</p>}
          />
        </ul>
      </Specimen>
      <Specimen name="compared-place card" title="compared-place card · loading, then filled">
        <div data-specimen="card-loading">
          <ComparisonTable widget={table("loading")} />
        </div>
        <div data-specimen="card-filled">
          <ComparisonTable widget={table("ready")} />
        </div>
      </Specimen>
      <Specimen name="trace row" title="trace row · pending, then filled">
        <div data-specimen="trace-row-loading" className="flex flex-col">
          <TraceRow sources={[]} pending />
        </div>
        <div data-specimen="trace-row-filled" className="flex flex-col">
          <TraceRow sources={trace} />
        </div>
      </Specimen>
    </>
  );
}

function Specimen({
  name,
  title,
  children,
}: {
  name: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-2" data-specimen-group={name}>
      <p className="text-text-secondary text-sm font-medium">{title}</p>
      {children}
    </div>
  );
}
