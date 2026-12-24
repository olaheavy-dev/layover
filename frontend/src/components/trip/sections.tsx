import { shownWith } from "@/components/chat/pins";
import type { SectionId } from "@/components/layout/SectionIndex";
import type { FactKind, FactWidget, TripPlace } from "@/lib/facts";
import type { Trip } from "@/lib/samples";
import type { PinnedCard } from "@/lib/trips";

// The place's fact cards, in the order of the information architecture ("Working trip", item 3):
// cost and fares first because the brief has a budget, then FCDO advice because it can stop a trip.
// The intro is the hero above them and the map's places are a list below them, so neither is a card
// here (Page 2 review; owner's answer to N1, P2).
export const PLACE_ORDER = [
  "fare_card",
  "cost_estimate",
  "advice_card",
  "climate_chart",
  "money",
  "sea_conditions",
  "daylight",
  "public_holidays",
  "time_difference",
];

function sortedBy(order: string[], widgets: Trip["place_widgets"]): Trip["place_widgets"] {
  const rank = (kind: string) => {
    const at = order.indexOf(kind);
    return at === -1 ? order.length : at;
  };
  // Sorting keeps the sample's own order for kinds with the same rank.
  return [...widgets].sort((a, b) => rank(a.kind) - rank(b.kind));
}

type PlaceWidget = Trip["place_widgets"][number];

/**
 * What the trip panel's place section is made of: the intro (the hero), the fact cards in order,
 * and the map widget (shown as its places list). `null` when the trip has none.
 */
export function placeParts(trip: Pick<Trip, "place_widgets">): {
  intro: Extract<PlaceWidget, { kind: "place_intro" }> | null;
  cards: PlaceWidget[];
  map: Extract<PlaceWidget, { kind: "map" }> | null;
} {
  const intro = trip.place_widgets.find((widget) => widget.kind === "place_intro");
  const map = trip.place_widgets.find((widget) => widget.kind === "map");
  const cards = trip.place_widgets.filter(
    (widget) => widget.kind !== "place_intro" && widget.kind !== "map",
  );
  return {
    intro: intro?.kind === "place_intro" ? intro : null,
    cards: sortedBy(PLACE_ORDER, cards),
    map: map?.kind === "map" ? map : null,
  };
}

// The heading of the cards the traveller added, at the end of the place section (spec 6f).
export const PINNED_TITLE = "Added from the chat";

// A card on its way: the widget's own loading state, with only what it needs to say whose it is.
function loadingCard(kind: FactKind, place: TripPlace): PlaceWidget {
  return {
    kind,
    state: "loading",
    sources: [],
    place: kind === "advice_card" || kind === "money" ? place.country : place.name,
    about: { id: place.id, country: place.country },
  } as unknown as PlaceWidget;
}

// The pins the panel shows: those of the trip's place or of none, each card once.
export function pinnedFor(pinned: PinnedCard[], placeId: string | undefined): PinnedCard[] {
  const seen = new Set<string>();
  return pinned.filter((card) => {
    const key = `${card.message_seq}:${card.widget_index}`;
    if (!shownWith(card, placeId) || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/**
 * A working trip's place section: the facts that have arrived and a loading card for each one on
 * its way, in the same order as the sample trip's, then the cards added from the chat.
 */
export function workingPlace(
  facts: PlaceWidget[] | FactWidget[],
  loading: ReadonlySet<FactKind>,
  place: TripPlace,
  pinned: PinnedCard[],
) {
  const coming = [...loading].map((kind) => loadingCard(kind, place));
  return {
    ...placeParts({ place_widgets: [...(facts as PlaceWidget[]), ...coming] }),
    pinned: pinnedFor(pinned, place.id),
  };
}

// A shared trip shows the stay only once the traveller has decided: chosen a hotel or skipped it.
export function stayShown(trip: Trip): boolean {
  return trip.stay != null && trip.stay.selection !== "undecided";
}

// A section is in the index only when it has content (information architecture, "Navigation model").
export function sectionsOf(trip: Trip, { shared = false }: { shared?: boolean } = {}): SectionId[] {
  const sections: SectionId[] = [];
  if (trip.brief) sections.push("brief");
  if (trip.comparison) sections.push("compare");
  if (trip.chosen_place && trip.place_widgets.length > 0) sections.push("place");
  if (trip.stay && (!shared || stayShown(trip))) sections.push("stay");
  if (trip.days.length > 0) sections.push("days");
  // A shared trip is a copy of the plan, not of the sandbox order.
  if (trip.booking && !shared) sections.push("booking");
  return sections;
}

export const SECTION_TITLES: Record<Exclude<SectionId, "place">, string> = {
  brief: "Brief",
  compare: "Compare",
  stay: "Stay",
  days: "Days",
  booking: "Booking",
};

export function Section({
  id,
  title,
  kicker,
  className = "",
  children,
}: {
  id: SectionId;
  title: string;
  kicker?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-title`}
      className={`flex scroll-mt-16 flex-col gap-3 ${className}`}
    >
      {kicker ? (
        <p className="text-text-secondary text-xs font-medium tracking-wide uppercase">{kicker}</p>
      ) : null}
      <h2 id={`${id}-title`} tabIndex={-1} className="font-display text-2xl font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}
