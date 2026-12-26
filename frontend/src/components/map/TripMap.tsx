"use client";

import type { IControl, Map, Marker } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";

import { BaseMap } from "./BaseMap";
import { cameraTo, placeTarget, type CameraPlace, type Padding } from "./camera";
import { arcEndPins, arcPoints, arcsOf } from "./marks/arcs";
import { captionsFor } from "./marks/captions";
import { comparePinsOf } from "./marks/compare";
import {
  comparePinElement,
  planeElement,
  PLANE_LIFT_PX,
  PLANE_NOSE_DEGREES,
  stopPinElement,
} from "./marks/elements";
import { planeFrames, shouldFly, type Frame } from "./marks/plane";
import { dayRoutes, dayStopPins, shownRoute } from "./marks/routes";
import { FAINT_ARC_OPACITY, MARK_INK, MARK_PAPER, WELCOME_BOUNDS } from "./mapConfig";
import type { MapStatus } from "./mapStatus";
import { boundsWithMarks, pinsOf, type MapTrip, type Pin } from "./pins";

// The trip page's live map (Page 2 review): the Liberty core from `BaseMap`, the chosen place and
// the hotel as pins, and the camera framed on them, kept clear of the floating panel or the sheet
// through `padding`. A trip with no positions shows the Europe view and no pins. The pins are
// decorative (`aria-hidden`): the places are listed in the trip panel, and if the map cannot load
// they are listed here too, so nothing is lost.
//
// The marks (G2d) come from the contract's own positions and are drawn once the map has loaded: the
// flight arcs (a symbol, with the plane flying once on the chosen one), round pins for the compared
// places, and each day's numbered stops joined by a line, with the captions beside the credit. The
// same facts are given as text in the trip panel, so the map never holds anything the panel does not.
// Docs: https://maplibre.org/maplibre-gl-js/docs/API/classes/Marker/ (markers),
// https://maplibre.org/maplibre-gl-js/docs/API/classes/Map/#addsource (GeoJSON lines),
// https://maplibre.org/maplibre-gl-js/docs/API/interfaces/IControl/ (the captions)
function pinElement(pin: Pin, labelled = false): HTMLElement {
  const dot = document.createElement("div");
  dot.className = "size-4 rounded-full border-2 shadow-(--shadow-md)";
  // The map is Liberty in both themes, so the pin's ink does not follow the theme (mapConfig.ts).
  dot.style.background = MARK_INK;
  dot.style.borderColor = MARK_PAPER;
  dot.setAttribute("aria-hidden", "true");
  dot.dataset.pin = pin.kind;
  if (!labelled) return dot;
  // The shared banner names its hotel under the pin. The label is in the element's own flow (not
  // absolute), so it never makes a box wider than its parent; the marker is anchored on the dot.
  const element = document.createElement("div");
  element.setAttribute("aria-hidden", "true");
  element.dataset.pin = pin.kind;
  element.className = "flex w-max flex-col items-center";
  const label = document.createElement("span");
  label.textContent = pin.name;
  label.className = "mt-4 rounded-sm px-1.5 text-xs font-semibold whitespace-nowrap";
  label.style.background = MARK_PAPER;
  label.style.color = MARK_INK;
  element.append(dot, label);
  return element;
}

export function TripMap({
  trip,
  place,
  padding,
  frame,
  onPan,
  onOverlayHeight,
  variant = "panel",
  placesLabel = "Places from your trip",
  className = "",
}: {
  trip: MapTrip;
  // A working trip's place (spec 6b.6). The camera looks at it, and moves there when it changes,
  // even if the traveller has moved the map: a yes is their own choice, not new content. A place
  // with no position keeps the view as it is.
  place?: CameraPlace | null;
  padding: Padding;
  // The pins to frame, chosen by the traveller's reading (`followTarget`). Without it the camera
  // frames every pin. Once given, new places in `trip` do not move the camera.
  // `seq` counts the traveller's requests: a new number refits the camera, even to the same pins,
  // and lifts the pause a pan by hand started.
  frame?: { pins: Pin[]; seq: number } | null;
  // Called when the traveller drags the map by hand.
  onPan?: () => void;
  // Called with the height of the controls in the bottom right (the caption and the credit), so the
  // page can keep room for them above the phone sheet. The camera keeps clear of them too.
  onOverlayHeight?: (height: number) => void;
  // "banner" is the shared trip's masthead map (Page 3): fixed, not for moving, fitted to the hotel
  // and the stops of the day that is drawn, with no flight arcs and no compared places. Its places
  // are listed in the page's Stay and Days sections.
  variant?: "panel" | "banner";
  // The accessible name of the list of places shown when the map fails. The caller says whose trip
  // it is: the visitor's own by default, the sample trip or someone else's trip otherwise.
  placesLabel?: string;
  className?: string;
}) {
  const banner = variant === "banner";
  const pins = useMemo(
    () => (banner ? pinsOf(trip).filter((pin) => pin.kind === "hotel") : pinsOf(trip)),
    [trip, banner],
  );
  // The banner draws only the chosen flight arc, the home-airport rule of 29 Nov 2026 (owner's answer,
  // 15 Dec 2026: "Arc, framed on the city"): the camera stays on the city, so the arc's far end is
  // not framed. The faint and dashed arcs of the compared places are the panel's, not the banner's.
  const arcs = useMemo(
    () => (banner ? arcsOf(trip).filter((arc) => arc.style === "solid") : arcsOf(trip)),
    [trip, banner],
  );
  // The map draws one day's route (the first with a pinned stop), so no two days share numbers on
  // it; the panel lists every day as text.
  const routes = useMemo(() => {
    const shown = shownRoute(dayRoutes(trip.days ?? []));
    return shown ? [shown] : [];
  }, [trip]);
  const comparePins = useMemo(
    () =>
      banner
        ? []
        : comparePinsOf(
            trip,
            pins.some((pin) => pin.kind === "centre"),
          ),
    [trip, pins, banner],
  );
  // The banner's camera frames the hotel and the drawn day's stops.
  const stopPins = useMemo(() => (banner ? dayStopPins(routes) : []), [banner, routes]);
  // With no section chosen the camera frames the places and the ends of the arcs, so the arc is in view.
  const allBounds = useMemo(
    () =>
      boundsWithMarks([
        ...pins,
        // The banner's camera is fitted to the city: it frames the arrival airport, the arc's near
        // end, so the arc enters the view, but not the far end (the home airport).
        ...(banner
          ? arcs.map((arc): Pin => ({
              id: `arrival-${arc.id}`,
              kind: "airport",
              name: `To ${arc.place}`,
              lat: arc.to.lat,
              lon: arc.to.lon,
            }))
          : arcEndPins(arcs)),
        ...comparePins,
        ...stopPins,
      ]),
    [pins, arcs, comparePins, stopPins, banner],
  );
  // What the camera frames: the followed pins when there are some, otherwise every pin.
  const framed = useMemo(
    () => (frame && frame.pins.length > 0 ? boundsWithMarks(frame.pins) : null),
    [frame],
  );
  const seq = frame?.seq ?? 0;
  const bounds = framed ?? allBounds;
  const boundsKey = JSON.stringify(bounds);
  const placeId = place?.id ?? null;
  const target = place ? placeTarget(place) : null;
  const placeKey = JSON.stringify([placeId, target]);
  const [status, setStatus] = useState<MapStatus>("loading");
  const mapRef = useRef<Map | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  // Counts the map's changes of size: an island's zoom comes from the size, so it is framed again,
  // as is a map that had no room to frame into.
  const [resizes, setResizes] = useState(0);
  // The height of the caption and the credit in the bottom right. The camera keeps clear of them
  // as well as of the panel or the sheet, so a pin or the plane is never under them.
  const [overlay, setOverlay] = useState(0);
  const framing = useMemo(
    () => (overlay > 0 ? { ...padding, bottom: (padding.bottom ?? 0) + overlay } : padding),
    [padding, overlay],
  );
  const latest = useRef({ bounds, place, padding: framing, onPan });
  useEffect(() => {
    latest.current = { bounds, place, padding: framing, onPan };
  });
  const overlayCallback = useRef(onOverlayHeight);
  useEffect(() => {
    overlayCallback.current = onOverlayHeight;
  });
  useEffect(() => {
    const controls = rootRef.current?.querySelector<HTMLElement>(".maplibregl-ctrl-bottom-right");
    if (!ready || !controls) return;
    const measure = () => {
      setOverlay(controls.offsetHeight);
      overlayCallback.current?.(controls.offsetHeight);
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(controls);
    return () => observer.disconnect();
  }, [ready]);

  // The pins, drawn once the map has loaded and redrawn when the places change.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    let cancelled = false;
    const markers: Marker[] = [];
    void import("maplibre-gl").then(({ Marker: MapMarker }) => {
      if (cancelled) return;
      for (const pin of pins) {
        const labelled = banner && pin.kind === "hotel";
        markers.push(
          new MapMarker({
            element: pinElement(pin, labelled),
            // The labelled pin is a dot with its name under it: the dot's centre is the place.
            ...(labelled ? { anchor: "top" as const, offset: [0, -8] as [number, number] } : {}),
          })
            .setLngLat([pin.lon, pin.lat])
            .addTo(map),
        );
      }
    });
    return () => {
      cancelled = true;
      for (const marker of markers) marker.remove();
    };
  }, [ready, pins, banner]);

  // The marks, drawn once the map has loaded and redrawn when the trip's marks change.
  useEffect(() => {
    const map = mapRef.current;
    const root = rootRef.current;
    if (!ready || !map || !root) return;
    let cancelled = false;
    let cleanup = () => {};
    void import("maplibre-gl").then(({ Marker: MapMarker }) => {
      if (cancelled) return;
      cleanup = drawMarks(map, MapMarker, { arcs, routes, comparePins, plane: !banner }, root);
    });
    return () => {
      cancelled = true;
      cleanup();
    };
  }, [ready, arcs, routes, comparePins, banner]);

  // The camera follows the panel: a new padding or new places frame the pins again, and so does
  // each new request from the traveller (`seq`). After a pan by hand the view is the traveller's:
  // a new padding is applied without moving it, until the next request.
  const padKey = JSON.stringify(framing);
  const panned = useRef(false);
  // The last framing found no room, so the next size is framed.
  const unframed = useRef(false);
  const lastSeq = useRef(seq);
  const lastPlace = useRef(placeId);
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    if (lastSeq.current !== seq || lastPlace.current !== placeId) {
      lastSeq.current = seq;
      lastPlace.current = placeId;
      panned.current = false;
    }
    const chosen = latest.current.place;
    const box = rootRef.current;
    const { top = 0, right = 0, bottom = 0, left = 0 } = latest.current.padding;
    const free = box
      ? { width: box.clientWidth - left - right, height: box.clientHeight - top - bottom }
      : undefined;
    const toPlace = chosen ? placeTarget(chosen, free) : null;
    // The sheet and the caption can cover all of a short window's map, and framing into no room
    // gives MapLibre a camera of NaN, which crashes the page. A box with no size (the map's tab is
    // not open) says nothing about the room, so it is left as it was.
    unframed.current =
      box !== null &&
      box.clientWidth > 0 &&
      box.clientHeight > 0 &&
      (box.clientWidth - left - right <= 0 || box.clientHeight - top - bottom <= 0);
    // The padding is cleared, not kept: MapLibre adds the map's own padding to the next framing's.
    if (unframed.current) {
      map.setPadding({ top: 0, right: 0, bottom: 0, left: 0 });
      return;
    }
    // A place with no position: only the padding is applied, so the view stays.
    if (panned.current || (chosen && !toPlace)) {
      map.setPadding({ top: 0, right: 0, bottom: 0, left: 0, ...latest.current.padding });
      return;
    }
    cameraTo(map, toPlace ?? { bounds: latest.current.bounds ?? WELCOME_BOUNDS }, {
      padding: latest.current.padding,
    });
  }, [ready, padKey, boundsKey, seq, placeId, placeKey, resizes]);

  return (
    <div ref={rootRef} className={`relative ${className}`}>
      <BaseMap
        className="size-full"
        label={
          banner
            ? "Map of the hotel and the first day's stops. The places are listed below."
            : "Map of your trip. The places are listed in the trip panel."
        }
        decorative={banner}
        options={{
          ...(target && "center" in target
            ? { center: target.center, zoom: target.zoom }
            : {
                bounds: bounds ?? WELCOME_BOUNDS,
                fitBoundsOptions: {
                  padding: { top: 0, right: 0, bottom: 0, left: 0, ...padding },
                  maxZoom: 14,
                },
              }),
          ...(banner
            ? { interactive: false }
            : {
                interactive: true,
                cooperativeGestures: true,
                keyboard: true,
                dragRotate: false,
                pitchWithRotate: false,
              }),
        }}
        onReady={(map) => {
          mapRef.current = map;
          // `dragstart` is fired only by the traveller's own drag, never by the camera's moves.
          map.on("dragstart", () => {
            panned.current = true;
            latest.current.onPan?.();
          });
          map.on("resize", () => {
            if (latest.current.place?.kind === "island" || unframed.current) {
              setResizes((count) => count + 1);
            }
          });
          setReady(true);
        }}
        onStatus={(next) => {
          setStatus(next);
          if (next === "failed") {
            mapRef.current = null;
            setReady(false);
          }
        }}
      />
      {status === "failed" && pins.length > 0 ? (
        <ul
          aria-label={placesLabel}
          // Beyond the panel's clearance, so the floating panel never covers it.
          style={{ left: `${(padding.left ?? 0) + 12}px` }}
          className="bg-bg-secondary text-text-primary border-border-primary absolute top-3 z-10 max-w-[calc(100%-1.5rem)] rounded-md border px-3 py-2 text-sm"
        >
          {pins.map((pin) => (
            <li key={pin.id}>{pin.name}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

type Marks = {
  arcs: ReturnType<typeof arcsOf>;
  routes: ReturnType<typeof dayRoutes>;
  comparePins: ReturnType<typeof comparePinsOf>;
  // The plane flies once on the panel's map; the fixed banner has none.
  plane: boolean;
};

const reducedMotion = () =>
  typeof window.matchMedia === "function" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// One flight for each arc over the map's life, however often the marks are redrawn.
const flownArcs = new WeakMap<Map, Set<string>>();

// The caption beside the credit: a MapLibre control in the bottom right, placed above MapLibre's
// own credit (a bottom control is added before the ones already there), so it follows the credit
// above the phone sheet and is never covered.
class CaptionControl implements IControl {
  private element: HTMLElement | null = null;
  constructor(private readonly captions: string[]) {}
  onAdd(): HTMLElement {
    const element = document.createElement("p");
    element.className = "maplibregl-ctrl";
    element.dataset.mapCaption = "";
    element.textContent = this.captions.join(" · ");
    this.element = element;
    return element;
  }
  onRemove(): void {
    this.element?.remove();
    this.element = null;
  }
}

// Draws the marks and returns the function that takes them down. A map that failed has already been
// removed by then, so taking the marks off it is allowed to find nothing there.
function drawMarks(
  map: Map,
  MapMarker: typeof Marker,
  { arcs, routes, comparePins, plane: withPlane }: Marks,
  root: HTMLElement,
): () => void {
  const markers: Marker[] = [];
  const layers: string[] = [];
  const sources: string[] = [];
  let frameRequest = 0;
  let stopWaiting = () => {};
  let caption: CaptionControl | null = null;

  const addLine = (
    source: string,
    features: { coordinates: [number, number][]; style: string }[],
    layer: string,
    paint: Record<string, unknown>,
    filterStyle?: string,
  ) => {
    if (!map.getSource(source)) {
      map.addSource(source, {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: features.map((feature) => ({
            type: "Feature",
            properties: { style: feature.style },
            geometry: { type: "LineString", coordinates: feature.coordinates },
          })),
        },
      });
      sources.push(source);
    }
    map.addLayer({
      id: layer,
      type: "line",
      source,
      ...(filterStyle ? { filter: ["==", ["get", "style"], filterStyle] } : {}),
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": MARK_INK, ...paint },
    });
    layers.push(layer);
  };

  const arcFeatures = arcs.map((arc) => ({
    style: arc.style,
    coordinates: arcPoints(arc).map((point): [number, number] => [point.lon, point.lat]),
  }));
  if (arcs.length > 0) {
    addLine("layover-arcs", arcFeatures, "layover-arcs-solid", { "line-width": 3 }, "solid");
    addLine(
      "layover-arcs",
      arcFeatures,
      "layover-arcs-faint",
      { "line-width": 2, "line-opacity": FAINT_ARC_OPACITY },
      "faint",
    );
    addLine(
      "layover-arcs",
      arcFeatures,
      "layover-arcs-dashed",
      { "line-width": 2, "line-dasharray": [2, 2] },
      "dashed",
    );
  }
  const lines = routes.flatMap((route) =>
    route.line
      ? [{ style: "route", coordinates: route.line.map((p): [number, number] => [p.lon, p.lat]) }]
      : [],
  );
  if (lines.length > 0)
    addLine("layover-routes", lines, "layover-routes-line", { "line-width": 2.5 });

  for (const pin of comparePins) {
    markers.push(
      new MapMarker({ element: comparePinElement(pin) }).setLngLat([pin.lon, pin.lat]).addTo(map),
    );
  }
  for (const route of routes) {
    for (const stop of route.stops) {
      markers.push(
        new MapMarker({ element: stopPinElement(stop.number) })
          .setLngLat([stop.lon, stop.lat])
          .addTo(map),
      );
    }
  }

  // The plane flies once along the chosen arc, then rests at its end. Under reduced motion, or on a
  // redraw, it is simply at the end.
  const chosen = withPlane ? arcs.find((arc) => arc.style === "solid") : undefined;
  if (chosen) {
    const flown = flownArcs.get(map) ?? new Set<string>();
    flownArcs.set(map, flown);
    const reduce = reducedMotion();
    const frames = planeFrames(chosen, reduce);
    // `planeFrames` always gives at least the end frame.
    const first = frames[0] as Frame;
    const last = frames[frames.length - 1] as Frame;
    // Lifted above the point it flies to, so the chosen place's pin stays visible under it.
    const plane = new MapMarker({
      element: planeElement(),
      rotationAlignment: "map",
      offset: [0, -PLANE_LIFT_PX],
    });
    const place = (frame: Frame) =>
      plane
        .setLngLat([frame.position.lon, frame.position.lat])
        .setRotation(frame.bearing - PLANE_NOSE_DEGREES);
    markers.push(plane);
    // Each arc's plane flies the first time it is drawn on this map and never again (`shouldFly`
    // records that it has); a redraw puts it at the end.
    const flies = shouldFly(flown, chosen.id) && !reduce;
    if (flies) {
      place(first).addTo(map);
      const started = { at: 0 };
      const step = (now: number) => {
        const elapsed = now - started.at;
        const frame = frames.findLast((candidate) => candidate.atMs <= elapsed) ?? first;
        place(frame);
        if (frame !== last) frameRequest = requestAnimationFrame(step);
      };
      // The flight starts when the camera has stopped, so the plane is not carried off by the map
      // moving under it.
      const start = () => {
        started.at = performance.now();
        frameRequest = requestAnimationFrame(step);
      };
      if (map.isMoving()) {
        stopWaiting = () => map.off("moveend", start);
        map.once("moveend", start);
      } else {
        start();
      }
    } else {
      place(last).addTo(map);
    }
  }

  const captions = captionsFor(arcs, routes);
  if (captions.length > 0) {
    caption = new CaptionControl(captions);
    map.addControl(caption, "bottom-right");
  }

  // What the map really holds, read back from it, so a test can check the real map.
  root.dataset.markLayers = layers.filter((id) => map.getLayer(id)).join(" ");

  return () => {
    stopWaiting();
    cancelAnimationFrame(frameRequest);
    for (const marker of markers) marker.remove();
    delete root.dataset.markLayers;
    try {
      if (caption) map.removeControl(caption);
      for (const id of layers) if (map.getLayer(id)) map.removeLayer(id);
      for (const id of sources) if (map.getSource(id)) map.removeSource(id);
    } catch {
      // The map was taken down (it failed to load); there is nothing left to remove.
    }
  };
}
