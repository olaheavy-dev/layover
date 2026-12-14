"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { ChatColumn } from "@/components/layout/ChatColumn";
import { PhoneTabs, type PhoneView } from "@/components/layout/PhoneTabs";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { TripStrip } from "@/components/layout/TripStrip";
import { MapControls } from "@/components/map/MapControls";
import { TripMap } from "@/components/map/TripMap";
import { useIsWide } from "@/components/map/useIsWide";
import type { ChatMessage } from "@/lib/chat/client";
import { tripPath } from "@/lib/links";
import type { Trip } from "@/lib/samples";

import { NewTripLink, TripHeader } from "./TripHeader";
import { TripPanel } from "./TripPanel";

// How far the map's camera keeps clear of the floating panel on the left: the panel's inset
// (--space-panel-inset, 14 px), its width (--width-trip-panel, 26rem = 416 px) and the inset again.
const PANEL_CLEARANCE_PX = 14 + 416 + 14;

// The trip page's frame (Page 2 review). From 1280 px: the 416 px chat column, then the map in an
// inset frame with the trip panel floating over its left. Below 1280 px: a two-item header, the
// Chat | Trip switcher, and on the Trip tab the map above the panel's content (a fixed area; the
// draggable sheet is G2b). One tree serves every width, so the map is never rebuilt on a resize.
//
// The page gives the trip's name, its map data and the panel's content (`canvas`, made on the
// server). `chat` connects the chat to the backend; without it (the sample trip) the chat is
// offline. `readyCount` is the number of facts ready: the Trip tab's badge and the phone strip
// show it only above 0.
export function Workspace({
  name,
  sample,
  mapTrip,
  canvas,
  readyCount,
  place,
  initialView,
  chat,
}: {
  name: string;
  sample: boolean;
  mapTrip: Pick<Trip, "place_widgets">;
  canvas: React.ReactNode;
  readyCount: number;
  // The chosen place, named in the follow-up composer.
  place?: string;
  // A trip link opens on the Trip tab when there is a trip to show (the board's first screen).
  initialView: PhoneView;
  chat?: { tripId: string | null; initialMessages?: ChatMessage[] };
}) {
  const router = useRouter();
  const openTrip = useCallback((tripId: string) => router.push(tripPath(tripId)), [router]);
  const [view, setView] = useState<PhoneView>(initialView);
  const [panelOpen, setPanelOpen] = useState(true);
  const wide = useIsWide();

  return (
    <div className="bg-bg-primary text-text-primary trip:grid trip:grid-cols-[var(--width-chat-column)_minmax(0,1fr)] trip:grid-rows-[auto_minmax(0,1fr)] flex h-dvh flex-col overflow-hidden">
      {wide ? (
        // Outside `main`, so it stays the page's banner; it sits above the chat column.
        <SiteHeader
          current="plan"
          end={<NewTripLink />}
          className="trip:col-start-1 trip:row-start-1 px-5 [&_svg]:h-[1.4rem]"
        />
      ) : (
        <TripHeader tripName={name} nameAs="h1" />
      )}
      <PhoneTabs view={view} onViewChange={setView} readyCount={readyCount} />
      {/* From 1280 px `main` adds no box of its own: the two panels are grid items of the page. */}
      <main className="trip:contents flex min-h-0 flex-1 flex-col">
        <div
          id="panel-chat"
          role="tabpanel"
          aria-labelledby="tab-chat"
          className={`${view === "chat" ? "flex" : "hidden"} trip:flex trip:col-start-1 trip:row-start-2 min-h-0 flex-1 flex-col`}
        >
          {wide ? <h1 className="sr-only">{name}</h1> : null}
          <ChatColumn
            place={place}
            chat={chat ? { ...chat, onTripCreated: openTrip } : undefined}
            strip={
              <TripStrip
                name={name}
                factsReady={readyCount > 0 ? readyCount : undefined}
                onViewTrip={() => setView("trip")}
              />
            }
          />
        </div>
        <div
          id="panel-trip"
          role="tabpanel"
          aria-labelledby="tab-trip"
          className={`${view === "trip" ? "flex" : "hidden"} trip:flex trip:col-start-2 trip:row-span-2 trip:row-start-1 trip:py-(--space-map-surround) trip:pr-(--space-map-surround) min-h-0 flex-1 flex-col`}
        >
          <div className="border-border-primary trip:rounded-(--border-radius-map) trip:border relative flex min-h-0 flex-1 flex-col overflow-hidden">
            <div className="trip:absolute trip:inset-0 trip:basis-auto relative shrink-0 basis-[round(down,42%,1px)]">
              <TripMap
                trip={mapTrip}
                padding={wide && panelOpen ? { left: PANEL_CLEARANCE_PX } : {}}
                className="size-full"
              />
              <MapControls sample={sample} actions={wide} />
            </div>
            <TripPanel
              title={name}
              open={panelOpen}
              onClose={() => setPanelOpen(false)}
              onOpen={() => setPanelOpen(true)}
            >
              {canvas}
            </TripPanel>
          </div>
        </div>
      </main>
    </div>
  );
}
