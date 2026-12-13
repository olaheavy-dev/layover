import type { components } from "@/lib/api/schema";

import { ErrorNote } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";

type UnloadableContract = components["schemas"]["Unloadable"];

// The owner's wording for #267 ("Show that widget's error", 12 Dec 2026). It goes to the copy review.
const LINE = "Layover could not show this part of your trip. The rest is unchanged.";

// The titles the widgets with a fixed title use, so a card that cannot load keeps its place's name.
// A kind whose title depends on its content (a place, a day) is not here: it takes the fallback,
// as does a kind that no longer exists. The stored kind is never shown as it is. A test checks each
// title against the widget's own rendered title, so the two cannot drift apart.
export const TITLES: Record<string, string> = {
  brief_summary: "Your brief",
  comparison_table: "Compare places",
  fare_card: "Flights",
  sea_conditions: "Sea temperature",
  daylight: "Daylight",
  money: "Money",
  advice_card: "Travel advice",
  map: "Map",
  hotel_list: "Where you’re staying",
  cost_estimate: "Cost estimate",
  booking_approval: "Try booking",
  web_results: "Web results",
  public_holidays: "Public holidays",
  choices: "Choose one",
};

const FALLBACK_TITLE = "Part of your trip";

// One stored card that no longer loads: its title, the Unavailable marker and the owner's line.
// No Try again: the card is stored as it was, and asking again would read the same card (#203).
export function UnloadableWidget({ widget }: { widget: UnloadableContract }) {
  const title = Object.hasOwn(TITLES, widget.original_kind)
    ? (TITLES[widget.original_kind] as string)
    : FALLBACK_TITLE;
  return (
    <WidgetFrame title={title} state="filled" sources={widget.sources}>
      <ErrorNote message={LINE} />
    </WidgetFrame>
  );
}
