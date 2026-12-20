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
  it("the limit is the owner's 50 km", () => {
    // Source: #383, "Widen to 50 km (Recommended)", answered 20 Dec 2026 (decisions register).
    expect(NEAR_ME_MAX_KM).toBe(50);
  });

  it("finds a town about 40 km away", () => {
    // Working (haversine, R = 6371.0088 km, the IUGG radius in nearestTown.ts): town at (0, 0), point
    // at (0.2, 0.3) degrees. 1) Δφ = 0.2° = 0.0034907 rad, Δλ = 0.3° = 0.0052360 rad.
    // 2) sin²(Δφ/2) = sin²(0.0017453) = 3.0462e-6. 3) cos φ1 × cos φ2 = 1 × cos(0.2°) = 0.9999939.
    // 4) sin²(Δλ/2) = sin²(0.0026180) = 6.8539e-6, times 0.9999939 = 6.8539e-6.
    // 5) h = 3.0462e-6 + 6.8539e-6 = 9.9000e-6. 6) d = 2R × asin(√h) = 12742.0176 × asin(0.0031464)
    // = 12742.0176 × 0.0031464 = 40.09 km, under 50 (and over the old 25).
    // Source: the haversine formula; the owner's limit of 50 km (#383).
    const town = uk("Listed", 0);
    const point = { lat: 0.2, lon: 0.3 };
    expect(distanceKm(point, { lat: 0, lon: 0 })).toBeCloseTo(40.09, 1);
    expect(nearestTown(point.lat, point.lon, [town], BOX)).toEqual({
      kind: "town",
      name: "Listed",
    });
  });

  it("finds none about 91 km away", () => {
    // Working (haversine, R = 6371.0088 km): town at (0, 0), point at (0.45, 0.68) degrees.
    // 1) Δφ = 0.45° = 0.0078540 rad, Δλ = 0.68° = 0.0118682 rad. 2) sin²(Δφ/2) = sin²(0.0039270)
    // = 1.5421e-5. 3) cos(0.45°) = 0.9999692. 4) sin²(Δλ/2) = sin²(0.0059341) = 3.5213e-5, times
    // 0.9999692 = 3.5212e-5. 5) h = 1.5421e-5 + 3.5212e-5 = 5.0633e-5. 6) d = 12742.0176 ×
    // asin(0.0071157) = 12742.0176 × 0.0071158 = 90.67 km, over 50.
    // Source: the haversine formula; the owner's limit of 50 km (#383).
    const point = { lat: 0.45, lon: 0.68 };
    expect(distanceKm(point, { lat: 0, lon: 0 })).toBeCloseTo(90.67, 1);
    expect(nearestTown(point.lat, point.lon, [uk("Listed", 0)], BOX)).toEqual({ kind: "none" });
  });

  it("the limit is inclusive: a town exactly at the limit is found, one just over is not", () => {
    // nearestTown refuses a town only when its distance is greater than the limit (km > maxKm), so a
    // distance equal to the limit is found.
    // Working (equator, d = R × Δλ): 0.449° east is 6371.0088 × 0.449 × π / 180 = 49.9266 km, under
    // 50, so found; 0.45° east is 6371.0088 × 0.45 × π / 180 = 50.0378 km, over 50, so none. For the
    // equal case the limit is passed as the town's own distance, which must still be found.
    // Source: the haversine formula on the equator, as above; the owner's limit of 50 km (#383).
    expect(nearestTown(0, 0, [uk("Inside", 0.449)], BOX)).toEqual({ kind: "town", name: "Inside" });
    expect(nearestTown(0, 0, [uk("Outside", 0.45)], BOX)).toEqual({ kind: "none" });
    const edge = distanceKm({ lat: 0, lon: 0 }, { lat: 0, lon: 0.45 });
    expect(nearestTown(0, 0, [uk("Edge", 0.45)], BOX, edge)).toEqual({
      kind: "town",
      name: "Edge",
    });
  });

  it("picks the closer of two UK towns", () => {
    // Working: from (0, 0), a town 0.1° east is 6371.0088 × 0.1 × π / 180 = 11.1195 km away and one
    // 0.2° east is 22.2390 km away; both are within 50 km, so the nearer one wins.
    // Source: the haversine formula on the equator, as above.
    const towns = [uk("Farther", 0.2), uk("Nearer", 0.1)];
    expect(nearestTown(0, 0, towns, BOX)).toEqual({ kind: "town", name: "Nearer" });
  });

  it("a UK town 0.5° away is too far at 50 km", () => {
    // Working: 6371.0088 × 0.5 × π / 180 = 55.5975 km, which is more than 50 km.
    // Source: the haversine formula on the equator, as above.
    expect(nearestTown(0, 0, [uk("Far", 0.5)], BOX)).toEqual({ kind: "none" });
  });

  it("the nearest row abroad means abroad", () => {
    // Working: the abroad row is 0.1° (11.1195 km) away and the UK row 0.2° (22.2390 km): the
    // nearest is the abroad one, so the traveller is abroad even though a UK town is within 50 km.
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
