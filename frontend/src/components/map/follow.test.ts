import type { Trip } from "@/lib/samples";

import { followTarget, paddingFor, shouldFollow, stepFollow } from "./follow";

type Place = { name: string; lat: number; lon: number; url: null };
const place = (name: string, lat: number, lon: number): Place => ({ name, lat, lon, url: null });
// Source: schemas/samples/widgets/map/filled.json (Lisbon centre, Sample Hotel Alfama) and a stop.
const trip = {
  place_widgets: [
    {
      kind: "map",
      state: "filled",
      sources: [],
      centre: place("Lisbon centre", 38.708, -9.139),
      hotel: place("Sample Hotel Alfama", 38.71177, -9.12838),
      stops: [place("Time Out Market", 38.7068, -9.1456)],
    },
  ],
} as unknown as Pick<Trip, "place_widgets">;
const names = (pins: { name: string }[]) => pins.map((pin) => pin.name);

describe("followTarget", () => {
  it("follows the marked section: the place frames the place, the stay frames the hotel", () => {
    expect(names(followTarget("place", trip))).toEqual(["Lisbon centre"]);
    expect(names(followTarget("stay", trip))).toEqual(["Sample Hotel Alfama"]);
  });

  it("the sections without a spot of their own, and no section, frame every pin", () => {
    for (const section of ["brief", "compare", "days", "booking", null] as const) {
      expect(names(followTarget(section, trip))).toEqual([
        "Lisbon centre",
        "Sample Hotel Alfama",
        "Time Out Market",
      ]);
    }
  });

  it("a section whose pin is missing falls back to every pin, and no pins gives none", () => {
    const noHotel = {
      place_widgets: [{ kind: "map", state: "filled", sources: [], centre: place("A", 1, 2) }],
    } as unknown as Pick<Trip, "place_widgets">;
    expect(names(followTarget("stay", noHotel))).toEqual(["A"]);
    expect(followTarget("place", { place_widgets: [] })).toEqual([]);
  });
});

describe("followTarget with marks", () => {
  const route = (to: [number, number]) => ({
    origin: { iata: "MAN", name: "Manchester Airport", position: { lat: 53.3494, lon: -2.2795 } },
    destination: { iata: "LIS", name: "Lisbon Airport", position: { lat: to[0], lon: to[1] } },
  });
  const withMarks = {
    ...trip,
    chosen_place: "Lisbon",
    comparison: {
      cards: [
        {
          place: "Lisbon",
          position: { lat: 38.708, lon: -9.139 },
          route: route([38.7813, -9.1359]),
        },
        {
          place: "Valencia",
          position: { lat: 39.47, lon: -0.376 },
          route: route([39.4893, -0.4816]),
        },
      ],
    },
    days: [
      {
        day_number: 1,
        stops: [
          { name: "Castelo", position: { lat: 38.71389, lon: -9.13333 } },
          { name: "Walk", kind: "walk" },
        ],
      },
    ],
  } as unknown as Parameters<typeof followTarget>[1];

  it("the place frames the place, its arc and the faint arcs and compared places, so every mark is in view", () => {
    const framed = names(followTarget("place", withMarks));
    expect(framed.slice(0, 3)).toEqual(["Lisbon centre", "From Lisbon", "To Lisbon"]);
    // The faint arc's airport and the compared place beside it are framed too (Lisbon, the
    // chosen place, already has the centre pin).
    expect(framed).toContain("To Valencia");
    expect(framed).toContain("Valencia");
    expect(framed).not.toContain("Lisbon");
  });

  it("compare frames the compared places and every arc", () => {
    const framed = names(followTarget("compare", withMarks));
    expect(framed).toContain("Lisbon");
    expect(framed).toContain("Valencia");
    expect(framed).toContain("To Valencia");
  });

  it("days frames the shown day's pinned stops and the place pins, and falls back to every pin with none", () => {
    expect(names(followTarget("days", withMarks))).toEqual([
      "Castelo",
      "Lisbon centre",
      "Sample Hotel Alfama",
      "Time Out Market",
    ]);
    expect(names(followTarget("days", trip))).toEqual([
      "Lisbon centre",
      "Sample Hotel Alfama",
      "Time Out Market",
    ]);
  });
});

describe("shouldFollow and stepFollow", () => {
  it("follows a scroll and a selection, and ignores new content", () => {
    expect(shouldFollow("scroll")).toBe(true);
    expect(shouldFollow("select")).toBe(true);
    expect(shouldFollow("content")).toBe(false);
    expect(shouldFollow("pan")).toBe(false);
  });

  it("ignores new content, paused or not", () => {
    expect(stepFollow(false, "content")).toEqual({ paused: false, follow: false });
    expect(stepFollow(true, "content")).toEqual({ paused: true, follow: false });
  });

  it("a pan by hand pauses until the next selection", () => {
    let state = stepFollow(false, "pan");
    expect(state).toEqual({ paused: true, follow: false });
    state = stepFollow(state.paused, "scroll");
    expect(state).toEqual({ paused: true, follow: false });
    state = stepFollow(state.paused, "select");
    expect(state).toEqual({ paused: false, follow: true });
    expect(stepFollow(false, "scroll")).toEqual({ paused: false, follow: true });
  });
});

describe("paddingFor", () => {
  it("equals the panel width on wide screens and the sheet height on phones", () => {
    expect(paddingFor("panel", 442)).toEqual({ left: 442 });
    expect(paddingFor("sheet", 380)).toEqual({ bottom: 380 });
    expect(paddingFor("panel", 0)).toEqual({});
    expect(paddingFor("sheet", 0)).toEqual({});
  });
});
