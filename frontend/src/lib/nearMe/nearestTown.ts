// Which town on Layover's list is nearest to a position. It runs on the device: the position is an
// argument of one function call and is never kept, logged or sent anywhere.

export type Town = { name: string; lat: number; lon: number; uk: boolean };

export type Nearest = { kind: "town"; name: string } | { kind: "none" } | { kind: "abroad" };

// The mean Earth radius R1 in kilometres.
// Source: IUGG mean radius, H. Moritz, "Geodetic Reference System 1980", Journal of Geodesy 74 (2000).
export const EARTH_RADIUS_KM = 6371.0088;

// How far away the nearest UK town may be, in kilometres.
// Source: the owner's answer on #383, "Widen to 50 km (Recommended)", 20 Dec 2026 (decisions
// register); it replaced the 25 km of batch G Question 8.
export const NEAR_ME_MAX_KM = 50;

const toRadians = (degrees: number) => (degrees * Math.PI) / 180;

type Point = { lat: number; lon: number };

// The great-circle distance by the haversine formula.
export function distanceKm(a: Point, b: Point): number {
  const dLat = toRadians(b.lat - a.lat);
  const dLon = toRadians(b.lon - a.lon);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRadians(a.lat)) * Math.cos(toRadians(b.lat)) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.min(1, Math.sqrt(h)));
}

// Outside the box: abroad. Otherwise the nearest row decides: a row that is not in the UK means the
// traveller is abroad; a UK row farther than maxKm means no town is near; else that town. A linear
// scan is enough for about 1,200 rows.
export function nearestTown(
  lat: number,
  lon: number,
  towns: readonly Town[],
  box: readonly [number, number, number, number],
  maxKm: number = NEAR_ME_MAX_KM,
): Nearest {
  const [south, west, north, east] = box;
  if (lat < south || lat > north || lon < west || lon > east) return { kind: "abroad" };
  let best: Town | null = null;
  let bestKm = Infinity;
  for (const town of towns) {
    const km = distanceKm({ lat, lon }, town);
    if (km < bestKm) {
      best = town;
      bestKm = km;
    }
  }
  if (best === null) return { kind: "none" };
  if (!best.uk) return { kind: "abroad" };
  if (bestKm > maxKm) return { kind: "none" };
  return { kind: "town", name: best.name };
}
