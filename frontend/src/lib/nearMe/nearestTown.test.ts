import file from "./towns.json";
import { distanceKm, EARTH_RADIUS_KM, NEAR_ME_MAX_KM, nearestTown, type Town } from "./nearestTown";

// A box that holds the equator test points below (south, west, north, east).
const BOX = [-1, -1, 1, 1] as const;
const uk = (name: string, lon: number): Town => ({ name, lat: 0, lon, uk: true });

describe("distanceKm", () => {
  it("one degree of longitude on the equator is 111.195 km", () => {
    // Working: with both latitudes 0, the haversine formula reduces to d = R × Δλ (Δλ in radians):
    // 6371.0088 × π / 180 = 111.1951 km.
    // Source: the haversine formula; R = EARTH_RADIUS_KM, the IUGG mean radius (see nearestTown.ts).
    expect(EARTH_RADIUS_KM).toBe(6371.0088);
    expect(distanceKm({ lat: 0, lon: 0 }, { lat: 0, lon: 1 })).toBeCloseTo(111.195, 3);
  });

  it("one degree of latitude is the same distance", () => {
    // Working: with the same longitude, d = R × Δφ: 6371.0088 × π / 180 = 111.1951 km.
    // Source: the haversine formula, as above.
    expect(distanceKm({ lat: 0, lon: 0 }, { lat: 1, lon: 0 })).toBeCloseTo(111.195, 3);
  });

  it("the same point is 0 km", () => {
    // Working: Δφ = Δλ = 0, so the haversine term is 0 and d = 0.
    // Source: the haversine formula.
    expect(distanceKm({ lat: 51.5, lon: -0.12 }, { lat: 51.5, lon: -0.12 })).toBe(0);
  });
});

describe("nearestTown", () => {
  it("the limit is the owner's 25 km", () => {
    // Source: batch G Question 8, "25 km (Recommended)", answered 14 Dec 2026 (decisions register).
    expect(NEAR_ME_MAX_KM).toBe(25);
  });

  it("picks the closer of two UK towns", () => {
    // Working: from (0, 0), a town 0.1° east is 6371.0088 × 0.1 × π / 180 = 11.1195 km away and one
    // 0.2° east is 22.2390 km away; both are within 25 km, so the nearer one wins.
    // Source: the haversine formula on the equator, as above.
    const towns = [uk("Farther", 0.2), uk("Nearer", 0.1)];
    expect(nearestTown(0, 0, towns, BOX)).toEqual({ kind: "town", name: "Nearer" });
  });

  it("a UK town 0.3° away is too far at 25 km", () => {
    // Working: 6371.0088 × 0.3 × π / 180 = 33.3585 km, which is more than 25 km.
    // Source: the haversine formula on the equator, as above.
    expect(nearestTown(0, 0, [uk("Far", 0.3)], BOX)).toEqual({ kind: "none" });
  });

  it("the nearest row abroad means abroad", () => {
    // Working: the abroad row is 0.1° (11.1195 km) away and the UK row 0.2° (22.2390 km): the
    // nearest is the abroad one, so the traveller is abroad even though a UK town is within 25 km.
    // Source: the haversine formula on the equator, as above.
    const towns: Town[] = [uk("UK", 0.2), { name: "Abroad", lat: 0, lon: 0.1, uk: false }];
    expect(nearestTown(0, 0, towns, BOX)).toEqual({ kind: "abroad" });
  });

  it("a point outside the box is abroad", () => {
    // Working: latitude 2 is north of the box's 1, whatever the towns are.
    // Source: the box in towns.json, [south, west, north, east].
    expect(nearestTown(2, 0, [uk("Near", 0)], BOX)).toEqual({ kind: "abroad" });
  });

  it("an empty list gives none", () => {
    // Working: no row is within any distance.
    // Source: the rule in nearestTown.ts.
    expect(nearestTown(0, 0, [], BOX)).toEqual({ kind: "none" });
  });

  it("a point exactly on the box edge is inside it", () => {
    // Working: latitude 1 equals the north edge, which is inside (south <= lat <= north).
    // Source: the rule in nearestTown.ts.
    expect(nearestTown(1, 0, [{ name: "Edge", lat: 1, lon: 0, uk: true }], BOX)).toEqual({
      kind: "town",
      name: "Edge",
    });
  });
});

describe("nearestTown on the real list (towns.json)", () => {
  const towns: Town[] = file.towns.map(([name, lat, lon, flag]) => ({
    name: name as string,
    lat: lat as number,
    lon: lon as number,
    uk: flag === 1,
  }));
  const box = file.box as [number, number, number, number];

  // Source: the positions are those of the cities' own rows or of well-known points near them; the
  // city must win over an urban or metropolitan area on the same point (they are left out of the list).
  it.each([
    ["Trafalgar Square, London", 51.508, -0.128, "London"],
    ["Cardiff's own position", 51.4817, -3.1792, "Cardiff"],
    ["Belfast's own position", 54.5973, -5.9301, "Belfast"],
  ])("%s gives %s", (_where, lat, lon, expected) => {
    expect(nearestTown(lat, lon, towns, box)).toEqual({ kind: "town", name: expected });
  });

  it("holds no urban area, metropolitan area or county borough row", () => {
    const bad = file.towns.filter(([name]) =>
      /urban area|metropolitan area|built-up area|county borough|city region/i.test(name as string),
    );
    expect(bad).toEqual([]);
  });
});
