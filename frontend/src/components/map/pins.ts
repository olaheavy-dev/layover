import type { Trip } from "@/lib/samples";

// The parts of a trip the map reads. The comparison, the chosen place and the days are optional,
// so a page that has only the map widget (a working trip so far) still gives a map.
export type MapTrip = Pick<Trip, "place_widgets"> &
  Partial<Pick<Trip, "comparison" | "chosen_place" | "days">>;

// `centre`, `hotel` and `stop` are the pins of the `map` widget. `airport`, `compare` and `day` are
// the ends of the flight arcs, the compared places and the days' stops: they are never drawn as
// these pins (the marks draw them), but the camera frames them so the marks are in view.
export type Pin = {
  id: string;
  kind: "centre" | "hotel" | "stop" | "airport" | "compare" | "day" | "dining" | "sight" | "event";
  name: string;
  lat: number;
  lon: number;
};

type Place = { name: string; lat?: number | null; lon?: number | null };

function pinOf(id: string, kind: Pin["kind"], place: Place | null | undefined): Pin[] {
  // A place with no usable position is left off the map: it is never drawn at 0, 0
  // (decision 0011, rule 4: missing data is never shown as a value).
  if (!place || !Number.isFinite(place.lat) || !Number.isFinite(place.lon)) return [];
  return [{ id, kind, name: place.name, lat: place.lat as number, lon: place.lon as number }];
}

/**
 * The map pins of a trip: the chosen place, the hotel and the stops of its `map` widget, in that
 * order. Only the widget's own positions are read; there is no other source of a position.
 */
export function pinsOf(trip: Pick<Trip, "place_widgets">): Pin[] {
  const widget = trip.place_widgets.find((w) => w.kind === "map");
  if (!widget || widget.kind !== "map") return [];
  return [
    ...pinOf("centre", "centre", widget.centre),
    ...pinOf("hotel", "hotel", widget.hotel),
    ...(widget.stops ?? []).flatMap((stop, index) => pinOf(`stop-${index}`, "stop", stop)),
  ];
}

/** The box that holds every pin, `[[west, south], [east, north]]`; null when there are none. */
export function boundsOf(pins: Pin[]): [[number, number], [number, number]] | null {
  if (pins.length === 0) return null;
  const lons = pins.map((pin) => pin.lon);
  const lats = pins.map((pin) => pin.lat);
  return [
    [Math.min(...lons), Math.min(...lats)],
    [Math.max(...lons), Math.max(...lats)],
  ];
}

/**
 * `bounds` with room around it, a tenth of its width and height on each side, so a mark on the
 * edge of the box (an airport, a compared place) is drawn whole and not cut by the map's edge.
 */
export function withRoom(
  bounds: [[number, number], [number, number]],
): [[number, number], [number, number]] {
  const [[west, south], [east, north]] = bounds;
  const lon = (east - west) * 0.1;
  const lat = (north - south) * 0.1;
  return [
    [west - lon, south - lat],
    [east + lon, north + lat],
  ];
}

/** The pins that need room round the box: the marks, not the place and hotel pins of the map widget. */
export function boundsWithMarks(pins: Pin[]): [[number, number], [number, number]] | null {
  const box = boundsOf(pins);
  if (!box) return null;
  return pins.some((pin) => pin.kind === "airport" || pin.kind === "compare" || pin.kind === "day")
    ? withRoom(box)
    : box;
}
