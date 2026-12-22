import type { ComponentType } from "react";

import type { SampleWidget } from "@/lib/samples";

import { AdviceCard } from "./AdviceCard";
import { BookingApproval } from "./BookingApproval";
import { BriefSummary } from "./BriefSummary";
import { Choices } from "./Choices";
import { ClimateChart } from "./ClimateChart";
import { ComparisonTable } from "./ComparisonTable";
import { CostEstimate } from "./CostEstimate";
import { Daylight } from "./Daylight";
import { FareCard } from "./FareCard";
import { FareList } from "./FareList";
import { HotelList } from "./HotelList";
import { ItineraryDay } from "./ItineraryDay";
import { MapWidget } from "./MapWidget";
import { Money } from "./Money";
import { NotKnown } from "./NotKnown";
import { NotKnownWidget } from "./NotKnownWidget";
import { Passages } from "./Passages";
import { PlaceOffer } from "./PlaceOffer";
import { PlaceIntro } from "./PlaceIntro";
import { PublicHolidays } from "./PublicHolidays";
import { SeaConditions } from "./SeaConditions";
import { TimeDifference } from "./TimeDifference";
import { TransportRoute } from "./TransportRoute";
import { UnloadableWidget } from "./UnloadableWidget";
import { WebResults } from "./WebResults";

type AnyWidget = SampleWidget["widget"];
type Kind = AnyWidget["kind"];

// Each component takes the widget of its own kind, as the generated contract types it.
type Registry = {
  [K in Kind]?: ComponentType<{ widget: Extract<AnyWidget, { kind: K }>; variant?: Variant }>;
};

// A widget is a card, or (for the one-figure facts in the trip panel) one row of facts.
export type Variant = "card" | "row";

// The kinds that have a row. Any other kind is always a card, whatever variant is asked for.
export const ROW_KINDS: ReadonlySet<string> = new Set([
  "fare_card",
  "cost_estimate",
  "advice_card",
  "climate_chart",
  "money",
  "sea_conditions",
  "daylight",
]);

// Widget components by `kind`. Each widget task adds its own entry here. A kind with no entry
// shows Not known. The fields of a widget are not checked here: they are trusted as the contract
// defines them, except money, where a bad amount or currency shows Not known (see formatMoney).
const REGISTRY: Registry = {
  brief_summary: BriefSummary,
  comparison_table: ComparisonTable,
  fare_card: FareCard,
  cost_estimate: CostEstimate,
  booking_approval: BookingApproval,
  climate_chart: ClimateChart,
  sea_conditions: SeaConditions,
  daylight: Daylight,
  money: Money,
  advice_card: AdviceCard,
  place_intro: PlaceIntro,
  map: MapWidget,
  itinerary_day: ItineraryDay,
  hotel_list: HotelList,
  web_results: WebResults,
  not_known: NotKnownWidget,
  public_holidays: PublicHolidays,
  time_difference: TimeDifference,
  fare_list: FareList,
  transport_route: TransportRoute,
  choices: Choices,
  passages: Passages,
  place_offer: PlaceOffer,
  unloadable: UnloadableWidget,
};

export function Widget({ widget, variant = "card" }: { widget: AnyWidget; variant?: Variant }) {
  // The registry is keyed by kind, so one lookup cannot be narrowed to one component type: the
  // cast says that the entry for `widget.kind` takes this widget.
  const Component = REGISTRY[widget.kind] as
    ComponentType<{ widget: AnyWidget; variant?: Variant }> | undefined;
  if (!Component) {
    return <NotKnown missing="This part of the trip can't be shown" />;
  }
  return <Component widget={widget} variant={ROW_KINDS.has(widget.kind) ? variant : "card"} />;
}
