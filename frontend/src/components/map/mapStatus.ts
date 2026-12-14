import type { Map } from "maplibre-gl";

import { MAP_LOAD_TIMEOUT_MS } from "./mapConfig";

export type MapStatus = "loading" | "ready" | "failed";

/**
 * Follows a map until it has drawn, and tells `set` what happened. It fails when the style cannot
 * load (an `error` before `load`), when no `load` comes within MAP_LOAD_TIMEOUT_MS, and when the
 * browser takes the WebGL context away. A tile that fails after the map has loaded is not a failure:
 * the rest of the map still works. Returns a function that stops listening.
 */
export function watchMap(map: Map, set: (status: MapStatus) => void): () => void {
  let settled = false;
  const finish = (status: MapStatus) => {
    if (settled && status !== "failed") return;
    settled = true;
    clearTimeout(timer);
    set(status);
  };
  const timer = setTimeout(() => finish("failed"), MAP_LOAD_TIMEOUT_MS);
  let loaded = false;
  map.on("load", () => {
    loaded = true;
    finish("ready");
  });
  map.on("error", () => {
    if (!loaded) finish("failed");
  });
  const canvas = map.getCanvas();
  const lost = () => finish("failed");
  canvas.addEventListener("webglcontextlost", lost);
  return () => {
    clearTimeout(timer);
    canvas.removeEventListener("webglcontextlost", lost);
  };
}
