import type { components } from "@/lib/api/schema";

import type { Pin } from "../pins";
import type { GeoPoint } from "./arcs";

type Day = components["schemas"]["ItineraryDay"];

// A stop with a position, numbered as the panel's list numbers it (its place in the day's list,
// from 1), so the map's number and the list's number are the same stop.
export type NumberedStop = { number: number; name: string; lat: number; lon: number };

export type DayRoute = {
  day: number;
  stops: NumberedStop[];
  // The stops' positions in list order; null when fewer than two stops have one.
  line: GeoPoint[] | null;
  // The stops the map does not draw, each with the reason, in words.
  notOnMap: string[];
};

/**
 * Each day's numbered stops and route line, from the stops' own positions. A stop with no
 * position is never pinned and never put at 0, 0: it is listed in `notOnMap` (decision 0011,
 * rule 4). A day with fewer than two positioned stops has no line.
 */
export function dayRoutes(days: Day[]): DayRoute[] {
  return days.map((day) => {
    const stops: NumberedStop[] = [];
    const notOnMap: string[] = [];
    (day.stops ?? []).forEach((stop, index) => {
      const position = stop.position;
      if (position && Number.isFinite(position.lat) && Number.isFinite(position.lon)) {
        stops.push({ number: index + 1, name: stop.name, lat: position.lat, lon: position.lon });
      } else {
        notOnMap.push(
          `${stop.name}. Not on the map: ${
            stop.kind === "walk"
              ? "this stop has no single position"
              : "Layover has no position for this stop"
          }`,
        );
      }
    });
    return {
      day: day.day_number,
      stops,
      line: stops.length >= 2 ? stops.map(({ lat, lon }) => ({ lat, lon })) : null,
      notOnMap,
    };
  });
}

/** Every pinned stop of every day, as pins for the camera to frame (never drawn as pins). */
export function dayStopPins(routes: DayRoute[]): Pin[] {
  return routes.flatMap((route) =>
    route.stops.map((stop): Pin => ({
      id: `day-${route.day}-${stop.number}`,
      kind: "day",
      name: stop.name,
      lat: stop.lat,
      lon: stop.lon,
    })),
  );
}

/**
 * The one day the map draws: the first day with a pinned stop. Two days drawn together would show
 * the same numbers twice (1, 2, 1, 2) with nothing to tell them apart, so the map shows one day and
 * the panel keeps every day as text (agent's call, register 14 Dec 2026).
 */
export function shownRoute(routes: DayRoute[]): DayRoute | null {
  return routes.find((route) => route.stops.length > 0) ?? null;
}
