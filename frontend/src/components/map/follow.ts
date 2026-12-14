import { createContext } from "react";

import type { SectionId } from "@/components/layout/SectionIndex";
import type { Trip } from "@/lib/samples";

import type { Padding } from "./camera";
import { pinsOf, type Pin } from "./pins";

export type FollowEvent = "scroll" | "select" | "content" | "pan";

/**
 * The pins the camera frames for the section the traveller is reading: the place frames the chosen
 * place, the stay frames the hotel, and every other section (or none) frames all of them. A
 * section with no pin of its own falls back to all of them, so the map never empties.
 */
export function followTarget(section: SectionId | null, trip: Pick<Trip, "place_widgets">): Pin[] {
  const pins = pinsOf(trip);
  const own =
    section === "place"
      ? pins.filter((pin) => pin.kind === "centre")
      : section === "stay"
        ? pins.filter((pin) => pin.kind === "hotel")
        : [];
  return own.length > 0 ? own : pins;
}

/** Only the traveller's own reading moves the map: a scroll or a choice. New content never does. */
export function shouldFollow(event: FollowEvent): boolean {
  return event === "scroll" || event === "select";
}

/**
 * One step of the follow rule. A hand pan pauses following; the next selection (a click on the
 * index) lifts the pause. A scroll does not, because the traveller has just moved the map by hand.
 */
export function stepFollow(
  paused: boolean,
  event: FollowEvent,
): { paused: boolean; follow: boolean } {
  const next = event === "pan" ? true : event === "select" ? false : paused;
  return { paused: next, follow: !next && shouldFollow(event) };
}

/** The camera's padding that keeps the pins clear of the panel (wide screens) or the sheet (phones). */
export function paddingFor(layout: "panel" | "sheet", size: number): Padding {
  if (size <= 0) return {};
  return layout === "panel" ? { left: size } : { bottom: size };
}

/**
 * How the panel's index tells the map which section the traveller is reading ("scroll") or picked
 * ("select"). The page provides it; without one, the index just works and the map stays put.
 */
export const SectionReportContext = createContext<
  ((section: SectionId, event: "scroll" | "select") => void) | null
>(null);
