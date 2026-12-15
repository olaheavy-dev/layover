"use client";

import { TripMap } from "@/components/map/TripMap";
import { useIsWide } from "@/components/map/useIsWide";
import type { Trip } from "@/lib/samples";

// The hero's banner map with the sample ledger (Page 4 review v7). On a wide screen (1280 px or
// more) the ledger floats over the lower part of the map and the camera keeps the hotel above it;
// below that, the ledger sits under the map inside the same card, so it never hides the map or the
// credit. The ledger is passed in, so the page keeps it a Server Component.
export function HeroMap({ trip, children }: { trip: Trip; children: React.ReactNode }) {
  const wide = useIsWide();
  return (
    <div
      data-map-card
      className="border-border-primary relative flex flex-col overflow-hidden rounded-[22px] border xl:min-h-[40rem] xl:justify-end"
    >
      <div className="relative min-h-80 xl:absolute xl:inset-0 xl:min-h-0">
        {/* TripMap's own root is `relative`, so the box that fills the card is this wrapper. */}
        <div className="absolute inset-0">
          <TripMap
            trip={trip}
            padding={{ top: 16, bottom: wide ? 360 : 56 }}
            variant="banner"
            className="size-full"
          />
        </div>
      </div>
      {/* The ledger's box spans the card and its padding is see-through, so it lets clicks through
          to the map's credit below it; only the ledger itself takes them. */}
      <div className="pointer-events-none relative z-10 p-4 *:pointer-events-auto xl:pb-28">
        {children}
      </div>
    </div>
  );
}
