import { describe, expect, it } from "vitest";

import type { MapTrip } from "../pins";
import { comparePinsOf } from "./compare";

const card = (place: string, position?: { lat: number; lon: number } | null) => ({
  place,
  position,
});
const trip = (cards: object[], chosen: string | null = null): MapTrip =>
  ({ chosen_place: chosen, comparison: { cards }, place_widgets: [] }) as unknown as MapTrip;

describe("comparePinsOf", () => {
  it("compared places get round pins at their own positions", () => {
    const pins = comparePinsOf(
      trip([
        card("Lisbon", { lat: 38.708, lon: -9.139 }),
        card("Valencia", { lat: 39.47, lon: -0.376 }),
      ]),
      false,
    );
    expect(pins).toEqual([
      {
        id: "compare-Lisbon",
        kind: "compare",
        name: "Lisbon",
        lat: 38.708,
        lon: -9.139,
        chosen: false,
      },
      {
        id: "compare-Valencia",
        kind: "compare",
        name: "Valencia",
        lat: 39.47,
        lon: -0.376,
        chosen: false,
      },
    ]);
  });

  it("a place with no position gets no pin, never 0, 0", () => {
    expect(comparePinsOf(trip([card("Lisbon"), card("Valencia", null)]), false)).toEqual([]);
  });

  it("the chosen place is left to the map widget's centre pin", () => {
    const withCentre = comparePinsOf(
      trip([card("Lisbon", { lat: 1, lon: 1 }), card("Valencia", { lat: 2, lon: 2 })], "Lisbon"),
      true,
    );
    expect(withCentre.map((pin) => pin.name)).toEqual(["Valencia"]);
    // Without a centre pin the compared place's own pin stays, marked chosen.
    const without = comparePinsOf(trip([card("Lisbon", { lat: 1, lon: 1 })], "Lisbon"), false);
    expect(without.map((pin) => [pin.name, pin.chosen])).toEqual([["Lisbon", true]]);
  });

  it("a trip with no comparison has no compare pins", () => {
    expect(comparePinsOf({ place_widgets: [] }, false)).toEqual([]);
  });
});
