import type { Trip } from "@/lib/samples";

import { PLACE_ORDER, placeParts } from "./sections";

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
