import type { MapTrip, Pin } from "../pins";

// A compared place's pin: round, at the position the comparison card carries. (Photo pins wait for
// `[165]`, the real photo source.)
export type ComparePin = Pin & { kind: "compare"; chosen: boolean };

/**
 * One round pin for each compared place that has a position. A place with none gets no pin, never
 * one at 0, 0. The chosen place already has the map widget's centre pin when `hasCentre` is true,
 * so it is not drawn twice.
 */
export function comparePinsOf(trip: MapTrip, hasCentre: boolean): ComparePin[] {
  const chosen = trip.chosen_place ?? trip.comparison?.chosen_place ?? null;
  return (trip.comparison?.cards ?? []).flatMap((card) => {
    const position = card.position;
    if (!position || !Number.isFinite(position.lat) || !Number.isFinite(position.lon)) return [];
    const isChosen = chosen !== null && card.place === chosen;
    if (isChosen && hasCentre) return [];
    return [
      {
        id: `compare-${card.place}`,
        kind: "compare" as const,
        name: card.place,
        lat: position.lat,
        lon: position.lon,
        chosen: isChosen,
      },
    ];
  });
}
