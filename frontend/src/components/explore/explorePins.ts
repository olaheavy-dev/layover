import type { Pin } from "@/components/map/pins";
import type { ExploreResult } from "@/lib/explore";

export type Filter = "all" | "events" | "dining" | "sights";

export const diningId = (osmId: string) => `dining:${osmId}`;
export const sightId = (osmId: string) => `sight:${osmId}`;

const usable = (p: { lat: number; lon: number }) =>
  Number.isFinite(p.lat) && Number.isFinite(p.lon);

/**
 * The pins of an answer for a filter. An item with no usable position gives no pin, never 0, 0
 * (decision 0011, rule 4). A section that failed has no items, so it gives no pins.
 */
export function explorePins(result: ExploreResult, filter: Filter): Pin[] {
  const pins: Pin[] = [];
  if (filter === "all" || filter === "dining") {
    for (const venue of result.dining.venues) {
      if (usable(venue.position)) {
        pins.push({
          id: diningId(venue.osm_id),
          kind: "dining",
          name: venue.name,
          lat: venue.position.lat,
          lon: venue.position.lon,
        });
      }
    }
  }
  if (filter === "all" || filter === "sights") {
    for (const sight of result.sights.sights) {
      if (usable(sight.position)) {
        pins.push({
          id: sightId(sight.osm_id),
          kind: "sight",
          name: sight.name,
          lat: sight.position.lat,
          lon: sight.position.lon,
        });
      }
    }
  }
  if ((filter === "all" || filter === "events") && result.events) {
    for (const event of result.events.events) {
      if (event.position && usable(event.position)) {
        pins.push({
          id: `event:${event.id}`,
          kind: "event",
          name: event.name,
          lat: event.position.lat,
          lon: event.position.lon,
        });
      }
    }
  }
  return pins;
}
