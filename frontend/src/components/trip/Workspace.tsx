"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { SampleBanner } from "@/components/layout/SampleBanner";
import { ChatActions } from "@/components/chat/actions";
import { Canvas } from "@/components/layout/Canvas";
import { ChatColumn, type BriefWidget } from "@/components/layout/ChatColumn";
import { PhoneTabs, type PhoneView } from "@/components/layout/PhoneTabs";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { TripStrip } from "@/components/layout/TripStrip";
import { MapControls } from "@/components/map/MapControls";
import { TripMap } from "@/components/map/TripMap";
import { useIsWide } from "@/components/map/useIsWide";
import { Widget } from "@/components/widgets/Widget";
import type { ChatConnection } from "@/components/chat/useConnectedChat";
import { tripPath } from "@/lib/links";
import type { Trip } from "@/lib/samples";

import { Section, SECTION_TITLES } from "./sections";
import { NewTripLink, TripHeader } from "./TripHeader";
import { TripPanel } from "./TripPanel";

// The trip page's frame (Page 2 review). From 1280 px: the 416 px chat column, then the map in an
// inset frame with the trip panel floating over its left. Below 1280 px: a two-item header, the
// Chat | Trip switcher, and on the Trip tab the map above the panel's content (a fixed area; the
// draggable sheet is G2b). One tree serves every width, so the map is never rebuilt on a resize, and
// CSS alone switches the two headers (`trip:` is the 1280 px breakpoint), so no width flashes the
// other's header, and the one h1 is the same element at every width. The map's camera keeps clear of the floating panel by the panel's measured
// width, so larger default text, which makes the 26rem panel wider, still keeps pins clear.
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
  initialBrief,
  readyCount,
  place,
  initialView,
  chat,
}: {
  name: string;
  sample: boolean;
  mapTrip: Pick<Trip, "place_widgets">;
  // The panel's content, made on the server (the sample trip). A working trip gives `initialBrief`
  // instead: its panel is the Brief, which follows the chat, so a brief confirmed there is
  // confirmed here too.
  canvas?: React.ReactNode;
  initialBrief?: BriefWidget | null;
  readyCount: number;
  // The chosen place, named in the follow-up composer.
  place?: string;
  // A trip link opens on the Trip tab when there is a trip to show (the board's first screen).
  initialView: PhoneView;
  chat?: Pick<ChatConnection, "tripId" | "initialMessages" | "fetch">;
}) {
  const router = useRouter();
  const openTrip = useCallback((tripId: string) => router.push(tripPath(tripId)), [router]);
  const [view, setView] = useState<PhoneView>(initialView);
  const [panelOpen, setPanelOpen] = useState(true);
  const wide = useIsWide();
  const [brief, setBrief] = useState<BriefWidget | null>(initialBrief ?? null);
  const frame = useRef<HTMLDivElement>(null);
  const [clearance, setClearance] = useState(0);

  // How far the camera keeps clear on the left: the panel's right edge plus its inset (the same as
  // its left inset), measured, because the panel is 26rem wide and rem follows the reader's text size.
  useEffect(() => {
    const frameElement = frame.current;
    const panel = frameElement?.querySelector("[data-panel-body]");
    if (!frameElement || !panel) return;
    const measure = () => {
      if (!wide || !panelOpen) return setClearance(0);
      const box = panel.getBoundingClientRect();
      const outer = frameElement.getBoundingClientRect();
      setClearance(Math.round(box.right - outer.left + (box.left - outer.left)));
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(panel);
    observer.observe(frameElement);
    return () => observer.disconnect();
  }, [wide, panelOpen]);

  return (
    <div className="bg-bg-primary text-text-primary trip:grid trip:grid-cols-[var(--width-chat-column)_minmax(0,1fr)] trip:grid-rows-[auto_minmax(0,1fr)] flex h-dvh flex-col overflow-hidden">
      <TripHeader tripName={name} nameAs="p" />
      {/* The studio header, from 1280 px (display:none below it, so out of assistive technology's
          reach). Outside `main`, so it stays the page's banner. The page's one h1 is in `main` at
          every width; the trip name the phone header draws is only a picture of it. */}
      <div className="trip:contents hidden">
        <SiteHeader
          current="plan"
          end={<NewTripLink />}
          className="trip:col-start-1 trip:row-start-1 relative z-10 px-5 [&_svg]:h-[1.4rem]"
        />
      </div>
      {/* The sample label below 1280 px, outside the tab panels so it shows on both tabs (the map
          controls carry it from 1280 px): exactly one is visible at any width. */}
      {sample ? (
        <div className="trip:hidden px-4 pb-2 sm:px-6" data-sample-label>
          <SampleBanner />
        </div>
      ) : null}
      <PhoneTabs view={view} onViewChange={setView} readyCount={readyCount} />
      {/* A real box (WebKit drops the landmark from `display: contents`): from 1280 px it spans the
          whole grid, under the header, and shares the page's tracks (subgrid) for its two panels. */}
      <main className="trip:col-span-2 trip:col-start-1 trip:row-span-2 trip:row-start-1 trip:grid trip:grid-cols-subgrid trip:grid-rows-subgrid flex min-h-0 flex-1 flex-col">
        {/* In `main` but outside the tab panels, so it is there whichever tab shows. */}
        <h1 className="sr-only">{name}</h1>
        <div
          id="panel-chat"
          role="tabpanel"
          aria-labelledby="tab-chat"
          className={`${view === "chat" ? "flex" : "hidden"} trip:flex trip:col-start-1 trip:row-start-2 min-h-0 flex-1 flex-col`}
        >
          <ChatColumn
            place={place}
            onBriefChange={setBrief}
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
          <div
            ref={frame}
            data-map-frame
            className="border-border-primary trip:rounded-(--border-radius-map) trip:border relative flex min-h-0 flex-1 flex-col overflow-hidden"
          >
            {/* The panel comes first in the page's order, so the keyboard reaches it before the
                map's controls; on a phone the map is drawn above it (`-order-1`). */}
            <TripPanel
              title={name}
              open={panelOpen}
              onClose={() => setPanelOpen(false)}
              onOpen={() => setPanelOpen(true)}
            >
              {canvas ?? <BriefPanel brief={brief} />}
            </TripPanel>
            <div className="trip:absolute trip:inset-0 trip:basis-auto relative -order-1 shrink-0 basis-[round(down,42%,1px)]">
              <TripMap
                trip={mapTrip}
                padding={clearance > 0 ? { left: clearance } : {}}
                className="size-full"
              />
              <MapControls sample={sample} actions={wide} />
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

// A working trip's panel so far: the newest brief the chat shows, or the empty panel before one.
// The brief's buttons are off here (`locked`): they belong to the chat, which is where the
// traveller answers, and a button that did nothing would only look broken.
function BriefPanel({ brief }: { brief: BriefWidget | null }) {
  if (!brief) return <Canvas />;
  return (
    <Canvas sections={["brief"]}>
      <Section id="brief" title={SECTION_TITLES.brief}>
        <ChatActions
          value={{ send: () => {}, locked: true, answer: null, focusComposer: () => {} }}
        >
          <Widget widget={brief} />
        </ChatActions>
      </Section>
    </Canvas>
  );
}
