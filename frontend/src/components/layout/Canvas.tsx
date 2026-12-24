"use client";

import Link from "next/link";
import { useContext, useEffect, useRef, useState } from "react";

import { SectionReportContext } from "@/components/map/follow";

import { CONTAINER, ORDER, SectionIndex, type SectionId } from "./SectionIndex";
import { useRestoredScroll } from "./useRestoredScroll";

// The right-hand side on desktop, the Trip tab on a phone. One canvas that scrolls, with the
// section index sticky at the top. With no children it shows the empty state from the welcome
// board, with the honesty line and the link to How Layover works.
//
// The index marks the section in view. A thin reading line sits just under the sticky index; the
// section that crosses it is the current one (an IntersectionObserver; a small scroll listener marks the last section at the end of the canvas).
// Until a section crosses it, the first one is marked. A page can still force one with `current`.
// Two cases the line cannot see are handled by hand. At the very end of the canvas the last
// section is marked, because a short last section may never reach the line. And a click on an
// index link scrolls inside the canvas only (the browser's own anchor jump also scrolls the page
// wrapper and pushes the top bar off screen), marks that section, and keeps it marked until the
// traveller scrolls away.
// Docs: https://developer.mozilla.org/en-US/docs/Web/API/Intersection_Observer_API
// Sections scroll into view with this much space above them (`scroll-mt-16` in sections.tsx, 4rem
// at 16 px). The band must end below it, or a section scrolled to its own top lands on the band's
// edge, where a fraction of a pixel decides whether it counts (short canvases, such as the phone
// map's panel, have a band no thicker than its minimum).
export const SECTION_SCROLL_MARGIN_PX = 64;
const BAND_SLACK_PX = 8;

// The reading band as an IntersectionObserver rootMargin, in pixels. It runs from just under the
// sticky index (48 px) to 10% of the canvas height, and is never thinner than 24 px (the scroll margin below plus a little slack). The margin is
// computed here because the spec resolves a percentage against the root's width, not its height
// (https://w3c.github.io/IntersectionObserver/#dom-intersectionobserverinit-rootmargin).
export function readingBand(height: number): string {
  const end = Math.max(height * 0.1, SECTION_SCROLL_MARGIN_PX + BAND_SLACK_PX);
  const bottom = Math.max(Math.round(height - end), 0);
  return `-48px 0px ${bottom === 0 ? "0px" : `-${bottom}px`} 0px`;
}

// The space left between the sticky index and the top of a section it scrolls to.
const SECTION_GAP_PX = 12;

// Scrolls the canvas so a section's top sits a little below the sticky index.
function scrollToSection(root: HTMLElement, target: HTMLElement) {
  const bar = root.querySelector("nav")?.getBoundingClientRect().height ?? 0;
  const top =
    root.scrollTop +
    target.getBoundingClientRect().top -
    root.getBoundingClientRect().top -
    bar -
    SECTION_GAP_PX;
  // jsdom has no scrollTo.
  root.scrollTo?.({ top });
}

// Any part of the element is inside the canvas's visible box.
function inView(root: HTMLElement, element: HTMLElement): boolean {
  const box = element.getBoundingClientRect();
  const view = root.getBoundingClientRect();
  return box.bottom > view.top && box.top < view.bottom;
}

// The leading section is the left column of a two-column layout: another section sits to its right.
function sideBySide(root: HTMLElement, leading: SectionId, ids: SectionId[]): boolean {
  const lead = root.querySelector<HTMLElement>(`#${leading}`)?.getBoundingClientRect();
  if (!lead) return false;
  return ids.some((id) => {
    if (id === leading) return false;
    const box = root.querySelector<HTMLElement>(`#${id}`)?.getBoundingClientRect();
    return box !== undefined && box.left >= lead.right - 1;
  });
}

export function Canvas({
  sections = [],
  place,
  current,
  order = ORDER,
  leading,
  top,
  contained = false,
  goTo,
  children,
}: {
  sections?: SectionId[];
  place?: string;
  current?: SectionId;
  // The index's order, when the page lists the sections in its own order (the shared trip).
  order?: SectionId[];
  // A section that is the left column of a two-column layout. While it crosses the reading line it
  // stays current, though the right column's sections cross it too (they are beside it, not after it).
  leading?: SectionId;
  // What scrolls above the sticky index (the shared trip's masthead).
  top?: React.ReactNode;
  // The shared trip's centred container, in place of the panel's padding.
  contained?: boolean;
  // A section the page asks to be shown (the trip's place, when the traveller opens the Trip tab
  // to see new facts). A new `n` asks again. Focus stays where it is.
  goTo?: { id: SectionId; n: number };
  children?: React.ReactNode;
}) {
  const scroller = useRef<HTMLElement>(null);
  const [seen, setSeen] = useState<SectionId | null>(null);
  const [atEnd, setAtEnd] = useState(false);
  const [pinned, setPinned] = useState<SectionId | null>(null);
  const pinnedTop = useRef(0);
  const pinnedId = useRef<SectionId | null>(null);
  const pin = (id: SectionId | null) => {
    pinnedId.current = id;
    setPinned(id);
  };
  const report = useContext(SectionReportContext);
  // The sections as the index lists them, in journey order.
  const shown = order.filter((id) => sections.includes(id));
  const key = shown.join(",");

  useEffect(() => {
    const root = scroller.current;
    if (!root || typeof IntersectionObserver === "undefined") return;
    const ids = key === "" ? [] : (key.split(",") as SectionId[]);
    let observer: IntersectionObserver | undefined;
    let height = -1;
    // Builds the observer for the canvas's current height; a resize builds it again.
    const build = () => {
      observer?.disconnect();
      height = root.clientHeight;
      const onLine = new Set<SectionId>();
      const rects = new Map<SectionId, { left: number; right: number }>();
      observer = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            const id = ids.find((candidate) => candidate === entry.target.id);
            if (!id) continue;
            if (entry.boundingClientRect) rects.set(id, entry.boundingClientRect);
            if (entry.isIntersecting) onLine.add(id);
            else onLine.delete(id);
          }
          // Both on the line at once: the later section is the one the traveller has scrolled to.
          let latest = ids.filter((id) => onLine.has(id)).at(-1);
          // Unless it is beside the leading section, which then stays current while it is on the line.
          const lead = leading ? rects.get(leading) : undefined;
          const beside = latest ? rects.get(latest) : undefined;
          if (leading && latest && latest !== leading && onLine.has(leading) && lead && beside) {
            if (beside.left >= lead.right - 1) latest = leading;
          }
          if (latest) setSeen(latest);
        },
        { root, rootMargin: readingBand(height) },
      );
      for (const id of ids) {
        const element = root.querySelector(`#${id}`);
        if (element) observer.observe(element);
      }
    };
    build();
    const resize =
      typeof ResizeObserver === "undefined"
        ? undefined
        : new ResizeObserver(() => {
            if (root.clientHeight !== height) build();
          });
    resize?.observe(root);
    return () => {
      resize?.disconnect();
      observer?.disconnect();
    };
  }, [key, leading]);

  // A section named in the URL hash is pinned on load, in two columns (the same rule as a click).
  useEffect(() => {
    const root = scroller.current;
    const id = shown.find((candidate) => `#${candidate}` === window.location.hash);
    if (!root || !leading || !id || !sideBySide(root, leading, shown)) return;
    const target = root.querySelector<HTMLElement>(`#${id}`);
    if (!target) return;
    // The browser's own jump may not have happened (the section can arrive after the page loads).
    if (!inView(root, target)) scrollToSection(root, target);
    pinnedTop.current = root.scrollTop;
    pin(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, leading]);

  // The canvas's place while it could be seen.
  const lastTop = useRef<number | null>(null);
  useRestoredScroll(scroller, (box) => {
    if (lastTop.current !== null) box.scrollTop = lastTop.current;
  });

  useEffect(() => {
    const root = scroller.current;
    if (!root) return;
    const onScroll = () => {
      // A hidden canvas (the Chat tab is showing) has no size, and no place of its own.
      if (root.clientHeight > 0) lastTop.current = root.scrollTop;
      // Only when there is something to scroll: a canvas that fits has no end to reach.
      setAtEnd(
        root.scrollHeight > root.clientHeight &&
          root.scrollTop + root.clientHeight >= root.scrollHeight - 1,
      );
      // A scroll that is not the one our own click made releases the clicked section, except in two
      // columns, where it stays current while any part of it is in view.
      const id = pinnedId.current;
      if (id && Math.abs(root.scrollTop - pinnedTop.current) > 1) {
        const target = root.querySelector<HTMLElement>(`#${id}`);
        const keep = leading && target && sideBySide(root, leading, shown) && inView(root, target);
        if (!keep) pin(null);
      }
    };
    onScroll();
    root.addEventListener("scroll", onScroll, { passive: true });
    return () => root.removeEventListener("scroll", onScroll);
    // `shown` is made from `key`; the effect rebuilds when the sections or the leading one change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, leading]);

  // After the scroll listener above, so the section is marked before the scroll is heard. The jump
  // is instant, so there is no motion to reduce.
  // The last request shown: effects run again when a page Next kept hidden is shown again.
  const went = useRef<number | null>(null);
  useEffect(() => {
    const root = scroller.current;
    const target = goTo ? root?.querySelector<HTMLElement>(`#${goTo.id}`) : null;
    if (!goTo || !root || !target || goTo.n === went.current) return;
    went.current = goTo.n;
    scrollToSection(root, target);
    pinnedTop.current = root.scrollTop;
    // The request wins over the place kept from before the canvas was hidden.
    lastTop.current = root.scrollTop;
    pin(goTo.id);
    report?.(goTo.id, "scroll");
    // Only a new request moves the canvas.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [goTo?.n]);

  // The map follows the section the traveller scrolls to; a click is reported as a choice, below.
  useEffect(() => {
    if (seen && pinned === null) report?.(seen, "scroll");
    // Only a new section seen is a scroll: a click's pin being released is not.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seen]);

  function onIndexClick(event: React.MouseEvent<HTMLElement>) {
    // Let the browser handle a modified or non-primary click (new tab, new window, download).
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    const root = scroller.current;
    const link = (event.target as HTMLElement).closest("nav a[href^='#']");
    if (!root || !link) return;
    const id = shown.find((candidate) => `#${candidate}` === link.getAttribute("href"));
    const target = id ? root.querySelector<HTMLElement>(`#${id}`) : null;
    if (!id || !target) return;
    event.preventDefault();
    scrollToSection(root, target);
    pinnedTop.current = root.scrollTop;
    pin(id);
    report?.(id, "select");
    // The anchor jump would have moved focus to the section; do it here without scrolling again.
    root.querySelector<HTMLElement>(`#${id}-title`)?.focus({ preventScroll: true });
    history.replaceState(null, "", `#${id}`);
  }

  const marked = current ?? pinned ?? (atEnd ? shown.at(-1) : undefined) ?? seen ?? shown[0];

  return (
    // The click handler only catches clicks that bubble up from the index links inside.
    <section
      ref={scroller}
      aria-label="Your trip"
      onClick={onIndexClick}
      className="bg-bg-primary flex min-h-0 flex-1 flex-col overflow-y-auto"
    >
      {top}
      <SectionIndex
        sections={sections}
        place={place}
        current={marked}
        order={order}
        contained={contained}
      />
      <div
        className={
          contained
            ? `mx-auto flex w-full flex-col gap-6 py-6 ${CONTAINER}`
            : "flex flex-col gap-6 p-4 lg:p-6"
        }
      >
        {children ?? (
          <div className="flex flex-col items-start gap-2">
            <h2 className="font-display text-xl font-semibold">Your trip</h2>
            <p className="text-text-secondary text-sm">
              Your plan, prices and place facts appear here as we talk.
            </p>
            <p className="text-sm">
              <span>Every figure shows where it came from and how old it is.</span>{" "}
              <Link href="/how-it-works" className="text-text-link underline">
                How Layover works
              </Link>
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
