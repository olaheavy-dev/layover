import type { Trip } from "@/lib/samples";

import { card, LISBON, PORTO } from "@/lib/facts.testing";

import { PINNED_TITLE, PLACE_ORDER, placeParts, workingPlace } from "./sections";

const w = (kind: string, extra: object = {}) => ({ kind, state: "filled", sources: [], ...extra });
const trip = (kinds: object[]) => ({ place_widgets: kinds }) as unknown as Trip;

describe("the place section's parts", () => {
  it("PLACE_ORDER has no map: its places are a list, not a card", () => {
    expect(PLACE_ORDER).not.toContain("map");
    expect(PLACE_ORDER).not.toContain("place_intro");
  });

  it("the place section lists the map's places", () => {
    const map = w("map", { centre: { name: "Lisbon centre", lat: 1, lon: 2 } });
    const parts = placeParts(trip([w("fare_card"), map, w("place_intro", { place: "Lisbon" })]));
    expect(parts.map).toBe(map);
    expect(parts.cards.map((card) => card.kind)).toEqual(["fare_card"]);
    expect(parts.intro?.kind).toBe("place_intro");
  });

  it("time_difference keeps its card in the place section", () => {
    const parts = placeParts(trip([w("time_difference"), w("fare_card")]));
    expect(parts.cards.map((card) => card.kind)).toEqual(["fare_card", "time_difference"]);
  });

  it("a trip with no map or intro has neither", () => {
    const parts = placeParts(trip([w("fare_card")]));
    expect(parts.map).toBeNull();
    expect(parts.intro).toBeNull();
  });
});

// Step 3: a working trip's place section, filled from the facts route.
describe("a working trip's place section", () => {
  const facts = [
    "time_difference",
    "map",
    "money",
    "place_intro",
    "public_holidays",
    "sea_conditions",
    "advice_card",
    "daylight",
    "climate_chart",
  ].map((kind) => card(kind as "money"));

  it("puts the cards in the approved order", () => {
    const parts = workingPlace(facts, new Set(), LISBON, []);
    expect(parts.cards.map((widget) => widget.kind)).toEqual([
      "advice_card",
      "climate_chart",
      "money",
      "sea_conditions",
      "daylight",
      "public_holidays",
      "time_difference",
    ]);
    expect(parts.intro?.kind).toBe("place_intro");
    expect(parts.map?.kind).toBe("map");
    expect(PINNED_TITLE).toBe("Added from the chat");
  });

  it("holds a loading card in its place for each fact on its way", () => {
    const parts = workingPlace([card("daylight")], new Set(["money", "map"]), LISBON, []);
    expect(parts.cards.map((widget) => [widget.kind, widget.state])).toEqual([
      ["money", "loading"],
      ["daylight", "filled"],
    ]);
    expect(parts.map?.state).toBe("loading");
  });

  it("leaves out a card pinned under the other listing of the place", () => {
    const israel = { ...LISBON, id: "Q1218", name: "Jerusalem", country: "Israel" };
    const pin = {
      message_seq: 2,
      widget_index: 0,
      widget: card("money", israel),
      place_id: israel.id,
      place_name: "Jerusalem",
    };
    expect(workingPlace([], new Set(), israel, [pin]).pinned).toHaveLength(1);
    const palestine = { ...israel, country: "Palestine" };
    expect(workingPlace([], new Set(), palestine, [pin]).pinned).toHaveLength(0);
  });

  it("shows pins of this place or of none, and one card once", () => {
    const widget = card("money");
    const pin = (seq: number, place: typeof LISBON | null) => ({
      message_seq: seq,
      widget_index: 0,
      widget,
      place_id: place?.id ?? null,
      place_name: place?.name ?? null,
    });
    const pinned = [pin(2, null), pin(2, LISBON), pin(4, PORTO), pin(6, LISBON)];
    const parts = workingPlace([], new Set(), LISBON, pinned);
    expect(parts.pinned.map((p) => p.message_seq)).toEqual([2, 6]);
  });
});
