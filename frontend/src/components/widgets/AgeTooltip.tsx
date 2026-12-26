"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";

// How long the tooltip stays open after the mouse leaves, so the pointer can cross the gap between
// the word and the tooltip (WCAG 1.4.13, hoverable). Entering either one cancels the close.
const CLOSE_DELAY_MS = 300;

// The least space kept between the tooltip and the edge of the screen, in pixels.
const EDGE_MARGIN_PX = 8;

// The space between the tooltip and the label it opens below, in pixels.
const BELOW_GAP_PX = 4;

// Where a tooltip would be cut off, above and below: the screen, and every box round it that
// scrolls or hides what runs over its edge (the chat, the trip panel, the phone's sheet).
function shownBetween(element: Element): [number, number] {
  let top = 0;
  let bottom = document.documentElement.clientHeight;
  for (let box = element.parentElement; box; box = box.parentElement) {
    if (box === document.documentElement || box === document.body) break;
    const overflow = getComputedStyle(box).overflowY;
    if (!overflow || overflow === "visible") continue;
    const edges = box.getBoundingClientRect();
    top = Math.max(top, edges.top);
    bottom = Math.min(bottom, edges.bottom);
  }
  return [top, bottom];
}

// Puts an open tooltip where none of it is cut off. It starts above the word, from the word's left
// edge; if it runs past the right edge, it is anchored to the word's right edge instead; if it then
// runs past the left edge, it is moved in by the amount it overflows.
function place(el: HTMLElement) {
  const screen = document.documentElement.clientWidth;
  el.style.left = "0px";
  el.style.right = "auto";
  if (el.getBoundingClientRect().right > screen - EDGE_MARGIN_PX) {
    el.style.left = "auto";
    el.style.right = "0px";
    const overflow = EDGE_MARGIN_PX - el.getBoundingClientRect().left;
    if (overflow > 0) el.style.right = `${-overflow}px`;
  }
  el.style.top = "";
  el.style.bottom = "";
  el.style.marginBottom = "";
  const [top, bottom] = shownBetween(el);
  const above = el.getBoundingClientRect();
  if (above.top >= top) return;
  const word = el.parentElement!.getBoundingClientRect();
  const label = el.closest("[data-source-label]") ?? el.parentElement!;
  const under = Math.max(
    label.getBoundingClientRect().bottom,
    label.querySelector("a")?.getBoundingClientRect().bottom ?? 0,
  );
  // Cut off on both sides: it takes the side with more of it showing.
  if (bottom - under - BELOW_GAP_PX < Math.min(above.height, above.bottom - top)) return;
  el.style.top = `${under - word.top + BELOW_GAP_PX}px`;
  el.style.bottom = "auto";
  el.style.marginBottom = "0px";
}

// The word of a source label ("Cached") with its age in a tooltip (decision 0025). The trigger can
// be reached with Tab (it is the word; the icon beside it is only a mark), and the tooltip's text is its accessible description, so a screen reader
// reads it whether or not it is open (aria-describedby). It follows WCAG 1.4.13, Content on Hover
// or Focus: it opens on hover, on keyboard focus and on a tap; Escape, a second tap, moving away or
// tapping elsewhere closes it (dismissable); the pointer can move onto it without it closing
// (hoverable); it stays until one of those happens (persistent). It sits above the label, clear of the
// 44 px box a touch row gives the source link beside it (it reaches 14 px above the word's line), so it never
// covers that link. With no room there, where it would be cut off (#422), it opens below the whole
// label, the link's box included. It stays inside the screen: it grows to the right of the word, grows to the left
// instead when a right-aligned label is near the right edge, and is nudged in if that is still not enough.
export function AgeTooltip({
  word,
  age,
  children,
}: {
  word: string;
  age: string;
  children?: React.ReactNode;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  // Whether the tooltip was already open when the pointer went down: a tap focuses the trigger
  // (which opens it) before its click, so the click needs this to know a second tap from a first.
  const wasOpen = useRef(false);
  const tip = useRef<HTMLSpanElement>(null);
  const closing = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancelClose = () => {
    if (closing.current) clearTimeout(closing.current);
    closing.current = null;
  };
  useEffect(() => cancelClose, []);

  // Placed when it opens, and again on every scroll while it is open, since a scroll moves the word
  // towards or away from an edge. A scroll does not bubble, so it is heard on the way down.
  useLayoutEffect(() => {
    const el = tip.current;
    if (!open || !el) return;
    const again = () => place(el);
    again();
    document.addEventListener("scroll", again, { capture: true, passive: true });
    return () => document.removeEventListener("scroll", again, { capture: true });
  }, [open, age]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <span
      className="relative inline-flex items-start gap-1"
      onPointerEnter={(event) => {
        if (event.pointerType === "mouse") cancelClose();
      }}
      onPointerLeave={(event) => {
        if (event.pointerType !== "mouse") return;
        cancelClose();
        closing.current = setTimeout(() => setOpen(false), CLOSE_DELAY_MS);
      }}
    >
      {children}
      <span
        tabIndex={0}
        aria-describedby={id}
        className="focus-visible:outline-border-focus cursor-help rounded-sm underline decoration-dotted underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2"
        onPointerEnter={(event) => {
          if (event.pointerType === "mouse") setOpen(true);
        }}
        onPointerDown={() => {
          wasOpen.current = open;
        }}
        onFocus={() => {
          cancelClose();
          setOpen(true);
        }}
        onBlur={() => setOpen(false)}
        onClick={() => {
          cancelClose();
          setOpen(!wasOpen.current);
        }}
      >
        {word}
      </span>
      <span
        id={id}
        ref={tip}
        role="tooltip"
        hidden={!open}
        className="bg-bg-secondary border-border-primary text-text-primary absolute bottom-full left-0 z-20 mb-4 w-max max-w-56 rounded-md border px-2 py-1 text-xs shadow-md"
      >
        {age}
      </span>
    </span>
  );
}
