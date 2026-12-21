"use client";

import { useEffect, useRef, useState } from "react";

import { TripMap } from "@/components/map/TripMap";
import { useIsWide } from "@/components/map/useIsWide";
import type { Trip } from "@/lib/samples";

import { SampleChip } from "./SampleChip";

// How far the ledger sits from the card's left edge, and the gap the camera keeps beside it.
const LEDGER_INSET_PX = 16;
const LEDGER_GAP_PX = 16;

// The hero's banner map with the sample ledger (Page 4 review v7). On a wide screen (1280 px or
// more) the compact ledger floats in the upper left, about 60% of the card wide, and the camera
// keeps a left padding as wide as the ledger (measured), so the hotel and the stops land in the
// clear area on its right. Below that, the ledger sits under the map inside the same card.
//
// The ledger comes first in the page's order, so keyboard focus reaches it before the map's credit
// links; `flex-col-reverse` draws it under the map on a phone. The ledger is passed in, so the page
// keeps it a Server Component.
export function HeroMap({ trip, children }: { trip: Trip; children: React.ReactNode }) {
  const wide = useIsWide();
  const ledger = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const element = ledger.current;
    if (!element || !wide) return;
    const measure = () => setWidth(element.offsetWidth);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [wide]);
  const left = wide && width > 0 ? LEDGER_INSET_PX + width + LEDGER_GAP_PX : 0;
  return (
    <div
      data-map-card
      data-sample-card
      className="border-border-primary relative flex flex-col-reverse overflow-hidden rounded-(--border-radius-feature) border xl:block xl:min-h-[30rem]"
    >
      <SampleChip />
      {/* The wrapper's box is see-through, so it lets clicks through to the map's credit; only the
          ledger itself takes them. */}
      <div
        ref={ledger}
        className="pointer-events-none relative z-10 p-4 *:pointer-events-auto xl:absolute xl:top-14 xl:left-4 xl:w-3/5 xl:p-0"
      >
        {children}
      </div>
      <div className="relative min-h-80 xl:absolute xl:inset-0 xl:min-h-0">
        {/* TripMap's own root is `relative`, so the box that fills the card is this wrapper. */}
        <div className="absolute inset-0">
          <TripMap
            trip={trip}
            padding={{ top: 16, bottom: 56, left }}
            variant="banner"
            placesLabel="Places in the sample trip"
            className="size-full"
          />
        </div>
      </div>
    </div>
  );
}
