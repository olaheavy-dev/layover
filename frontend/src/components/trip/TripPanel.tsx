"use client";

import { ChevronRight, X } from "lucide-react";
import { useEffect, useRef } from "react";

import { TripSheet, type SheetHeight } from "./TripSheet";

// The trip panel (Page 2 review): from 1280 px it floats over the left of the map, 26rem wide and
// inset 14 px, with × to hide it and a pill ("Open your trip") to bring it back; the two hand focus
// to each other, so the keyboard never loses its place. Below 1280 px it is not a floating panel:
// the same element is the phone sheet (`TripSheet`: peek, half and full over the bottom of the map)
// and × and the pill do not show.
// The title is plain text, not a heading: the page owns the one h1.
export function TripPanel({
  title,
  open,
  onClose,
  onOpen,
  sheetHeight,
  onSheetHeight,
  peek,
  children,
}: {
  title: string;
  open: boolean;
  onClose: () => void;
  onOpen: () => void;
  // The phone sheet's height, kept by the page so the map and its credit can follow it.
  sheetHeight?: SheetHeight;
  onSheetHeight?: (height: SheetHeight) => void;
  peek?: React.ReactNode;
  children: React.ReactNode;
}) {
  const closeButton = useRef<HTMLButtonElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  // Focus moves only after the traveller opens or closes the panel, never when it first draws.
  const previous = useRef(open);
  useEffect(() => {
    if (previous.current === open) return;
    previous.current = open;
    (open ? closeButton : openButton).current?.focus();
  }, [open]);

  return (
    <>
      {open ? null : (
        <button
          ref={openButton}
          type="button"
          onClick={onOpen}
          className="bg-bg-secondary text-text-primary border-border-primary trip:inline-flex absolute top-(--space-panel-inset) left-(--space-panel-inset) z-10 hidden min-h-11 items-center gap-1.5 rounded-full border px-4 text-sm font-medium shadow-(--shadow-md)"
        >
          Open your trip
          <ChevronRight className="size-4" aria-hidden="true" />
        </button>
      )}
      <TripSheet
        data-panel-body
        height={sheetHeight}
        onHeightChange={onSheetHeight}
        peek={peek ?? null}
        className={`trip:absolute trip:top-(--space-panel-inset) trip:bottom-(--space-panel-inset) trip:left-(--space-panel-inset) trip:z-10 trip:w-(--width-trip-panel) trip:flex-none trip:rounded-2xl trip:shadow-(--shadow-lg) ${
          open ? "" : "trip:hidden"
        }`}
      >
        <div className="trip:flex hidden items-center justify-between gap-3 px-5 pt-4 pb-2">
          <p className="font-display text-2xl font-semibold">{title}</p>
          <button
            ref={closeButton}
            type="button"
            aria-label="Hide trip details"
            onClick={onClose}
            className="text-text-primary hover:bg-bg-tertiary inline-flex size-11 shrink-0 items-center justify-center rounded-full transition-colors duration-(--duration-fast) ease-(--easing-studio)"
          >
            <X className="size-5" aria-hidden="true" />
          </button>
        </div>
        {children}
      </TripSheet>
    </>
  );
}
