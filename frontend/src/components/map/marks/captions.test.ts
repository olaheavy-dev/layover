import { describe, expect, it } from "vitest";

import type { Arc } from "./arcs";
import { captionsFor, MAP_CAPTIONS } from "./captions";
import type { DayRoute } from "./routes";

const arc = { id: "a" } as Arc;
const route = (line: DayRoute["line"]): DayRoute => ({ day: 1, stops: [], line, notOnMap: [] });
const line = [
  { lat: 1, lon: 1 },
  { lat: 2, lon: 2 },
];

describe("map captions", () => {
  // Source: approved Page 2 and Page 3 wording (batch G plan, G2d).
  it("keeps the approved words", () => {
    expect(MAP_CAPTIONS).toEqual({
      arc: "Arc is a symbol, not the flight path",
      route: "Order of stops, not a walking route",
    });
  });

  it("says nothing when the map draws no arc and no line", () => {
    expect(captionsFor([], [route(null)])).toEqual([]);
  });

  it("names only what is drawn", () => {
    expect(captionsFor([arc], [route(null)])).toEqual([MAP_CAPTIONS.arc]);
    expect(captionsFor([], [route(line)])).toEqual([MAP_CAPTIONS.route]);
    expect(captionsFor([arc], [route(line)])).toEqual([MAP_CAPTIONS.arc, MAP_CAPTIONS.route]);
  });
});
