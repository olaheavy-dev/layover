import { describe, expect, it } from "vitest";

import type { Arc } from "./arcs";
import { PLANE_DURATION_MS, planeFrames, shouldFly } from "./plane";

const arc: Arc = {
  id: "arc-Lisbon",
  place: "Lisbon",
  description: "",
  style: "solid",
  via: "fare",
  from: { lat: 0, lon: 0 },
  to: { lat: 0, lon: 10 },
};

describe("planeFrames", () => {
  it("the plane flies once", () => {
    const frames = planeFrames(arc, false);
    // One pass: it starts at the origin at 0 ms, ends at the destination, and never turns back.
    expect(frames[0]).toMatchObject({ atMs: 0, position: { lat: 0, lon: 0 } });
    expect(frames.at(-1)).toMatchObject({ atMs: PLANE_DURATION_MS, position: { lat: 0, lon: 10 } });
    const lons = frames.map((frame) => frame.position.lon);
    expect(lons).toEqual([...lons].sort((a, b) => a - b));
    // The times only go up, so there is no second lap.
    const times = frames.map((frame) => frame.atMs);
    expect(times).toEqual([...times].sort((a, b) => a - b));
    expect(new Set(times).size).toBe(times.length);
  });

  // Source: WCAG 2.2.2 (moving content stops within 5 s) and the brief: "fly once, in under 5 s".
  it("the flight lasts under 5 seconds", () => {
    expect(PLANE_DURATION_MS).toBeLessThan(5000);
  });

  // Working: the arc starts by going from (lat 0, lon 0) towards its control point (lat 2, lon 5).
  // Its direction there is (dLat 2, dLon 5) × 2 = (4, 10), so the bearing, clockwise from north,
  // is atan2(dLon, dLat) = atan2(10, 4) = 68.1986 degrees. At the equator a degree of longitude
  // is as long as one of latitude (cos 0 = 1), so no scaling.
  it("turns the plane to face along the arc", () => {
    expect(planeFrames(arc, false)[0]?.bearing).toBeCloseTo(68.1986, 2);
  });

  it("reduced motion shows no flight: only the end frame", () => {
    const frames = planeFrames(arc, true);
    expect(frames).toHaveLength(1);
    expect(frames[0]).toMatchObject({ atMs: 0, position: { lat: 0, lon: 10 } });
  });
});

describe("shouldFly", () => {
  it("lets each arc fly once, however often the map is redrawn", () => {
    const flown = new Set<string>();
    expect(shouldFly(flown, "arc-Lisbon")).toBe(true);
    expect(shouldFly(flown, "arc-Lisbon")).toBe(false);
    expect(shouldFly(flown, "arc-Valencia")).toBe(true);
  });
});
