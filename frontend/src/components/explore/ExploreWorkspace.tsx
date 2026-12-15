"use client";

import { ArrowRight, ChevronUp, CircleHelp } from "lucide-react";
import Link from "next/link";
import { notFound, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { BottomSheet, type SheetHeight } from "@/components/layout/BottomSheet";
import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import type { MapStatus } from "@/components/map/mapStatus";
import { useIsWide } from "@/components/map/useIsWide";
import { Skeleton } from "@/components/widgets/WidgetParts";
import {
  DEFAULT_RANGE_DAYS,
  fetchExplore,
  planHref,
  type ExplorePlace,
  type ExploreResult,
  type FetchOutcome,
} from "@/lib/explore";

import { CategoryFilter } from "./CategoryFilter";
import { DateRange } from "./DateRange";
import { ExploreMap } from "./ExploreMap";
import { diningId, explorePins, sightId, type Filter } from "./explorePins";
import { ExploreSections, type SectionName } from "./ExploreSections";
import { PinPreview } from "./PinPreview";
import { PlaceSearch, placeLabel } from "./PlaceSearch";

type Phase =
  | { kind: "loading" }
  | { kind: "ok"; result: ExploreResult }
  | { kind: "choices"; detail: string; choices: ExplorePlace[] }
  | { kind: "bad_dates" }
  | { kind: "failed" };

const PILL =
  "inline-flex min-h-11 items-center gap-2 rounded-full px-5 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio)";

// "How it works" as the question-mark pill the review draws: words from 640 px, only the mark on a
// phone and again in the 472 px rail from 1280 px, where there is no room for the words.
function HelpLink() {
  return (
    <Link
      href="/how-it-works"
      className="border-border-primary text-text-primary hover:bg-bg-tertiary trip:size-11 trip:px-0 inline-flex size-11 items-center justify-center gap-2 rounded-full border text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio) sm:w-auto sm:px-4"
    >
      <CircleHelp className="size-4 shrink-0" aria-hidden="true" />
      <span className="trip:sr-only sr-only whitespace-nowrap sm:not-sr-only">How it works</span>
    </Link>
  );
}

function PlacePeek({ name, onOpen }: { name: string; onOpen: () => void }) {
  return (
    <div className="flex items-center gap-3 px-5 pb-3">
      <p className="font-display min-w-0 flex-1 truncate text-xl font-semibold">{name}</p>
      <button
        type="button"
        onClick={onOpen}
        className="bg-accent-primary text-text-on-accent inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full px-4 text-sm font-medium"
      >
        Open the places
        <ChevronUp className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}

// An element's height from what it holds, not from the box it is given: the heights of its
// children in the flow, the gap between them and its vertical padding.
export function contentHeight(element: HTMLElement): number {
  const style = getComputedStyle(element);
  const inFlow = [...element.children].filter(
    (child) => getComputedStyle(child).position !== "absolute",
  ) as HTMLElement[];
  const heights = inFlow.map((child) => child.getBoundingClientRect().height);
  const gap = Number.parseFloat(style.rowGap) || 0;
  const padding =
    (Number.parseFloat(style.paddingTop) || 0) + (Number.parseFloat(style.paddingBottom) || 0);
  const total = heights.reduce((sum, h) => sum + h, 0) + gap * Math.max(0, heights.length - 1);
  return Math.round(inFlow.length ? total + padding : element.offsetHeight);
}

// The selected item's card over the map: what it is, its name, its website and its source labels.
function selectedOf(result: ExploreResult | null, id: string | null) {
  if (!result || !id) return null;
  for (const venue of result.dining.venues) {
    if (diningId(venue.osm_id) === id) {
      return {
        eyebrow: "Selected place to eat",
        name: venue.name,
        website: venue.website,
        labels: result.dining.sources,
      };
    }
  }
  for (const sight of result.sights.sights) {
    if (sightId(sight.osm_id) === id) {
      return {
        eyebrow: "Selected sight",
        name: sight.name,
        website: sight.website,
        labels: result.sights.sources,
      };
    }
  }
  return null;
}

// Explore's place page (Page 6 review): from 1280 px the browse rail (search, Near me, filters,
// dates, source-labelled cards) beside an inset map; below it the map with the Peek / Half / Full
// sheet over it. One tree serves every width, so the map is never rebuilt on a resize. The answer
// is read in the browser through the site's own /api proxy (the page's address carries the place
// slug and the dates, never a position), so "Try again" asks again without leaving the page and
// each source keeps its own state. An unknown place shows the not-found page; a shared name asks
// which one; no section is ever "0 places" for a failure.
export function ExploreWorkspace({
  slug,
  from,
  to,
  place: known,
  choices,
}: {
  slug: string;
  from?: string;
  to?: string;
  /** The place the page already found on the list: its name shows before the answer arrives. */
  place?: ExplorePlace;
  /** A shared name, a country or a region: the page asks which place, and asks nothing else. */
  choices?: { detail: string; choices: ExplorePlace[] };
}) {
  const router = useRouter();
  const wide = useIsWide();
  // The answer belongs to the address and attempt it was asked for; any other is "loading", with no
  // state to reset in an effect.
  const [attempt, setAttempt] = useState(0);
  const asked = `${slug}|${from ?? ""}|${to ?? ""}|${attempt}`;
  const [answer, setAnswer] = useState<{ asked: string; phase: Phase } | null>(null);
  const phase: Phase = choices
    ? { kind: "choices", ...choices }
    : answer?.asked === asked
      ? answer.phase
      : { kind: "loading" };
  const setPhase = useCallback(
    (next: Phase | ((current: Phase) => Phase)) =>
      setAnswer((current) => {
        // An update from a function (a section's Try again) belongs to the answer it was asked
        // for: once the address has moved on, it is dropped, so it can't replace the new answer.
        if (typeof next === "function") {
          return current?.asked === asked ? { asked, phase: next(current.phase) } : current;
        }
        return { asked, phase: next };
      }),
    [asked],
  );
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [sheet, setSheet] = useState<SheetHeight>("half");
  const [retrying, setRetrying] = useState<SectionName[]>([]);
  const [missing, setMissing] = useState(false);
  const [mapStatus, setMapStatus] = useState<MapStatus>("loading");
  const [sheetPx, setSheetPx] = useState(0);
  const [overlayPx, setOverlayPx] = useState(0);
  const frame = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (choices) return; // nothing to load: the page asks which place
    const controller = new AbortController();
    void fetchExplore(slug, { from, to }, controller.signal).then((outcome: FetchOutcome) => {
      if (controller.signal.aborted) return;
      if (outcome.kind === "ok") setPhase({ kind: "ok", result: outcome.result });
      else if (outcome.kind === "not_found") setMissing(true);
      else if (outcome.kind === "choices") setPhase(outcome);
      else if (outcome.kind === "bad_dates") setPhase({ kind: "bad_dates" });
      else setPhase({ kind: "failed" });
    });
    return () => controller.abort();
  }, [slug, from, to, setPhase, choices]);

  const result = phase.kind === "ok" ? phase.result : null;
  const pins = useMemo(() => (result ? explorePins(result, filter) : []), [result, filter]);

  const retry = useCallback(
    async (section: SectionName) => {
      setRetrying((list) => [...list, section]);
      const outcome = await fetchExplore(slug, { from, to });
      if (outcome.kind === "ok") {
        const fresh = outcome.result;
        setPhase((current) =>
          current.kind === "ok"
            ? { kind: "ok", result: { ...current.result, [section]: fresh[section] } }
            : current,
        );
      }
      setRetrying((list) => list.filter((name) => name !== section));
    },
    [slug, from, to, setPhase],
  );

  // A pin or a card chosen: the card comes into view in the list.
  const select = useCallback((id: string | null) => {
    setSelectedId(id);
    if (id) {
      [...document.querySelectorAll<HTMLElement>("[data-item-id]")]
        .find((element) => element.dataset.itemId === id)
        ?.scrollIntoView?.({ block: "nearest" });
    }
  }, []);

  // How far the camera keeps clear of the sheet on a phone: its measured height, once its move has finished.
  useEffect(() => {
    const element = frame.current?.querySelector("[data-sheet]");
    if (!element) return;
    if (wide) return;
    const measure = () => setSheetPx(Math.round(element.getBoundingClientRect().height));
    const timer = setTimeout(measure, 300);
    return () => clearTimeout(timer);
  }, [wide, sheet, phase.kind]);

  // The height of the credit (and, when the map has failed, the message above it), so the sheet at
  // full height leaves room for it (`--map-overlay-h`). The failed map's column is stretched by
  // `inset-0` and lifted by the sheet's own height, so its own height can't be measured without a
  // loop (the sheet shrinks, the column shrinks, the sheet shrinks again). What is measured is what
  // it holds: its children's heights, the gap between them and its padding.
  useEffect(() => {
    const element = frame.current?.querySelector<HTMLElement>(
      ".maplibregl-ctrl-bottom-right, [data-map-fallback]",
    );
    if (!element) return;
    const measure = () =>
      setOverlayPx(
        element.hasAttribute("data-map-fallback") ? contentHeight(element) : element.offsetHeight,
      );
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    for (const child of element.children) observer.observe(child);
    return () => observer.disconnect();
  }, [mapStatus]);

  const place = result?.place ?? known ?? null;
  const choosing = phase.kind === "choices";
  const name = place ? placeLabel(place) : choosing ? "Choose a place" : "Explore a place";
  const selected = selectedOf(result, selectedId);

  // The not-found page, as for any unknown address (Next.js: notFound() renders the segment's
  // not-found boundary). https://nextjs.org/docs/app/api-reference/functions/not-found
  if (missing) notFound();

  const range = result ? { from: result.date_from, to: result.date_to } : { from, to };

  const rail = (
    <div className="trip:px-7 flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-4 pb-6 sm:px-6">
      <div className="bg-bg-secondary border-border-primary flex items-center justify-between gap-3 rounded-2xl border p-4">
        <div className="min-w-0">
          <p
            className={`font-display text-3xl leading-tight font-semibold ${place || choosing ? "" : "min-h-[2lh]"}`}
          >
            {place ? name : choosing ? "Choose a place" : "Loading the place"}
          </p>
          <p className="text-text-secondary text-sm">Dining and sights</p>
        </div>
        {place ? (
          <Link
            href={planHref(place.name)}
            className={`${PILL} bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover shrink-0`}
          >
            Plan a trip
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
        ) : null}
      </div>
      <PlaceSearch key={place?.slug ?? ""} initial={place ? placeLabel(place) : ""} />
      <DateRange
        from={range.from}
        to={range.to}
        onChange={(next) =>
          router.replace(`/explore/${slug}?from=${next.from}&to=${next.to}`, { scroll: false })
        }
      />
      <CategoryFilter value={filter} onChange={setFilter} />
      {phase.kind === "loading" ? (
        <div role="status" aria-busy="true" className="flex flex-col gap-3">
          <span className="sr-only">Loading the places</span>
          <Skeleton shape="card" />
          <Skeleton shape="card" />
          <Skeleton shape="card" />
        </div>
      ) : null}
      {phase.kind === "ok" ? (
        <ExploreSections
          result={phase.result}
          filter={filter}
          selectedId={selectedId}
          onSelect={(id) => select(id === selectedId ? null : id)}
          onRetry={(section) => void retry(section)}
          retrying={retrying}
        />
      ) : null}
      {phase.kind === "choices" ? (
        <section aria-labelledby="explore-choices" className="flex flex-col gap-3">
          <h2 id="explore-choices" className="font-display text-2xl font-semibold">
            {phase.detail}
          </h2>
          <ul className="flex flex-col gap-2">
            {phase.choices.map((choice) => (
              <li key={choice.slug}>
                <Link
                  href={`/explore/${choice.slug}`}
                  className="bg-bg-secondary border-border-primary hover:bg-bg-tertiary flex min-h-11 items-center rounded-2xl border px-4 text-base font-medium"
                >
                  {placeLabel(choice)}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {phase.kind === "bad_dates" ? (
        <div
          role="alert"
          className="bg-bg-tertiary border-status-warning flex flex-col gap-3 rounded-2xl border p-4"
        >
          <p className="text-status-warning font-semibold">Those dates can&apos;t be used</p>
          <p className="text-text-secondary text-sm">
            Choose dates from yesterday to a year ahead, no more than a month long.
          </p>
          <Link
            href={`/explore/${slug}`}
            className={`${PILL} border-border-control text-text-primary self-start border`}
          >
            Use the next {DEFAULT_RANGE_DAYS} days
          </Link>
        </div>
      ) : null}
      {phase.kind === "failed" ? (
        <div
          role="alert"
          className="bg-bg-tertiary border-status-warning flex flex-col gap-3 rounded-2xl border p-4"
        >
          <p className="text-status-warning font-semibold">Explore could not load this place</p>
          <p className="text-text-secondary text-sm">
            Layover could not reach its places service. Nothing is shown rather than a guess.
          </p>
          <button
            type="button"
            onClick={() => setAttempt((n) => n + 1)}
            className={`${PILL} border-border-control text-text-primary self-start border`}
          >
            Try again
          </button>
        </div>
      ) : null}
      <SiteFooter className="justify-start" flush />
    </div>
  );

  return (
    <div className="bg-bg-primary text-text-primary trip:grid trip:grid-cols-[var(--width-explore-rail)_minmax(0,1fr)] trip:grid-rows-[auto_minmax(0,1fr)] flex h-dvh flex-col overflow-hidden">
      <SiteHeader
        current="explore"
        end={<HelpLink />}
        className="trip:col-start-1 trip:row-start-1 trip:px-7 relative z-10 px-4 sm:px-6"
      />
      <main className="trip:col-span-2 trip:col-start-1 trip:row-span-2 trip:row-start-1 trip:grid trip:grid-cols-subgrid trip:grid-rows-subgrid flex min-h-0 flex-1 flex-col">
        <h1 className="sr-only">{name}</h1>
        <div
          ref={frame}
          data-map-frame
          data-sheet-frame
          data-sheet={sheet}
          style={{ "--map-overlay-h": `${overlayPx}px` } as React.CSSProperties}
          className="trip:contents relative min-h-0 flex-1"
        >
          <BottomSheet
            height={sheet}
            onHeightChange={setSheet}
            peek={<PlacePeek name={name} onOpen={() => setSheet("half")} />}
            className="bg-bg-primary! trip:relative trip:col-start-1 trip:row-start-2 trip:rounded-none trip:shadow-none"
          >
            {rail}
          </BottomSheet>
          <div className="trip:static trip:col-start-2 trip:row-span-2 trip:row-start-1 trip:py-(--space-map-surround) trip:pr-(--space-map-surround) absolute inset-0">
            <div className="border-border-primary trip:rounded-(--border-radius-map) trip:border relative size-full overflow-hidden">
              <ExploreMap
                className="size-full"
                pins={pins}
                selectedId={selectedId}
                onSelect={(id) => select(id)}
                center={place?.position ?? null}
                padding={wide ? {} : { bottom: sheetPx }}
                onStatus={setMapStatus}
                zoomControls={wide || sheet !== "full"}
              />
              {selected && place ? (
                <div className="trip:top-auto trip:bottom-14 absolute top-3 left-3 z-10 w-[calc(100%-5rem)] max-w-sm">
                  <PinPreview
                    place={place.name}
                    eyebrow={selected.eyebrow}
                    name={selected.name}
                    website={selected.website}
                    labels={selected.labels}
                    onClose={() => setSelectedId(null)}
                  />
                </div>
              ) : null}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
