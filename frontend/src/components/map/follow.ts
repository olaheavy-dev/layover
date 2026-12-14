import { createContext } from "react";

import type { SectionId } from "@/components/layout/SectionIndex";

import type { Padding } from "./camera";
import { arcEndPins, arcsOf } from "./marks/arcs";
import { comparePinsOf } from "./marks/compare";
import { dayRoutes, dayStopPins, shownRoute } from "./marks/routes";
import { pinsOf, type MapTrip, type Pin } from "./pins";

export type FollowEvent = "scroll" | "select" | "content" | "pan";

/**
 * The pins the camera frames for the section the traveller is reading. The place frames the chosen
 * place and the ends of its flight arc (so the arc and the plane are in view), the stay frames the
 * hotel, Compare frames the compared places and their arcs, and the days frame their pinned
 * stops. Every other section (or none) frames all the pins and arcs. A section with nothing of its
 * own falls back to all of them, so the map never empties.
 */
export function followTarget(section: SectionId | null, trip: MapTrip): Pin[] {
  const pins = pinsOf(trip);
  const arcs = arcsOf(trip);
  const centre = pins.filter((pin) => pin.kind === "centre");
  const own = (() => {
    switch (section) {
      case "place":
        // The place, its arc, and the faint arcs and compared places beside it, so every mark that
        // is drawn is inside the framed area and none falls under the caption or the credit.
        return centre.length > 0
          ? [...centre, ...arcEndPins(arcs), ...comparePinsOf(trip, true)]
          : [];
      case "stay":
        return pins.filter((pin) => pin.kind === "hotel");
      case "compare": {
        // Every compared place is framed, the chosen one too, whether or not it has a centre pin.
        const compared = comparePinsOf(trip, false);
        return compared.length > 0 ? [...compared, ...arcEndPins(arcs)] : [];
      }
      case "days": {
        // The stops of the one day the map draws, with the place and hotel pins beside them, so
        // none of those falls under the caption or the credit.
        const shown = shownRoute(dayRoutes(trip.days ?? []));
        return shown ? [...dayStopPins([shown]), ...pins] : [];
      }
      default:
        return [];
    }
  })();
  return own.length > 0
    ? own
    : [...pins, ...arcEndPins(arcs), ...comparePinsOf(trip, centre.length > 0)];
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
