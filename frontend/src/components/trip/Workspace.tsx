"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ChatActions } from "@/components/chat/actions";
import { PinsProvider, usePins } from "@/components/chat/pins";
import { Canvas } from "@/components/layout/Canvas";
import { ChatColumn, type BriefWidget } from "@/components/layout/ChatColumn";
import { PhoneTabs, useUnseen, type PhoneView } from "@/components/layout/PhoneTabs";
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
import type { components } from "@/lib/api/schema";
import type { ChatWidget, TripUpdate } from "@/lib/chat/client";
import { listingOf, type FactKind, type TripPlace } from "@/lib/facts";
import { tripPath } from "@/lib/links";
import { pinnedCardsOf, tripNameOf, type PinnedCard } from "@/lib/trips";

import { PINNED_TITLE, pinnedFor, Section, SECTION_TITLES } from "./sections";
import { HIDE_WIDGET_TITLE } from "./FoldedStrip";
import { NewTripLink, TripHeader } from "./TripHeader";
import { TripPanel } from "./TripPanel";
import { PinnedCards, pinnedCardId } from "./PinnedCards";
import { PeekBar, type SheetHeight } from "./TripSheet";
import { useSavedTrip } from "./useSavedTrip";
import { useTripFacts } from "./useTripFacts";
import { factCardId, WorkingPlace } from "./WorkingPlace";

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
//
// A working trip with a place fills its panel from the facts route (`useTripFacts`) and moves the
// map there. The chat's `trip_update` changes the place, the title and the facts without a page
// load. Its Trip tab counts the new cards instead of the ready ones.
const EMPTY_MAP: MapTrip = { place_widgets: [] };
const NO_FACTS: ChatWidget[] = [];
type WorkingTrip = components["schemas"]["WorkingTrip"];

// The map of a working trip's place, from its position in Layover's place list.
function mapOfPlace(place: TripPlace | null): MapTrip {
  if (!place?.position) return EMPTY_MAP;
  const centre = { name: place.name, ...place.position, url: "" };
  return {
    place_widgets: [{ kind: "map", state: "filled", sources: [], centre }],
  } as unknown as MapTrip;
}
export function Workspace({
  name: initialName,
  sample,
  mapTrip: givenMapTrip,
  canvas,
  initialBrief,
  initialPinned,
  readyCount: givenReadyCount,
  place: samplePlace,
  initialPlace = null,
  initialFacts = NO_FACTS,
  initialMonthKey = null,
  initialPassedKey = null,
  initialView,
  chat,
}: {
  name: string;
  sample: boolean;
  mapTrip: MapTrip;
  // The panel's content, made on the server (the sample trip). A working trip gives `initialBrief`
  // instead, the saved trip's brief: its panel reads it again after every saved reply, so a brief
  // confirmed in the chat is confirmed here too.
  canvas?: React.ReactNode;
  initialBrief?: BriefWidget | null;
  // The side answers already added to a working trip (read again after a reload).
  initialPinned?: PinnedCard[];
  readyCount: number;
  // The sample trip's chosen place, named in the follow-up composer.
  place?: string;
  // A working trip's chosen place, its saved facts and its travel month, as the trip was read.
  initialPlace?: TripPlace | null;
  initialFacts?: ChatWidget[];
  initialMonthKey?: string | null;
  initialPassedKey?: string | null;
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
  // A working trip's place, name and month: as read with the page, then as the chat says.
  const [current, setCurrent] = useState({
    place: initialPlace,
    name: initialName,
    monthKey: initialMonthKey,
    passedKey: initialPassedKey,
  });
  // The place, name and month the page shows, for comparing before the next render.
  const shown = useRef(current);
  // Takes them on; says whether the place or the month moved.
  const takeOn = useCallback((next: typeof current) => {
    const last = shown.current;
    // The listing, not the ID alone: one ID can be listed under two countries (Jerusalem).
    const listed = (place: TripPlace | null) => (place ? listingOf(place) : null);
    const moved = listed(last.place) !== listed(next.place) || last.monthKey !== next.monthKey;
    if (!moved && last.name === next.name && last.passedKey === next.passedKey) return false;
    shown.current = next;
    setCurrent(next);
    document.title = `${next.name} · Layover`;
    return moved;
  }, []);
  const working = !sample && chat?.tripId !== undefined && chat.tripId !== null;
  // The saved trip is the panel's source: as read with the page, then whole after every saved
  // reply, and whenever the facts need it. `trip_update` and a reply's brief card are shown at
  // once; the read settles them.
  const tripId = chat?.tripId ?? "";
  const [savedPins, setSavedPins] = useState<PinnedCard[]>();
  const takeFacts = useRef<ReturnType<typeof useTripFacts>["take"]>(() => {});
  const takeTrip = (trip: WorkingTrip, number: number) => {
    setBrief(trip.brief ?? null);
    setSavedPins(pinnedCardsOf(trip));
    takeFacts.current(trip, number);
    const name = trip.name ?? trip.place?.name ?? tripNameOf(trip);
    const { place, month_key: monthKey, passed_key: passedKey } = trip;
    return takeOn({ place, name, monthKey, passedKey });
  };
  const { afterReply, readTrip, settled, updated, count } = useSavedTrip(tripId, takeTrip);
  const onTripUpdate = useCallback(
    (update: TripUpdate) => {
      updated();
      const name = update.name ?? update.place?.name ?? initialName;
      const { place, monthKey, passedKey } = update;
      takeOn({ place, name, monthKey, passedKey });
    },
    [initialName, takeOn, updated],
  );
  const onBriefChange = useCallback(
    (next: BriefWidget) => {
      if (!settled()) setBrief(next);
    },
    [settled],
  );
  const tripPlace = current.place;
  const name = current.name;
  const placeName = tripPlace?.name ?? samplePlace;
  const facts = useTripFacts(tripId, tripPlace, initialFacts, current.monthKey, {
    readTrip,
    count,
  });
  useEffect(() => {
    takeFacts.current = facts.take;
  }, [facts.take]);
  const workingMap = useMemo(() => mapOfPlace(tripPlace), [tripPlace]);
  const mapTrip = tripPlace ? workingMap : givenMapTrip;
  // "8 ready" counts the facts the panel shows; the map is not a fact.
  const readyCount = tripPlace
    ? facts.widgets.filter((widget) => widget.state === "filled" && widget.kind !== "map").length
    : givenReadyCount;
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
  const viewCard = useCallback((id: string) => {
    setView("trip");
    setPanelOpen(true);
    setSheetHeight((height) => (height === "peek" ? "half" : height));
    setViewing((last) => ({ id, n: (last?.n ?? 0) + 1 }));
  }, []);
  const viewPinned = useCallback(
    (seq: number, index: number) => viewCard(pinnedCardId(seq, index)),
    [viewCard],
  );
  const viewFact = useCallback((kind: FactKind) => viewCard(factCardId(kind)), [viewCard]);
  useEffect(() => {
    if (!viewing) return;
    const card = document.getElementById(viewing.id);
    card?.scrollIntoView?.({ block: "nearest" });
    card?.focus({ preventScroll: true });
  }, [viewing]);

  // The Trip tab and "View trip" open at the place when it has cards not yet seen; with none, the
  // panel stays where the traveller left it.
  const unseen = useUnseen(view, working ? facts.newCount : undefined, tripPlace?.id);
  const [goTo, setGoTo] = useState<{ id: SectionId; n: number }>();
  const changeView = (next: PhoneView) => {
    if (next === "trip" && unseen > 0 && tripPlace) {
      setSheetHeight((height) => (height === "peek" ? "half" : height));
      setGoTo((last) => ({ id: "place", n: (last?.n ?? 0) + 1 }));
    }
    setView(next);
  };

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
      <PhoneTabs
        view={view}
        onViewChange={changeView}
        readyCount={working ? undefined : readyCount}
        newCount={working ? facts.newCount : undefined}
        placeId={tripPlace?.id}
      />
      {/* A real box (WebKit drops the landmark from `display: contents`): from 1280 px it spans the
          whole grid, under the header, and shares the page's tracks (subgrid) for its two panels. */}
      <main className="trip:col-span-2 trip:col-start-1 trip:row-span-2 trip:row-start-1 trip:grid trip:grid-cols-subgrid trip:grid-rows-subgrid flex min-h-0 flex-1 flex-col">
        {/* In `main` but outside the tab panels, so it is there whichever tab shows. */}
        <h1 className="sr-only">{name}</h1>
        {/* Said once, when a run of facts has finished: how many, not each card. */}
        {tripPlace ? (
          <p role="status" className="sr-only">
            {facts.announced > 0
              ? `${facts.announced} new ${facts.announced === 1 ? "card" : "cards"} in your trip.`
              : ""}
          </p>
        ) : null}
        <div
          id="panel-chat"
          role="tabpanel"
          aria-labelledby="tab-chat"
          className={`${view === "chat" ? "flex" : "hidden"} trip:flex trip:col-start-1 trip:row-start-2 min-h-0 flex-1 flex-col`}
        >
          <ChatColumn
            place={placeName}
            onBriefChange={onBriefChange}
            onTripUpdate={onTripUpdate}
            onReplySaved={afterReply}
            chat={
              chat
                ? {
                    ...chat,
                    onTripCreated: openTrip,
                  }
                : undefined
            }
            strip={
              <TripStrip
                name={name}
                factsReady={readyCount > 0 ? readyCount : undefined}
                onViewTrip={() => changeView("trip")}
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
                {canvas ?? (
                  <BriefPanel
                    brief={brief}
                    place={tripPlace}
                    facts={facts}
                    monthKey={current.monthKey}
                    goTo={goTo}
                    passedKey={current.passedKey}
                  />
                )}
              </TripPanel>
            </SectionReportContext.Provider>
            <div className="absolute inset-0">
              <TripMap
                trip={mapTrip}
                place={tripPlace}
                padding={wide ? paddingFor("panel", clearance) : paddingFor("sheet", sheetPx)}
                frame={frameTarget}
                placesLabel={sample ? "Places in the sample trip" : undefined}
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
      saved={savedPins}
      place={tripPlace ?? undefined}
      facts={facts.widgets}
      onView={viewPinned}
      onViewFact={viewFact}
    >
      {page}
    </PinsProvider>
  ) : (
    page
  );
}

// A working trip's panel: the trip's brief, then the trip's place with its facts
// and the cards added from the chat, or the empty panel before any of them. Before there is a place,
// an added card has a section of its own. The brief's buttons are off here (`locked`): they belong
// to the chat, which is where the traveller answers, and a button that did nothing would only look
// broken.
function BriefPanel({
  brief,
  place,
  facts,
  monthKey,
  goTo,
  passedKey,
}: {
  brief: BriefWidget | null;
  place: TripPlace | null;
  facts: ReturnType<typeof useTripFacts>;
  monthKey: string | null;
  goTo?: { id: SectionId; n: number };
  passedKey: string | null;
}) {
  const cards = usePins()?.cards ?? [];
  const pinned = pinnedFor(cards, place ?? undefined);
  if (!brief && !place && pinned.length === 0) return <Canvas />;
  return (
    <Canvas
      goTo={goTo}
      place={place?.name}
      sections={[
        ...(brief ? (["brief"] as const) : []),
        ...(place || pinned.length > 0 ? (["place"] as const) : []),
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
      {place ? (
        <WorkingPlace
          place={place}
          facts={facts.widgets}
          loading={facts.loading}
          dropped={facts.dropped}
          retry={facts.retry}
          monthKey={monthKey}
          passedKey={passedKey}
          when={brief?.when ?? null}
          pinned={cards}
        />
      ) : pinned.length > 0 ? (
        <Section id="place" title={PINNED_TITLE}>
          <PinnedCards cards={pinned} />
        </Section>
      ) : null}
    </Canvas>
  );
}
