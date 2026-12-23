import { TraceRow } from "@/components/chat/TraceRow";
import { MapPlaces } from "@/components/trip/MapPlaces";
import { PlaceHero, USUAL_INTRO } from "@/components/trip/PlaceHero";
import { ComparisonTable } from "@/components/widgets/ComparisonTable";
import { Widget } from "@/components/widgets/Widget";
import type { SampleWidget } from "@/lib/samples";
import type { components } from "@/lib/api/schema";

type Table = components["schemas"]["ComparisonTable"];
type Label = components["schemas"]["SourceLabel"];

// The widgets that draw a row of the trip panel with a loading state of its own.
const ROW_KINDS = [
  "cost_estimate",
  "money",
  "daylight",
  "sea_conditions",
  "advice_card",
  "climate_chart",
] as const;

// The widgets that load as a whole card, each measured loading against filled (#393).
const CARD_KINDS = [
  "cost_estimate",
  "fare_list",
  "climate_chart",
  "hotel_list",
  "transport_route",
  "itinerary_day",
  "web_results",
  "choices",
  "booking_approval",
  "public_holidays",
  "time_difference",
] as const;

// A widget's row from the shared samples, loading and then filled: the real data, so no figure is
// typed here.
function CardPair({ kind, samples }: { kind: string; samples: SampleWidget[] }) {
  const pick = (state: string) => samples.find((s) => s.kind === kind && s.state === state)?.widget;
  const loading = pick("loading");
  const sample = pick("filled");
  if (!loading || !sample) return null;
  // A month with one holiday is the shape the placeholder reserves (#369).
  const filled =
    sample.kind === "public_holidays"
      ? { ...sample, holidays: sample.holidays?.slice(0, 1) }
      : sample;
  return (
    <>
      <div data-specimen={`card-${kind}-loading`}>
        <Widget widget={loading} />
      </div>
      <div data-specimen={`card-${kind}-filled`}>
        <Widget widget={filled} />
      </div>
    </>
  );
}

function RowPair({ kind, name, samples }: { kind: string; name: string; samples: SampleWidget[] }) {
  const pick = (state: string) => samples.find((s) => s.kind === kind && s.state === state)?.widget;
  const loading = pick("loading");
  // A live exchange rate comes with its converted amount (the backend always sends one).
  const converted = samples.find((s) => s.widget.kind === "money" && "conversion" in s.widget);
  const filled = kind === "money" && converted ? converted.widget : pick("filled");
  if (!loading || !filled) return null;
  return (
    <>
      <ul data-specimen={`${name}-loading`}>
        <Widget widget={loading} variant="row" />
      </ul>
      <ul data-specimen={`${name}-filled`}>
        <Widget widget={filled} variant="row" />
      </ul>
    </>
  );
}

// The trip panel's list of the map's places, for a trip with a place and no hotel or stops yet.
function MapPlacesPair({ samples }: { samples: SampleWidget[] }) {
  const map = samples.find((s) => s.kind === "map" && s.state === "filled")?.widget;
  if (map?.kind !== "map") return null;
  const filled = { ...map, hotel: null, stops: [] };
  return (
    <>
      <div data-specimen="map-places-loading">
        <MapPlaces widget={{ ...filled, state: "loading" }} />
      </div>
      <div data-specimen="map-places-filled">
        <MapPlaces widget={filled} />
      </div>
    </>
  );
}

// The top of the place section, loading and then filled with an introduction of the usual length.
function IntroPair() {
  const intro = (state: "loading" | "filled") => ({
    kind: "place_intro" as const,
    state,
    place: "Lisbon",
    sources:
      state === "filled"
        ? [
            {
              status: "cached" as const,
              source: "Wikivoyage, Lisbon",
              date_kind: "downloaded" as const,
            },
          ]
        : [],
    paragraphs: state === "filled" ? [...USUAL_INTRO] : [],
    guide_unmatched: false,
  });
  return (
    <>
      <div data-specimen="intro-loading">
        <PlaceHero intro={intro("loading")} place="Lisbon" sample={false} />
      </div>
      <div data-specimen="intro-filled">
        <PlaceHero intro={intro("filled")} place="Lisbon" sample={false} />
      </div>
    </>
  );
}

// Each specimen is a loading placeholder and the filled content that replaces it, side by side, so
// a browser test can measure that the height does not change (#324, e2e/loading.spec.ts). The
// figures are the sample's, never real fares.
export function LoadingSpecimens({
  comparison,
  source,
  samples,
}: {
  comparison: Table;
  source: Label;
  samples: SampleWidget[];
}) {
  const table = (state: "loading" | "ready"): Table => ({
    ...comparison,
    state: "filled",
    chosen_place: null,
    // Every place of the sample, so the specimen has the sample's partial card too (one with
    // missing costs is shorter than the others, and the row of cards stretches to the tallest).
    cards: (comparison.cards ?? []).map((card) => ({
      ...card,
      card_state: state === "loading" ? "loading" : "ready",
    })),
  });
  const trace = [{ name: "Travelpayouts", label: source }];
  return (
    <>
      <Specimen name="fact row" title="fact row · loading, then filled (flights)">
        <RowPair kind="fare_card" name="fact-row" samples={samples} />
      </Specimen>
      {ROW_KINDS.map((kind) => (
        <Specimen key={kind} name={`${kind} row`} title={`${kind} row · loading, then filled`}>
          <RowPair kind={kind} name={`row-${kind}`} samples={samples} />
        </Specimen>
      ))}
      {CARD_KINDS.map((kind) => (
        <Specimen key={kind} name={`${kind} card`} title={`${kind} card · loading, then filled`}>
          <CardPair kind={kind} samples={samples} />
        </Specimen>
      ))}
      <Specimen name="intro" title="place introduction (trip panel) · loading, then filled">
        <IntroPair />
      </Specimen>
      <Specimen name="map places" title="map places (trip panel) · loading, then filled">
        <MapPlacesPair samples={samples} />
      </Specimen>
      <Specimen
        name="compared-place card"
        title="compared-place cards · all loading, then all filled"
      >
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
