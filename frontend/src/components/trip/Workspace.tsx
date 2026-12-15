"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { ChatActions } from "@/components/chat/actions";
import { PinsProvider, usePins } from "@/components/chat/pins";
import { Canvas } from "@/components/layout/Canvas";
import { ChatColumn, type BriefWidget } from "@/components/layout/ChatColumn";
import { PhoneTabs, type PhoneView } from "@/components/layout/PhoneTabs";
import type { SectionId } from "@/components/layout/SectionIndex";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { TripStrip } from "@/components/layout/TripStrip";
import {
  followTarget,
  paddingFor,
  SectionReportContext,
  stepFollow,
  type FollowEvent,
} from "@/components/map/follow";
import { MapControls } from "@/components/map/MapControls";
import type { MapTrip, Pin } from "@/components/map/pins";
import { TripMap } from "@/components/map/TripMap";
import { useIsWide } from "@/components/map/useIsWide";
import { Widget } from "@/components/widgets/Widget";
import type { ChatConnection } from "@/components/chat/useConnectedChat";
import { tripPath } from "@/lib/links";
import { readSavedMessages, type PinnedCard } from "@/lib/trips";

import { Section, SECTION_TITLES } from "./sections";
import { HIDE_WIDGET_TITLE } from "./FoldedStrip";
import { NewTripLink, TripHeader } from "./TripHeader";
import { TripPanel } from "./TripPanel";
import { PinnedCards, pinnedCardId } from "./PinnedCards";
import { PeekBar, type SheetHeight } from "./TripSheet";

// The trip page's frame (Page 2 review). From 1280 px: the 416 px chat column, then the map in an
// inset frame with the trip panel floating over its left. Below 1280 px: a two-item header, the
// Chat | Trip switcher, and on the Trip tab the map behind the trip sheet (peek, half or full; drag
// or buttons). One tree serves every width, so the map is never rebuilt on a resize, and
// CSS alone switches the two headers (`trip:` is the 1280 px breakpoint), so no width flashes the
// other's header, and the one h1 is the same element at every width. The map's camera keeps clear of
// the floating panel by the panel's measured width, so larger default text, which makes the 26rem
// panel wider, still keeps pins clear; on a phone it keeps clear of the sheet by the sheet's
// measured height. It follows the section the traveller reads in the panel (`follow.ts`).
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
  initialPinned,
  readyCount,
  place,
  initialView,
  chat,
}: {
  name: string;
  sample: boolean;
  mapTrip: MapTrip;
  // The panel's content, made on the server (the sample trip). A working trip gives `initialBrief`
  // instead: its panel is the Brief, which follows the chat, so a brief confirmed there is
  // confirmed here too.
  canvas?: React.ReactNode;
  initialBrief?: BriefWidget | null;
  // The side answers already added to a working trip (read again after a reload).
  initialPinned?: PinnedCard[];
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
  const [sheetHeight, setSheetHeight] = useState<SheetHeight>("half");
  const [sheetPx, setSheetPx] = useState(0);
  // The pins the camera frames for the section the traveller reads; null until they read one.
  const [frameTarget, setFrameTarget] = useState<{ pins: Pin[]; seq: number } | null>(null);
  const paused = useRef(false);
  // The height of the caption and credit in the map's bottom right: the phone sheet's full height
  // leaves room for it (`--map-overlay-h`, globals.css), so neither is ever cut off.
  const [overlayPx, setOverlayPx] = useState(0);

  const report = useCallback(
    (section: SectionId, event: FollowEvent) => {
      const step = stepFollow(paused.current, event);
      paused.current = step.paused;
      // A numbered request, so a pick that frames the same pins as before still moves the map.
      if (step.follow) {
        setFrameTarget((last) => ({
          pins: followTarget(section, mapTrip),
          seq: (last?.seq ?? 0) + 1,
        }));
      }
    },
    [mapTrip],
  );
  const onPan = useCallback(() => {
    paused.current = stepFollow(paused.current, "pan").paused;
  }, []);

  // How far the camera keeps clear: on a wide screen the panel's right edge plus its inset (the
  // same as its left inset), measured, because the panel is 26rem wide and rem follows the reader's
  // text size; on a phone the sheet's height, measured once its 250 ms move has finished.
  useEffect(() => {
    const frameElement = frame.current;
    const panel = frameElement?.querySelector("[data-panel-body]");
    if (!frameElement || !panel) return;
    const measure = () => {
      if (wide) {
        setSheetPx(0);
        if (!panelOpen) return setClearance(0);
        const box = panel.getBoundingClientRect();
        const outer = frameElement.getBoundingClientRect();
        return setClearance(Math.round(box.right - outer.left + (box.left - outer.left)));
      }
      setClearance(0);
      setSheetPx(Math.round(panel.getBoundingClientRect().height));
    };
    measure();
    let timer: ReturnType<typeof setTimeout> | undefined;
    // The sheet grows over 250 ms: the camera is moved once, after it has settled, not every frame.
    const later = () => {
      if (wide) return measure();
      clearTimeout(timer);
      timer = setTimeout(measure, 300);
    };
    later();
    if (typeof ResizeObserver === "undefined") return () => clearTimeout(timer);
    const observer = new ResizeObserver(later);
    observer.observe(panel);
    observer.observe(frameElement);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, [wide, panelOpen, sheetHeight]);

  // "View" beside "Already in your trip": show the trip (the Trip tab on a phone, the sheet at
  // half if it is at peek, the panel if it was hidden), then bring the pinned card into view.
  const [viewing, setViewing] = useState<{ id: string; n: number } | null>(null);
  const viewPinned = useCallback((seq: number, index: number) => {
    setView("trip");
    setPanelOpen(true);
    setSheetHeight((height) => (height === "peek" ? "half" : height));
    setViewing((last) => ({ id: pinnedCardId(seq, index), n: (last?.n ?? 0) + 1 }));
  }, []);
  useEffect(() => {
    if (!viewing) return;
    const card = document.getElementById(viewing.id);
    card?.scrollIntoView?.({ block: "nearest" });
    card?.focus({ preventScroll: true });
  }, [viewing]);

  const page = (
    <div className="bg-bg-primary text-text-primary trip:grid trip:grid-cols-[var(--width-chat-column)_minmax(0,1fr)] trip:grid-rows-[auto_minmax(0,1fr)] flex h-dvh flex-col overflow-hidden">
      {/* The header carries the sample label below 1280 px, outside the tab panels, so it shows on
          both tabs (the map controls carry it from 1280 px): exactly one is visible at any width. */}
      <TripHeader tripName={name} nameAs="p" sample={sample} />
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
            chat={
              chat
                ? {
                    ...chat,
                    onTripCreated: openTrip,
                    readSaved: chat.tripId ? readSavedMessages : undefined,
                  }
                : undefined
            }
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
            data-sheet-frame
            data-sheet={sheetHeight}
            style={{ "--map-overlay-h": `${overlayPx}px` } as React.CSSProperties}
            className="border-border-primary trip:rounded-(--border-radius-map) trip:border relative flex min-h-0 flex-1 flex-col overflow-hidden"
          >
            {/* The panel comes first in the page's order, so the keyboard reaches it before the
                map's controls; it is drawn over the map (the sheet on a phone, the floating panel
                from 1280 px). */}
            <SectionReportContext.Provider value={report}>
              <TripPanel
                title={name}
                open={panelOpen}
                onClose={() => setPanelOpen(false)}
                onOpen={() => setPanelOpen(true)}
                sheetHeight={sheetHeight}
                onSheetHeight={setSheetHeight}
                peek={
                  <PeekBar
                    name={name}
                    factsReady={readyCount > 0 ? readyCount : undefined}
                    onOpen={() => setSheetHeight("half")}
                  />
                }
              >
                {canvas ?? <BriefPanel brief={brief} />}
              </TripPanel>
            </SectionReportContext.Provider>
            <div className="absolute inset-0">
              <TripMap
                trip={mapTrip}
                padding={wide ? paddingFor("panel", clearance) : paddingFor("sheet", sheetPx)}
                frame={frameTarget}
                onPan={onPan}
                onOverlayHeight={setOverlayPx}
                className="size-full"
              />
              <MapControls sample={sample} actions={wide} />
            </div>
          </div>
        </div>
      </main>
    </div>
  );
  // A working trip can pin side answers; the sample trip has no chat and no pins.
  return chat?.tripId ? (
    <PinsProvider
      tripId={chat.tripId}
      initial={initialPinned ?? []}
      place={place}
      onView={viewPinned}
    >
      {page}
    </PinsProvider>
  ) : (
    page
  );
}

// A working trip's panel so far: the newest brief the chat shows, then the side answers added from
// the chat, or the empty panel before either. The brief's buttons are off here (`locked`): they belong to the chat, which is where the
// traveller answers, and a button that did nothing would only look broken.
function BriefPanel({ brief }: { brief: BriefWidget | null }) {
  const pinned = usePins()?.cards ?? [];
  if (!brief && pinned.length === 0) return <Canvas />;
  return (
    <Canvas
      sections={[
        ...(brief ? (["brief"] as const) : []),
        ...(pinned.length > 0 ? (["place"] as const) : []),
      ]}
    >
      {brief ? (
        <Section id="brief" title={SECTION_TITLES.brief}>
          <ChatActions
            value={{ send: () => {}, locked: true, answer: null, focusComposer: () => {} }}
          >
            <div className={HIDE_WIDGET_TITLE}>
              <Widget widget={brief} />
            </div>
          </ChatActions>
        </Section>
      ) : null}
      {pinned.length > 0 ? (
        <Section id="place" title="Added from the chat">
          <PinnedCards cards={pinned} />
        </Section>
      ) : null}
    </Canvas>
  );
}
