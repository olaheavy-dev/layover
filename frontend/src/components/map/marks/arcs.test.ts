import { describe, expect, it } from "vitest";

import type { MapTrip } from "../pins";
import { arcEndPins, arcPoints, arcsOf, type Arc } from "./arcs";

// Hand-made routes: the arcs only read `route` and the chosen place, so the rest of a card is left out.
const route = (from: [number, number], to: [number, number]) => ({
  origin: { iata: "AAA", name: "Origin Airport", position: { lat: from[0], lon: from[1] } },
  destination: { iata: "BBB", name: "Destination Airport", position: { lat: to[0], lon: to[1] } },
});

function trip(parts: {
  cards?: { place: string; route?: ReturnType<typeof route> | null }[];
  chosen?: string | null;
  fareRoute?: ReturnType<typeof route> | null;
}): MapTrip {
  return {
    chosen_place: parts.chosen ?? null,
    comparison: parts.cards ? { cards: parts.cards, chosen_place: null } : null,
    place_widgets: parts.fareRoute
      ? [{ kind: "fare_card", destination: "Lisbon", route: parts.fareRoute }]
      : [],
  } as unknown as MapTrip;
}

const nth = <T>(list: T[], index: number): T => {
  const item = list[index];
  if (item === undefined) throw new Error(`no item ${index}`);
  return item;
};

const MAN_LIS = route([53.3494, -2.2795], [38.7813, -9.1359]);
const MAN_VLC = route([53.3494, -2.2795], [39.4893, -0.4816]);

describe("arcsOf", () => {
  it("a null route draws no arc", () => {
    const arcs = arcsOf(
      trip({
        cards: [
          { place: "Lisbon", route: null },
          { place: "Valencia", route: MAN_VLC },
        ],
      }),
    );
    expect(arcs.map((arc) => arc.id)).toEqual(["arc-Valencia"]);
  });

  it("a trip with no cards and no flight card has no arcs", () => {
    expect(arcsOf(trip({}))).toEqual([]);
    expect(arcsOf({ place_widgets: [] })).toEqual([]);
  });

  it("one solid arc after the pick, the others faint", () => {
    const arcs = arcsOf(
      trip({
        chosen: "Lisbon",
        cards: [
          { place: "Lisbon", route: MAN_LIS },
          { place: "Valencia", route: MAN_VLC },
        ],
      }),
    );
    expect(arcs.map((arc) => [arc.place, arc.style])).toEqual([
      ["Lisbon", "solid"],
      ["Valencia", "faint"],
    ]);
  });

  it("before the pick, the arcs have equal weight (dashed)", () => {
    const arcs = arcsOf(
      trip({
        cards: [
          { place: "Lisbon", route: MAN_LIS },
          { place: "Valencia", route: MAN_VLC },
        ],
      }),
    );
    expect(arcs.map((arc) => arc.style)).toEqual(["dashed", "dashed"]);
  });

  it("the chosen place's flight card gives the solid arc when the comparison has none", () => {
    const arcs = arcsOf(trip({ chosen: "Lisbon", fareRoute: MAN_LIS }));
    expect(arcs).toHaveLength(1);
    expect(nth(arcs, 0)).toMatchObject({ id: "arc-Lisbon", style: "solid", place: "Lisbon" });
    expect(nth(arcs, 0).from).toEqual({ lat: 53.3494, lon: -2.2795 });
    expect(nth(arcs, 0).to).toEqual({ lat: 38.7813, lon: -9.1359 });
  });

  it("the chosen arc is not drawn twice when the card and the flight card both have it", () => {
    const arcs = arcsOf(
      trip({ chosen: "Lisbon", cards: [{ place: "Lisbon", route: MAN_LIS }], fareRoute: MAN_LIS }),
    );
    expect(arcs.map((arc) => arc.id)).toEqual(["arc-Lisbon"]);
  });

  it("before a pick, a flight card's arc is dashed too, so no plane flies on it", () => {
    const arcs = arcsOf(trip({ fareRoute: MAN_LIS }));
    expect(arcs.map((arc) => [arc.via, arc.style])).toEqual([["fare", "dashed"]]);
  });

  it("says which widget each arc came from", () => {
    const arcs = arcsOf(
      trip({
        chosen: "Lisbon",
        cards: [
          { place: "Lisbon", route: null },
          { place: "Valencia", route: MAN_VLC },
        ],
        fareRoute: MAN_LIS,
      }),
    );
    expect(arcs.map((arc) => [arc.place, arc.via])).toEqual([
      ["Valencia", "comparison"],
      ["Lisbon", "fare"],
    ]);
  });

  it("an airport with no usable position gives no arc, never 0, 0", () => {
    const broken = route([Number.NaN, 0], [38.78, -9.13]);
    expect(arcsOf(trip({ cards: [{ place: "Lisbon", route: broken }] }))).toEqual([]);
  });

  it("names the airports in words for the panel's text", () => {
    const arc = nth(arcsOf(trip({ chosen: "Lisbon", fareRoute: MAN_LIS })), 0);
    expect(arc.description).toBe("Origin Airport (AAA) to Destination Airport (BBB)");
  });
});

describe("arcPoints", () => {
  // Working: from (lat 0, lon 0) to (lat 0, lon 10). The middle is (lat 0, lon 5). The line is
  // 10 long, so the bulge is 0.2 × 10 = 2 degrees to the north, and the control point is
  // (lat 2, lon 5). A quadratic curve at t = 0.5 is 0.25 × start + 0.5 × control + 0.25 × end
  // = (lat 0.5 × 2 = 1, lon 0.25 × 0 + 0.5 × 5 + 0.25 × 10 = 5).
  // Source: the quadratic Bézier formula B(t) = (1-t)² P0 + 2(1-t)t C + t² P1.
  it("bulges to the north by a fifth of the line's length", () => {
    const arc: Arc = {
      id: "a",
      place: "B",
      description: "",
      style: "solid",
      via: "fare",
      from: { lat: 0, lon: 0 },
      to: { lat: 0, lon: 10 },
    };
    const points = arcPoints(arc, 2);
    expect(points).toHaveLength(3);
    expect(nth(points, 0)).toEqual({ lat: 0, lon: 0 });
    expect(nth(points, 1).lat).toBeCloseTo(1, 9);
    expect(nth(points, 1).lon).toBeCloseTo(5, 9);
    expect(nth(points, 2)).toEqual({ lat: 0, lon: 10 });
  });

  it("bulges to the north whichever way the line runs", () => {
    const west: Arc = {
      id: "a",
      place: "B",
      description: "",
      style: "solid",
      via: "fare",
      from: { lat: 0, lon: 10 },
      to: { lat: 0, lon: 0 },
    };
    expect(nth(arcPoints(west, 2), 1).lat).toBeCloseTo(1, 9);
  });
});

describe("arcEndPins", () => {
  it("gives both ends of every arc, once each, for the camera", () => {
    const arcs = arcsOf(
      trip({
        cards: [
          { place: "Lisbon", route: MAN_LIS },
          { place: "Valencia", route: MAN_VLC },
        ],
      }),
    );
    const pins = arcEndPins(arcs);
    expect(pins.every((pin) => pin.kind === "airport")).toBe(true);
    // Manchester is the start of both arcs, so it is listed once: three ends in all.
    expect(pins).toHaveLength(3);
  });
});
