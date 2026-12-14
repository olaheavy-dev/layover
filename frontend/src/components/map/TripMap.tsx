"use client";

import type { Map, Marker } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";

import type { Trip } from "@/lib/samples";

import { BaseMap } from "./BaseMap";
import { cameraTo, type Padding } from "./camera";
import { WELCOME_BOUNDS } from "./mapConfig";
import type { MapStatus } from "./mapStatus";
import { boundsOf, pinsOf, type Pin } from "./pins";

// The trip page's live map (Page 2 review): the Liberty core from `BaseMap`, the chosen place and
// the hotel as pins, and the camera framed on them, kept clear of the floating panel or the sheet
// through `padding`. A trip with no positions shows the Europe view and no pins. The pins are
// decorative (`aria-hidden`): the places are listed in the trip panel, and if the map cannot load
// they are listed here too, so nothing is lost.
// Docs: https://maplibre.org/maplibre-gl-js/docs/API/classes/Marker/
function pinElement(pin: Pin): HTMLElement {
  const element = document.createElement("div");
  element.setAttribute("aria-hidden", "true");
  element.dataset.pin = pin.kind;
  element.className =
    "bg-accent-primary border-bg-secondary size-4 rounded-full border-2 shadow-(--shadow-md)";
  return element;
}

export function TripMap({
  trip,
  padding,
  frame,
  onPan,
  className = "",
}: {
  trip: Pick<Trip, "place_widgets">;
  padding: Padding;
  // The pins to frame, chosen by the traveller's reading (`followTarget`). Without it the camera
  // frames every pin. Once given, new places in `trip` do not move the camera.
  // `seq` counts the traveller's requests: a new number refits the camera, even to the same pins,
  // and lifts the pause a pan by hand started.
  frame?: { pins: Pin[]; seq: number } | null;
  // Called when the traveller drags the map by hand.
  onPan?: () => void;
  className?: string;
}) {
  const pins = useMemo(() => pinsOf(trip), [trip]);
  const allBounds = useMemo(() => boundsOf(pins), [pins]);
  // What the camera frames: the followed pins when there are some, otherwise every pin.
  const framed = useMemo(
    () => (frame && frame.pins.length > 0 ? boundsOf(frame.pins) : null),
    [frame],
  );
  const seq = frame?.seq ?? 0;
  const bounds = framed ?? allBounds;
  const boundsKey = JSON.stringify(bounds);
  const [status, setStatus] = useState<MapStatus>("loading");
  const mapRef = useRef<Map | null>(null);
  const [ready, setReady] = useState(false);
  const latest = useRef({ bounds, padding, onPan });
  useEffect(() => {
    latest.current = { bounds, padding, onPan };
  });

  // The pins, drawn once the map has loaded and redrawn when the places change.
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    let cancelled = false;
    const markers: Marker[] = [];
    void import("maplibre-gl").then(({ Marker: MapMarker }) => {
      if (cancelled) return;
      for (const pin of pins) {
        markers.push(
          new MapMarker({ element: pinElement(pin) }).setLngLat([pin.lon, pin.lat]).addTo(map),
        );
      }
    });
    return () => {
      cancelled = true;
      for (const marker of markers) marker.remove();
    };
  }, [ready, pins]);

  // The camera follows the panel: a new padding or new places frame the pins again, and so does
  // each new request from the traveller (`seq`). After a pan by hand the view is the traveller's:
  // a new padding is applied without moving it, until the next request.
  const padKey = JSON.stringify(padding);
  const panned = useRef(false);
  const lastSeq = useRef(seq);
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    if (lastSeq.current !== seq) {
      lastSeq.current = seq;
      panned.current = false;
    }
    if (panned.current) {
      map.setPadding({ top: 0, right: 0, bottom: 0, left: 0, ...latest.current.padding });
      return;
    }
    cameraTo(
      map,
      { bounds: latest.current.bounds ?? WELCOME_BOUNDS },
      { padding: latest.current.padding },
    );
  }, [ready, padKey, boundsKey, seq]);

  return (
    <div className={`relative ${className}`}>
      <BaseMap
        className="size-full"
        label="Map of your trip. The places are listed in the trip panel."
        options={{
          bounds: bounds ?? WELCOME_BOUNDS,
          fitBoundsOptions: {
            padding: { top: 0, right: 0, bottom: 0, left: 0, ...padding },
            maxZoom: 14,
          },
          interactive: true,
          cooperativeGestures: true,
          keyboard: true,
          dragRotate: false,
          pitchWithRotate: false,
        }}
        onReady={(map) => {
          mapRef.current = map;
          // `dragstart` is fired only by the traveller's own drag, never by the camera's moves.
          map.on("dragstart", () => {
            panned.current = true;
            latest.current.onPan?.();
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
          aria-label="Places from your trip"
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
