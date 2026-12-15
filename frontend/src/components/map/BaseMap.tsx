"use client";

import type { Map, MapOptions } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";

import { MapCredit } from "./MapCredit";
import {
  HIDDEN_LIBERTY_LAYERS,
  LIBERTY_STYLE_URL,
  MAP_FAILED_MESSAGE,
  hideLayers,
} from "./mapConfig";
import { watchMap, type MapStatus } from "./mapStatus";

// The map core every Layover map is built on: Liberty, its four hidden layers, the worker, the
// load states and the credit. A page passes only what is its own (the view, how it can be moved).
//
// maplibre-gl is imported inside the effect, so it never runs on the server (it needs the browser's
// WebGL) and is not in the page's first download. Docs: https://maplibre.org/maplibre-gl-js/docs/
export function BaseMap({
  options,
  onReady,
  onStatus,
  label,
  decorative = false,
  creditAt = "bottom",
  className = "",
}: {
  // Options for `new Map(...)`: the view and the interaction. Read once, when the map is made.
  options: Partial<MapOptions>;
  onReady?: (map: Map) => void;
  onStatus?: (status: MapStatus) => void;
  // The canvas's accessible name when the map can be used.
  label?: string;
  // A fixed map that only decorates the page is hidden from assistive technology.
  decorative?: boolean;
  // Where the credit sits: the bottom right, or the top right where a card fills the bottom.
  creditAt?: "bottom" | "top";
  className?: string;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<MapStatus>("loading");
  // The latest callbacks, so a parent's new function does not rebuild the map.
  const callbacks = useRef({ onReady, onStatus });
  useEffect(() => {
    callbacks.current = { onReady, onStatus };
  });
  const initial = useRef(options);

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    let cancelled = false;
    let map: Map | undefined;
    let stop: (() => void) | undefined;
    const update = (next: MapStatus) => {
      if (cancelled) return;
      setStatus(next);
      callbacks.current.onStatus?.(next);
      if (next === "failed") {
        // A failed map is taken down at once, so it holds no WebGL context.
        stop?.();
        map?.remove();
        map = undefined;
      }
    };
    void (async () => {
      try {
        const maplibre = await import("maplibre-gl");
        if (cancelled) return;
        // The worker comes from this site's own files (the CSP has `worker-src 'self'`). Next.js
        // 15 and later read this exact form (MapLibre docs, "Turbopack (Next.js)").
        maplibre.setWorkerUrl(
          new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString(),
        );
        map = new maplibre.Map({
          style: LIBERTY_STYLE_URL,
          // The credit is always shown in full, never folded behind a button (owner, 14 Dec 2026).
          attributionControl: { compact: false },
          ...initial.current,
          container: element,
        });
        if (label) map.getCanvas().setAttribute("aria-label", label);
        // A fixed map that only decorates is hidden from assistive technology, but only its
        // drawing: MapLibre's credit sits beside it in the same box, and its links must stay readable.
        if (decorative) map.getCanvasContainer().setAttribute("aria-hidden", "true");
        const loaded = map;
        loaded.on("load", () => {
          hideLayers(loaded, HIDDEN_LIBERTY_LAYERS);
          // What the map really hides, read back from it, so a test can check the real style.
          element.dataset.hiddenLayers = HIDDEN_LIBERTY_LAYERS.filter(
            (id) => loaded.getLayer(id) && loaded.getLayoutProperty(id, "visibility") === "none",
          ).join(" ");
          callbacks.current.onReady?.(loaded);
        });
        stop = watchMap(loaded, update);
      } catch {
        // No WebGL, or the library would not start.
        update("failed");
      }
    })();
    return () => {
      cancelled = true;
      stop?.();
      map?.remove();
    };
  }, [label, decorative]);

  return (
    <div className={`relative ${className}`} data-credit-at={creditAt}>
      {/* Only the drawing is hidden when the map is decorative; the credit and the failure message stay readable. */}
      <div className="absolute inset-0">
        {/* MapLibre sets this element to position: relative, so it fills its own wrapper by size. */}
        <div ref={container} className="size-full" />
      </div>
      {/* The failure message and the static credit share one column, the message above the credit, so
          the message never covers a credit that is taller than one line (a narrow card). The
          message is always in the page, so a screen reader hears the text when it changes; the
          column is only a drawn overlay while the map has not drawn. */}
      <div
        data-map-fallback={status === "ready" ? undefined : ""}
        className={
          status === "ready"
            ? "sr-only"
            : `bg-bg-tertiary absolute inset-0 flex flex-col items-end gap-2 p-3 ${
                creditAt === "top" ? "justify-start" : "justify-end"
              }`
        }
      >
        <p
          role="status"
          data-map-failure={status === "failed" ? "" : undefined}
          className={
            status === "failed" ? "text-text-secondary bg-bg-tertiary z-10 text-sm" : "sr-only"
          }
        >
          {status === "failed" ? MAP_FAILED_MESSAGE : ""}
        </p>
        {status === "ready" ? null : <MapCredit />}
      </div>
    </div>
  );
}
