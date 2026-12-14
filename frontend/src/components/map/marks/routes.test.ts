import { describe, expect, it } from "vitest";

import type { components } from "@/lib/api/schema";

import { dayRoutes, dayStopPins, shownRoute } from "./routes";

type Day = components["schemas"]["ItineraryDay"];

const at = (name: string, lat: number, lon: number) => ({ name, position: { lat, lon } });
// The first and second of a list the test knows is that long.
const nth = <T>(list: T[], index: number): T => {
  const item = list[index];
  if (item === undefined) throw new Error(`no item ${index}`);
  return item;
};
const day = (day_number: number, stops: object[]): Day =>
  ({ kind: "itinerary_day", state: "filled", day_number, stops, sources: [] }) as unknown as Day;

describe("dayRoutes", () => {
  it("numbered pins in list order", () => {
    const route = nth(dayRoutes([day(1, [at("A", 1, 1), at("B", 2, 2), at("C", 3, 3)])]), 0);
    expect(route.stops.map((stop) => [stop.number, stop.name])).toEqual([
      [1, "A"],
      [2, "B"],
      [3, "C"],
    ]);
    // The line joins the stops in that order.
    expect(route.line).toEqual([
      { lat: 1, lon: 1 },
      { lat: 2, lon: 2 },
      { lat: 3, lon: 3 },
    ]);
    expect(route.notOnMap).toEqual([]);
  });

  it("fewer than two positioned stops draws no line", () => {
    const routes = dayRoutes([day(1, [at("A", 1, 1)]), day(2, [])]);
    const one = nth(routes, 0);
    const none = nth(routes, 1);
    expect(one.stops).toHaveLength(1);
    expect(one.line).toBeNull();
    expect(none.stops).toEqual([]);
    expect(none.line).toBeNull();
  });

  it("a stop without a position is listed, not pinned", () => {
    const route = nth(
      dayRoutes([day(1, [at("A", 1, 1), { name: "Old town lane", kind: "place" }, at("C", 3, 3)])]),
      0,
    );
    // The numbers match the panel's list (1, 2, 3), so the unpinned stop keeps its number.
    expect(route.stops.map((stop) => stop.number)).toEqual([1, 3]);
    expect(route.notOnMap).toEqual([
      "Old town lane. Not on the map: Layover has no position for this stop",
    ]);
    expect(route.line).toHaveLength(2);
  });

  it("a walk stop says it has no single position", () => {
    const route = nth(
      dayRoutes([day(1, [at("A", 1, 1), { name: "A walk through Alfama", kind: "walk" }])]),
      0,
    );
    expect(route.notOnMap).toEqual([
      "A walk through Alfama. Not on the map: this stop has no single position",
    ]);
    expect(route.line).toBeNull();
  });

  it("a position that is not a number is not pinned, never 0, 0", () => {
    const route = nth(
      dayRoutes([day(1, [{ name: "X", position: { lat: Number.NaN, lon: 0 } }])]),
      0,
    );
    expect(route.stops).toEqual([]);
    expect(route.notOnMap).toHaveLength(1);
  });

  it("keeps each day apart, in the days' own order", () => {
    const routes = dayRoutes([day(1, [at("A", 1, 1)]), day(2, [at("B", 2, 2)])]);
    expect(routes.map((route) => route.day)).toEqual([1, 2]);
  });
});

describe("dayStopPins", () => {
  it("gives every pinned stop of every day for the camera", () => {
    const pins = dayStopPins(dayRoutes([day(1, [at("A", 1, 1)]), day(2, [at("B", 2, 2)])]));
    expect(pins.map((pin) => [pin.kind, pin.name])).toEqual([
      ["day", "A"],
      ["day", "B"],
    ]);
  });
});

describe("shownRoute", () => {
  it("shows the first day that has a pinned stop, so no two days share numbers on the map", () => {
    const routes = dayRoutes([day(1, []), day(2, [at("B", 2, 2)]), day(3, [at("C", 3, 3)])]);
    expect(shownRoute(routes)?.day).toBe(2);
  });

  it("shows no day when no stop has a position", () => {
    expect(shownRoute(dayRoutes([day(1, []), day(2, [{ name: "X" }])]))).toBeNull();
  });
});
