import type { components } from "@/lib/api/schema";

import type { MapTrip, Pin } from "../pins";

export type GeoPoint = components["schemas"]["GeoPoint"];
type FlightRoute = components["schemas"]["FlightRoute"];

// How an arc is drawn. `solid` is the chosen place's flight; `faint` the others once a place is
// chosen; `dashed` every arc before a choice, so none looks preferred (information architecture,
// "The map for each section": equal weight before the pick).
export type ArcStyle = "solid" | "faint" | "dashed";

export type Arc = {
  id: string;
  // The place the flight goes to, and the airports in words, for the panel's text alternative.
  place: string;
  description: string;
  from: GeoPoint;
  to: GeoPoint;
  style: ArcStyle;
  // Which widget the route came from, so the panel can show that widget's own source labels.
  via: "comparison" | "fare";
};

const usable = (point: GeoPoint | null | undefined): point is GeoPoint =>
  !!point && Number.isFinite(point.lat) && Number.isFinite(point.lon);

function arcFor(
  place: string,
  route: FlightRoute | null | undefined,
  style: ArcStyle,
  via: Arc["via"],
): Arc | null {
  // A route is both airports or nothing; one with a missing position is never drawn at 0, 0
  // (decision 0011, rule 4).
  if (!route || !usable(route.origin.position) || !usable(route.destination.position)) return null;
  return {
    id: `arc-${place}`,
    place,
    description: `${route.origin.name} (${route.origin.iata}) to ${route.destination.name} (${route.destination.iata})`,
    from: { lat: route.origin.position.lat, lon: route.origin.position.lon },
    to: { lat: route.destination.position.lat, lon: route.destination.position.lon },
    style,
    via,
  };
}

/**
 * The flight arcs of a trip. Only the contract's own routes are read: each comparison card's
 * `route` and the chosen place's flight card. A `null` route gives no arc. After a place is chosen
 * its arc is solid and the others faint; before, every arc is dashed.
 */
export function arcsOf(trip: MapTrip): Arc[] {
  const chosen = trip.chosen_place ?? trip.comparison?.chosen_place ?? null;
  const arcs: Arc[] = [];
  for (const card of trip.comparison?.cards ?? []) {
    const style: ArcStyle = chosen === null ? "dashed" : card.place === chosen ? "solid" : "faint";
    const arc = arcFor(card.place, card.route, style, "comparison");
    if (arc) arcs.push(arc);
  }
  // The chosen place's flight card is the arc of the flight shown in the panel. A trip with no
  // comparison (a working trip that went straight to one place) draws it too.
  const fare = trip.place_widgets.find((widget) => widget.kind === "fare_card");
  if (fare && fare.kind === "fare_card" && (chosen !== null || arcs.length === 0)) {
    const place = chosen ?? fare.destination;
    // Before a place is chosen nothing is preferred: the arc is dashed, like the comparison's.
    const arc = arcFor(place, fare.route, chosen === null ? "dashed" : "solid", "fare");
    if (arc) {
      const at = arcs.findIndex((existing) => existing.id === arc.id);
      if (at >= 0) arcs[at] = arc;
      else arcs.push(arc);
    }
  }
  return arcs;
}

// How far the arc bulges, as a share of its length. The curve is a symbol, not the flight path.
const BULGE = 0.2;

function controlOf(arc: Arc): GeoPoint {
  const dLat = arc.to.lat - arc.from.lat;
  const dLon = arc.to.lon - arc.from.lon;
  const length = Math.hypot(dLat, dLon);
  // The left-hand normal of the line (lat, lon) is (-dLon, dLat); flip it to point north.
  let normalLat = length === 0 ? 0 : -dLon / length;
  let normalLon = length === 0 ? 0 : dLat / length;
  if (normalLat < 0 || (normalLat === 0 && normalLon < 0)) {
    normalLat = -normalLat;
    normalLon = -normalLon;
  }
  return {
    lat: (arc.from.lat + arc.to.lat) / 2 + normalLat * BULGE * length,
    lon: (arc.from.lon + arc.to.lon) / 2 + normalLon * BULGE * length,
  };
}

/**
 * The point `t` of the way along the arc (0 is the start, 1 the end), and the direction it runs
 * there as a step in (lat, lon). The curve is a quadratic Bézier whose control point is the middle
 * of the line pushed to the north by a fifth of its length (towards the east when the line runs
 * due north or south), so the arc is a curve on the map and never mistaken for a route: it is not
 * the great circle a plane flies.
 */
export function arcAt(arc: Arc, t: number): { point: GeoPoint; step: GeoPoint } {
  const c = controlOf(arc);
  const a = (1 - t) * (1 - t);
  const b = 2 * (1 - t) * t;
  const d = t * t;
  return {
    point: {
      lat: a * arc.from.lat + b * c.lat + d * arc.to.lat,
      lon: a * arc.from.lon + b * c.lon + d * arc.to.lon,
    },
    step: {
      lat: 2 * (1 - t) * (c.lat - arc.from.lat) + 2 * t * (arc.to.lat - c.lat),
      lon: 2 * (1 - t) * (c.lon - arc.from.lon) + 2 * t * (arc.to.lon - c.lon),
    },
  };
}

/** Points along the arc, `steps + 1` of them: the first is the start and the last the end. */
export function arcPoints(arc: Arc, steps = 48): GeoPoint[] {
  return Array.from({ length: steps + 1 }, (_, index) => arcAt(arc, index / steps).point);
}

/** Both ends of every arc, each place once, as pins for the camera to frame (never drawn as pins). */
export function arcEndPins(arcs: Arc[]): Pin[] {
  const seen = new Set<string>();
  const pins: Pin[] = [];
  for (const arc of arcs) {
    for (const [name, point] of [
      [`From ${arc.place}`, arc.from],
      [`To ${arc.place}`, arc.to],
    ] as const) {
      const key = `${point.lat},${point.lon}`;
      if (seen.has(key)) continue;
      seen.add(key);
      pins.push({ id: `airport-${key}`, kind: "airport", name, lat: point.lat, lon: point.lon });
    }
  }
  return pins;
}
