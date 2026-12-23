import type { LngLatBoundsLike, Map } from "maplibre-gl";

import { EXPLORE_PLACE_ZOOM } from "./mapConfig";

export type Padding = { top?: number; right?: number; bottom?: number; left?: number };
export type CameraTarget =
  { center: [number, number]; zoom?: number } | { bounds: LngLatBoundsLike };

/**
 * Moves the camera with a glide. `essential` is never set, so a visitor who asked for reduced
 * motion gets a jump instead (MapLibre docs, `AnimationOptions.essential`).
 * `padding` keeps the target clear of whatever floats over the map (the panel, the sheet).
 */
export function cameraTo(
  map: Pick<Map, "flyTo" | "fitBounds">,
  target: CameraTarget,
  { padding = {} }: { padding?: Padding } = {},
): void {
  const full = { top: 0, right: 0, bottom: 0, left: 0, ...padding };
  if ("bounds" in target) {
    map.fitBounds(target.bounds, { padding: full, maxZoom: 14 });
  } else {
    map.flyTo({ center: target.center, zoom: target.zoom, padding: full });
  }
}

// How close the map looks at the trip's place. An island gets the wider view, so the whole island
// shows (spec 6b.6). At zoom 6.5 a wide screen's map holds the
// largest islands on Layover's list; a town is drawn as close as Explore draws one.
export const TOWN_ZOOM = EXPLORE_PLACE_ZOOM;
export const ISLAND_ZOOM = 6.5;
// A phone's map is about 390 px wide: at 6.5 it would cut off Sicily (about 290 km across), so a
// phone looks from further out, about 430 km across.
export const PHONE_ISLAND_ZOOM = 5.75;
const PHONE_QUERY = "(max-width: 639px)";
const onPhone = () =>
  typeof window !== "undefined" &&
  typeof window.matchMedia === "function" &&
  window.matchMedia(PHONE_QUERY).matches;

// The part of the trip's place the camera reads.
export type CameraPlace = {
  id: string;
  kind: string;
  position: { lat: number; lon: number } | null;
};

/** Where the camera looks for the trip's place: null when the place has no position. */
export function placeTarget(place: CameraPlace): CameraTarget | null {
  if (!place.position) return null;
  return {
    center: [place.position.lon, place.position.lat],
    zoom: place.kind !== "island" ? TOWN_ZOOM : onPhone() ? PHONE_ISLAND_ZOOM : ISLAND_ZOOM,
  };
}
