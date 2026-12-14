import type { LngLatBoundsLike, Map } from "maplibre-gl";

export type Padding = { top?: number; right?: number; bottom?: number; left?: number };
export type CameraTarget =
  | { center: [number, number]; zoom?: number }
  | { bounds: LngLatBoundsLike };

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
