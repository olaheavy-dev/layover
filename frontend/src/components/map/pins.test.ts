import type { Trip } from "@/lib/samples";

import { boundsOf, pinsOf } from "./pins";

type Place = { name: string; lat: number; lon: number; url: null };
function trip(map?: { centre?: Place | null; hotel?: Place | null; stops?: Place[] }) {
  return {
    place_widgets: map
      ? [{ kind: "map", state: "filled", sources: [], ...map }, { kind: "daylight" }]
      : [{ kind: "daylight" }],
  } as unknown as Pick<Trip, "place_widgets">;
}
const place = (name: string, lat: number, lon: number): Place => ({ name, lat, lon, url: null });

describe("pinsOf", () => {
  it("pins from a map widget: the centre, the hotel and the stops, in that order", () => {
    // Source: schemas/samples/widgets/map/filled.json (Lisbon centre, Sample Hotel Alfama).
    const pins = pinsOf(
      trip({
        centre: place("Lisbon centre", 38.708, -9.139),
        hotel: place("Sample Hotel Alfama", 38.71177, -9.12838),
        stops: [place("Time Out Market", 38.7068, -9.1456)],
      }),
    );
    expect(pins).toEqual([
      { id: "centre", kind: "centre", name: "Lisbon centre", lat: 38.708, lon: -9.139 },
      { id: "hotel", kind: "hotel", name: "Sample Hotel Alfama", lat: 38.71177, lon: -9.12838 },
      { id: "stop-0", kind: "stop", name: "Time Out Market", lat: 38.7068, lon: -9.1456 },
    ]);
  });

  it("a widget with no places gives no pins and the Europe view", () => {
    expect(pinsOf(trip({}))).toEqual([]);
    expect(pinsOf(trip())).toEqual([]);
    expect(boundsOf([])).toBeNull();
  });

  it("a missing position gives no pin, never 0, 0", () => {
    const broken = { name: "Nowhere", lat: undefined, lon: null } as unknown as Place;
    const pins = pinsOf(trip({ centre: broken, stops: [broken, place("Alfama", 38.71, -9.13)] }));
    expect(pins.map((pin) => pin.name)).toEqual(["Alfama"]);
    expect(pins.some((pin) => pin.lat === 0 && pin.lon === 0)).toBe(false);
  });
});

describe("boundsOf", () => {
  it("frames every pin: [[west, south], [east, north]]", () => {
    // Working: west = min lon -9.139, south = min lat 38.7068, east = max lon -9.12838, north = max lat 38.71177.
    const pins = pinsOf(
      trip({
        centre: place("Lisbon centre", 38.708, -9.139),
        hotel: place("Hotel", 38.71177, -9.12838),
        stops: [place("Market", 38.7068, -9.1456)],
      }),
    );
    expect(boundsOf(pins)).toEqual([
      [-9.1456, 38.7068],
      [-9.12838, 38.71177],
    ]);
  });

  it("a single pin still gives a box that can be fitted", () => {
    expect(boundsOf([{ id: "centre", kind: "centre", name: "A", lat: 10, lon: 20 }])).toEqual([
      [20, 10],
      [20, 10],
    ]);
  });
});
