import type { Map } from "maplibre-gl";

// The welcome page's map: OpenFreeMap's Liberty style, not recoloured, in both themes (owner,
// 29 Nov 2026, register). Every resource it loads is on https://tiles.openfreemap.org, which the
// CSP allows (src/lib/csp.ts).
export const LIBERTY_STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";

// Liberty's own points of interest and 3D buildings stay off, so only Layover's sourced marks
// show on a map (owner, 29 Nov 2026: "Hide them"). All four exist in the style fetched 14 Dec 2026.
export const HIDDEN_LIBERTY_LAYERS = ["poi_r1", "poi_r7", "poi_r20", "building-3d"] as const;

// The UK and Europe, as the approved 1440 px render frames it: [[west, south], [east, north]]
// in degrees (agent's call, register 14 Dec 2026).
export const WELCOME_BOUNDS: [[number, number], [number, number]] = [
  [-12, 34],
  [16, 59],
];

// The ink of the lines the map draws (arcs and day routes). The map is Liberty in both themes, so
// the ink does not change with the theme: it is the light theme's `--color-accent-primary`
// (tokens.css), which is 4.8:1 or more on Liberty's land and water.
export const MARK_INK = "#141416";

// A map that has not loaded after this long counts as failed (batch C register line, 9 Dec 2026).
export const MAP_LOAD_TIMEOUT_MS = 10_000;

// From this width the welcome map can be dragged and zoomed; below it the map is fixed and only
// decorative (owner, 14 Dec 2026: "Draggable on desktop"). It is the layout's `trip` breakpoint.
export const WIDE_MAP_MIN_WIDTH = "80rem";
// The same width as a media query, for code; the CSS uses the `trip:` variant (--breakpoint-trip: 80rem in globals.css).
export const WIDE_MAP_QUERY = `(min-width: ${WIDE_MAP_MIN_WIDTH})`;

// What the map says when it cannot be drawn.
export const MAP_FAILED_MESSAGE = "The map could not load.";

// The credit OpenFreeMap's own TileJSON gives (https://tiles.openfreemap.org/planet, read
// 14 Dec 2026), as links. Shown until the map has drawn, and whenever it has failed; once the map
// is drawn, MapLibre shows the same credit from the TileJSON itself (owner, 14 Dec 2026: the
// provider's own credit, in full at every width).
export const STATIC_MAP_CREDIT = {
  provider: { text: "OpenFreeMap", href: "https://openfreemap.org" },
  tiles: { text: "OpenMapTiles", href: "https://www.openmaptiles.org/" },
  data: { text: "OpenStreetMap", href: "https://www.openstreetmap.org/copyright" },
} as const;

/** Hides the layers the style has; one the style no longer has is skipped. */
export function hideLayers(
  map: Pick<Map, "getLayer" | "setLayoutProperty">,
  ids: readonly string[],
): void {
  for (const id of ids) {
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", "none");
  }
}
