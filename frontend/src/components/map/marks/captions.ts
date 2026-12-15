import type { Arc } from "./arcs";
import type { DayRoute } from "./routes";

// The words that keep the marks honest (approved Page 2 and Page 3 wording; the map's credit sits
// beside them in full, owner's answer to Question 7, 14 Dec 2026).
export const MAP_CAPTIONS = {
  arc: "Arc is a symbol, not the flight path",
  route: "Order of stops, not a walking route",
} as const;

/** The captions for the marks that are drawn: none for an arc or a line the map does not show. */
export function captionsFor(arcs: Arc[], routes: DayRoute[]): string[] {
  return [
    ...(arcs.length > 0 ? [MAP_CAPTIONS.arc] : []),
    ...(routes.some((route) => route.line) ? [MAP_CAPTIONS.route] : []),
  ];
}
