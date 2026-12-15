"use client";

import { ChevronDown, ChevronUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useIsWide } from "@/components/map/useIsWide";

export type SheetHeight = "peek" | "half" | "full";
const HEIGHTS: SheetHeight[] = ["peek", "half", "full"];

// The three heights, as the CSS in globals.css draws them: peek is 6.5 rem, half is 58% of the map
// frame, and full leaves 5 rem of map above the sheet, so the credit and the map's top controls
// stay on screen (`--sheet-strip`). The numbers here must match that CSS; `TripSheet.test.tsx` reads globals.css and checks the pair.
const PEEK_REM = 6.5;
const HALF_SHARE = 0.58;
const STRIP_REM = 5;

/**
 * The lowest and highest height of the sheet for this frame, in px. The highest is the resting
 * full height: the strip above the sheet is the larger of 5 rem and the height of the caption and
 * credit (`overlay`, the page's `--map-overlay-h`) plus 1 rem, as globals.css has it, so a drag
 * never lifts the sheet over the caption.
 */
export function dragLimits(frame: number, rem: number, overlay = 0) {
  return {
    lowest: PEEK_REM * rem,
    highest: frame - Math.max(STRIP_REM * rem, overlay + rem),
  };
}

/** The height a drag released at `px` snaps to: the nearest of the three, for this frame. */
export function snapHeight(px: number, frame: number, rem: number, overlay = 0): SheetHeight {
  const at: Record<SheetHeight, number> = {
    peek: PEEK_REM * rem,
    half: HALF_SHARE * frame,
    full: dragLimits(frame, rem, overlay).highest,
  };
  return HEIGHTS.reduce((best, next) =>
    Math.abs(at[next] - px) < Math.abs(at[best] - px) ? next : best,
  );
}

// The height the page measured for the caption and the credit, from the frame's `--map-overlay-h`.
function overlayOf(element: HTMLElement | null): number {
  const value = element
    ?.closest<HTMLElement>("[data-sheet-frame]")
    ?.style.getPropertyValue("--map-overlay-h");
  return parseFloat(value ?? "") || 0;
}

// What shows when the sheet is at peek: the trip's name, how many facts are ready (never a count of
// 0), and the button that opens the sheet. Approved render copy.
export function PeekBar({
  name,
  factsReady,
  onOpen,
}: {
  name: string;
  factsReady?: number;
  onOpen: () => void;
}) {
  return (
    <div className="flex items-center gap-3 px-5 pb-3">
      <p className="flex min-w-0 flex-1 flex-col">
        <span className="font-display truncate text-xl font-semibold">{name}</span>
        {factsReady ? (
          <span className="text-text-secondary text-sm">
            {factsReady} {factsReady === 1 ? "fact" : "facts"} ready · Tap to view details
          </span>
        ) : null}
      </p>
      <button
        type="button"
        onClick={onOpen}
        className="bg-accent-primary text-text-on-accent inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full px-4 text-sm font-medium"
      >
        Open your trip
        <ChevronUp className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}

// The phone and tablet trip sheet (Page 2 review): a rounded panel over the bottom of the map with
// three heights. A traveller can drag the handle or press "Show more" and "Show less" (44 px each),
// which is the way for a keyboard or a switch. The sheet is only a sheet below 1280 px: the page's
// CSS (`trip:`) turns the same element into the floating panel from 1280 px, so the content is one
// tree and is never rebuilt on a resize. At peek the content is `inert` (not focusable, not read),
// so focus is never left under a sheet that hides it. The frame around it holds `data-sheet` and
// the height variables (globals.css), because the map's credit sits above the sheet's edge.
// The height is controlled by the page (`height`, `onHeightChange`); without them it keeps its own,
// starting at half.
export function TripSheet({
  height: given,
  onHeightChange,
  peek,
  className = "",
  children,
  ...rest
}: {
  height?: SheetHeight;
  onHeightChange?: (height: SheetHeight) => void;
  peek: React.ReactNode;
  className?: string;
  children: React.ReactNode;
} & Omit<React.ComponentProps<"div">, "children">) {
  const [own, setOwn] = useState<SheetHeight>("half");
  const height = given ?? own;
  const wide = useIsWide();
  const root = useRef<HTMLDivElement>(null);
  const lessButton = useRef<HTMLButtonElement>(null);
  const moreButton = useRef<HTMLButtonElement>(null);
  const pressed = useRef<"more" | "less" | null>(null);
  const refocus = useRef(false);

  function step(direction: "more" | "less") {
    pressed.current = direction;
    const next = HEIGHTS[index + (direction === "more" ? 1 : -1)];
    if (next) change(next);
  }
  function change(next: SheetHeight) {
    setOwn(next);
    onHeightChange?.(next);
  }
  const index = HEIGHTS.indexOf(height);

  // "Open your trip" is in the peek bar, which goes when the sheet opens: hand focus to a button
  // that stays.
  useEffect(() => {
    if (height !== "peek" && refocus.current) {
      refocus.current = false;
      lessButton.current?.focus();
    }
    // A button that has just reached its end is disabled and would drop focus: hand it to the
    // other one.
    if (pressed.current === "less" && height === "peek") moreButton.current?.focus();
    if (pressed.current === "more" && height === "full") lessButton.current?.focus();
    pressed.current = null;
  }, [height]);

  // Dragging the handle: the sheet follows the finger with no animation, then snaps to the nearest
  // height. A scroll inside the sheet is not a drag: only the handle starts one.
  const drag = useRef<{ startY: number; startHeight: number; frame: number } | null>(null);
  function onPointerDown(event: React.PointerEvent<HTMLDivElement>) {
    const element = root.current;
    const frame = element?.offsetParent?.clientHeight ?? 0;
    if (!element || frame === 0) return;
    drag.current = { startY: event.clientY, startHeight: element.offsetHeight, frame };
    event.currentTarget.setPointerCapture?.(event.pointerId);
    element.style.transition = "none";
    // The map's credit is positioned from the frame's `--sheet-h`: during a drag the frame
    // follows the sheet at once (no animation), so the sheet never covers the credit.
    element.closest<HTMLElement>("[data-sheet-frame]")?.setAttribute("data-sheet-dragging", "");
  }
  function dragged(event: React.PointerEvent<HTMLDivElement>): number | null {
    const state = drag.current;
    if (!state) return null;
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    const { lowest, highest } = dragLimits(state.frame, rem, overlayOf(root.current));
    return Math.min(highest, Math.max(lowest, state.startHeight + state.startY - event.clientY));
  }
  function onPointerMove(event: React.PointerEvent<HTMLDivElement>) {
    const next = dragged(event);
    if (next === null || !root.current) return;
    root.current.style.height = `${next}px`;
    root.current
      .closest<HTMLElement>("[data-sheet-frame]")
      ?.style.setProperty("--sheet-h", `${next}px`);
  }
  function onPointerUp(event: React.PointerEvent<HTMLDivElement>) {
    const next = dragged(event);
    const state = drag.current;
    drag.current = null;
    const element = root.current;
    if (!element || next === null || !state) return;
    element.style.transition = "";
    element.style.height = "";
    const frame = element.closest<HTMLElement>("[data-sheet-frame]");
    frame?.style.removeProperty("--sheet-h");
    frame?.removeAttribute("data-sheet-dragging");
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    change(snapHeight(next, state.frame, rem, overlayOf(element)));
  }

  return (
    <div
      {...rest}
      ref={root}
      data-sheet={height}
      className={`bg-bg-secondary trip:h-auto trip:max-h-none motion-ok:transition-[height] absolute inset-x-0 bottom-0 z-10 flex h-(--sheet-h) max-h-[calc(100%-var(--sheet-strip))] min-h-0 flex-col overflow-hidden rounded-t-3xl shadow-(--shadow-lg) duration-(--duration-sheet) ease-(--easing-studio) ${className}`}
    >
      <div className="trip:hidden flex shrink-0 items-center justify-between pr-2 pl-4">
        {/* The grabber: a drag target only. Keyboards and switches use the two buttons. */}
        <div
          data-sheet-handle
          aria-hidden="true"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          className="flex h-11 flex-1 touch-none items-center justify-center"
        >
          <span className="bg-border-primary h-1 w-10 rounded-full" />
        </div>
        <button
          ref={lessButton}
          type="button"
          aria-label="Show less"
          disabled={index === 0}
          onClick={() => step("less")}
          className="text-text-primary hover:bg-bg-tertiary inline-flex size-11 items-center justify-center rounded-full disabled:opacity-40"
        >
          <ChevronDown className="size-5" aria-hidden="true" />
        </button>
        <button
          ref={moreButton}
          type="button"
          aria-label="Show more"
          disabled={index === HEIGHTS.length - 1}
          onClick={() => step("more")}
          className="text-text-primary hover:bg-bg-tertiary inline-flex size-11 items-center justify-center rounded-full disabled:opacity-40"
        >
          <ChevronUp className="size-5" aria-hidden="true" />
        </button>
      </div>
      {height === "peek" ? (
        <div
          className="trip:hidden"
          onClickCapture={() => {
            refocus.current = true;
          }}
        >
          {peek}
        </div>
      ) : null}
      <div
        data-sheet-content
        inert={!wide && height === "peek"}
        className="trip:flex flex min-h-0 flex-1 flex-col"
      >
        {children}
      </div>
    </div>
  );
}
