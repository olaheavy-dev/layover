"use client";

import { useEffect, useId, useRef, useState } from "react";

// How long the tooltip stays open after the mouse leaves, so the pointer can cross the gap between
// the word and the tooltip (WCAG 1.4.13, hoverable). Entering either one cancels the close.
const CLOSE_DELAY_MS = 300;

// The word of a source label ("Cached") with its age in a tooltip (decision 0025). The trigger can
// be reached with Tab (it is the word; the icon beside it is only a mark), and the tooltip's text is its accessible description, so a screen reader
// reads it whether or not it is open (aria-describedby). It follows WCAG 1.4.13, Content on Hover
// or Focus: it opens on hover, on keyboard focus and on a tap; Escape, a second tap, moving away or
// tapping elsewhere closes it (dismissable); the pointer can move onto it without it closing
// (hoverable); it stays until one of those happens (persistent). It sits above the label, clear of the
// 44 px box a touch row gives the source link beside it (it reaches 14 px above the word's line), so it never
// covers that link.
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
  const closing = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancelClose = () => {
    if (closing.current) clearTimeout(closing.current);
    closing.current = null;
  };
  useEffect(() => cancelClose, []);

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
        role="tooltip"
        hidden={!open}
        className="bg-bg-secondary border-border-primary text-text-primary absolute bottom-full left-0 z-20 mb-4 w-max max-w-56 rounded-md border px-2 py-1 text-xs shadow-md"
      >
        {age}
      </span>
    </span>
  );
}
