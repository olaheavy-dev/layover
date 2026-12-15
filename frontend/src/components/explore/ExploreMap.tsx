"use client";

import type { Map, Marker } from "maplibre-gl";
import { Minus, Plus } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { BaseMap } from "@/components/map/BaseMap";
import { cameraTo, type Padding } from "@/components/map/camera";
import {
  EXPLORE_PLACE_ZOOM,
  MARK_INK,
  MARK_PAPER,
  WELCOME_BOUNDS,
} from "@/components/map/mapConfig";
import type { MapStatus } from "@/components/map/mapStatus";
import { boundsOf, type Pin } from "@/components/map/pins";

// Explore's map (Page 6 review): the Liberty core, a round pin for each dining venue (filled) and
// sight (open), and the selected pin drawn larger with its name and the highlight ring. The ring
// never stands alone: the pin also grows and shows its name (WCAG 1.4.1). The pins are pictures only
// (`aria-hidden`); the cards beside the map give the same places as text and can be used from the
// keyboard, and a click on a pin selects its card. The camera frames the pins, or the place when
// there are none, or Europe when the place has no position. It is kept clear of the sheet by
// `padding`. Nothing here knows where the traveller is.
// Docs: https://maplibre.org/maplibre-gl-js/docs/API/classes/Marker/
const ZOOM_BUTTON =
  "bg-bg-secondary border-border-primary text-text-primary hover:bg-bg-tertiary inline-flex size-11 items-center justify-center rounded-full border shadow-(--shadow-md)";

export function pinElement(
  pin: Pin,
  selected: boolean,
  onSelect: (id: string) => void,
): HTMLElement {
  const element = document.createElement("div");
  element.setAttribute("aria-hidden", "true");
  element.dataset.pin = pin.kind;
  element.dataset.pinId = pin.id;
  element.dataset.selected = selected ? "true" : "false";
  element.className = "flex w-max cursor-pointer flex-col items-center";
  const dot = document.createElement("div");
  // The selected pin is bigger and ringed in the highlight colour (Tailwind's ring-4: 4 px).
  dot.className = `rounded-full border-2 shadow-(--shadow-md) ${selected ? "ring-highlight size-6 ring-4" : "size-4"}`;
  // The map is Liberty in both themes, so the ink does not follow the theme (mapConfig.ts).
  dot.style.background = pin.kind === "dining" ? MARK_INK : MARK_PAPER;
  dot.style.borderColor = pin.kind === "dining" ? MARK_PAPER : MARK_INK;
  element.append(dot);
  if (selected) {
    const label = document.createElement("span");
    label.textContent = pin.name;
    label.className = "mt-1 max-w-48 truncate rounded-sm px-1.5 text-xs font-bold";
    label.style.background = MARK_PAPER;
    label.style.color = MARK_INK;
    element.append(label);
  }
  element.addEventListener("click", () => onSelect(pin.id));
  return element;
}

export function ExploreMap({
  pins,
  selectedId,
  onSelect,
  center,
  padding,
  onStatus,
  zoomControls = true,
  className = "",
}: {
  pins: Pin[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  // The place's own position, or null when the list has none.
  center: { lat: number; lon: number } | null;
  padding: Padding;
  onStatus?: (status: MapStatus) => void;
  // False hides the zoom buttons (the page hides them when the sheet is full on a phone, where they
  // would sit over the map's credit). They are never shown once the map has failed.
  zoomControls?: boolean;
  className?: string;
}) {
  const mapRef = useRef<Map | null>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const bounds = useMemo(() => boundsOf(pins), [pins]);
  const select = useRef(onSelect);
  useEffect(() => {
    select.current = onSelect;
  });

  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    let cancelled = false;
    const markers: Marker[] = [];
    void import("maplibre-gl").then(({ Marker: MapMarker }) => {
      if (cancelled) return;
      for (const pin of pins) {
        const selected = pin.id === selectedId;
        markers.push(
          new MapMarker({
            element: pinElement(pin, selected, (id) => select.current(id)),
            anchor: "top",
            offset: [0, selected ? -12 : -8],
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
  }, [ready, pins, selectedId]);

  const boundsKey = JSON.stringify(bounds);
  const padKey = JSON.stringify(padding);
  useEffect(() => {
    const map = mapRef.current;
    if (!ready || !map) return;
    if (bounds) cameraTo(map, { bounds }, { padding });
    else if (center)
      cameraTo(map, { center: [center.lon, center.lat], zoom: EXPLORE_PLACE_ZOOM }, { padding });
    else cameraTo(map, { bounds: WELCOME_BOUNDS }, { padding });
    // `bounds` and `padding` are read through their keys, so a new array with the same numbers does not move the camera.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, boundsKey, padKey, center?.lat, center?.lon]);

  function zoomIn() {
    mapRef.current?.zoomIn();
  }
  function zoomOut() {
    mapRef.current?.zoomOut();
  }

  return (
    <div className={`relative ${className}`}>
      <BaseMap
        className="size-full"
        label="Map of the places listed here. The same places are in the list."
        options={{
          bounds: bounds ?? WELCOME_BOUNDS,
          interactive: true,
          cooperativeGestures: true,
          keyboard: true,
          dragRotate: false,
          pitchWithRotate: false,
        }}
        onReady={(map) => {
          mapRef.current = map;
          setReady(true);
        }}
        onStatus={(next: MapStatus) => {
          onStatus?.(next);
          setFailed(next === "failed");
          if (next === "failed") {
            mapRef.current = null;
            setReady(false);
          }
        }}
      />
      {/* Zoom, 44 px each. They come after the list in the page's order, and the keyboard can also use the map's own keys. */}
      {zoomControls && !failed ? (
        <div className="trip:top-auto trip:bottom-14 absolute top-3 right-3 z-10 flex flex-col gap-2">
          <button type="button" aria-label="Zoom in" onClick={zoomIn} className={ZOOM_BUTTON}>
            <Plus className="size-5" aria-hidden="true" />
          </button>
          <button type="button" aria-label="Zoom out" onClick={zoomOut} className={ZOOM_BUTTON}>
            <Minus className="size-5" aria-hidden="true" />
          </button>
        </div>
      ) : null}
    </div>
  );
}
