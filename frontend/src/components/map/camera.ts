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

// How close the map looks at the trip's place. A town is drawn as close as Explore draws one.
export const TOWN_ZOOM = EXPLORE_PLACE_ZOOM;
// An island is drawn from further out, so the whole of it shows (spec 6b.6). Layover holds a point
// for each island, not its outline, so the camera holds an area around the point, wide and tall
// enough for the large islands on the list (checked on the map at 390, 768, 1024 and 1440 px), and
// works out the zoom from the free map area. It never goes closer than ISLAND_ZOOM.
export const ISLAND_SPAN_M = { width: 360_000, height: 300_000 };
export const ISLAND_ZOOM = 6.5;
// Under a full sheet almost no map is left: the camera stops moving out here.
// Low enough for the strip of map a phone on its side leaves above the sheet.
const MIN_ISLAND_ZOOM = 2;
// MapLibre's world is 512 px wide at zoom 0 and doubles with each zoom
// (https://github.com/maplibre/maplibre-gl-js/blob/main/src/camera/projected_camera.ts); 40,075,016.686 m
// is the equator on the WGS 84 ellipsoid, the one web maps use.
const EQUATOR_M = 40_075_016.686;
const TILE_PX = 512;

/** The part of the map that nothing floats over, in pixels. */
export type FreeArea = { width: number; height: number };

function islandZoom(lat: number, free?: FreeArea): number {
  // Before the map has a size (or in a browser that gives none), the closest island view.
  if (!free || free.width <= 0 || free.height <= 0) return ISLAND_ZOOM;
  const metresPerPixel = Math.max(
    ISLAND_SPAN_M.width / free.width,
    ISLAND_SPAN_M.height / free.height,
  );
  const atZoom0 = (EQUATOR_M * Math.cos((lat * Math.PI) / 180)) / TILE_PX;
  return Math.min(ISLAND_ZOOM, Math.max(MIN_ISLAND_ZOOM, Math.log2(atZoom0 / metresPerPixel)));
}

// The part of the trip's place the camera reads.
export type CameraPlace = {
  id: string;
  kind: string;
  position: { lat: number; lon: number } | null;
};

/** Where the camera looks for the trip's place: null when the place has no position. */
export function placeTarget(place: CameraPlace, free?: FreeArea): CameraTarget | null {
  if (!place.position) return null;
  const { lat, lon } = place.position;
  return { center: [lon, lat], zoom: place.kind === "island" ? islandZoom(lat, free) : TOWN_ZOOM };
}
