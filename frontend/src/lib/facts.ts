/**
 * The facts route (`POST /v1/trips/{id}/facts`): the website asks for the cards of the trip's
 * place and reads them as server-sent events, each as it arrives.
 *
 * The events, the widgets and the place are the generated contract's types. What arrives is still
 * checked before it is used: anything that is not one of the four events is left out.
 */
import type { components } from "@/lib/api/schema";
import type { ChatWidget } from "@/lib/chat/client";

export type TripPlace = components["schemas"]["TripPlace"];
export type PlaceRef = components["schemas"]["PlaceRef"];

export const FACT_KINDS = [
  "map",
  "place_intro",
  "climate_chart",
  "sea_conditions",
  "daylight",
  "time_difference",
  "public_holidays",
  "money",
  "advice_card",
] as const satisfies readonly components["schemas"]["FactAbsent"]["kind"][];
export type FactKind = components["schemas"]["FactAbsent"]["kind"];

// The facts that need the traveller's month (spec 6b.5; `DATED_KINDS`, contract/facts.py).
export const DATED_KINDS: ReadonlySet<FactKind> = new Set([
  "climate_chart",
  "sea_conditions",
  "daylight",
  "time_difference",
  "public_holidays",
]);

export type FactWidget = Extract<ChatWidget, { kind: FactKind }>;

type Schemas = components["schemas"];
export type FactEvent =
  Schemas["FactsStart"] | Schemas["FactReady"] | Schemas["FactAbsent"] | Schemas["FactsDone"];

export function isFactKind(value: unknown): value is FactKind {
  return (FACT_KINDS as readonly unknown[]).includes(value);
}

export function isFact(widget: ChatWidget): widget is FactWidget {
  return isFactKind(widget.kind);
}

/** The place a card says it is about. Money and the other fact cards carry it (step 3). */
export function aboutOf(widget: ChatWidget): PlaceRef | null {
  return (widget as { about?: PlaceRef | null }).about ?? null;
}

/** A trip's place as one string. The country is part of it: one ID can be listed under two
 * countries (Jerusalem). */
export function listingOf(place: { id: string; country: string }): string {
  return JSON.stringify([place.id, place.country]);
}

/** Whether a card says it is about this listing of the place. */
export function isAbout(widget: ChatWidget, place: { id: string; country: string }): boolean {
  const about = aboutOf(widget);
  return about !== null && listingOf(about) === listingOf(place);
}

/** The facts route answered with an error status (409 while a run is already going). */
export class FactsError extends Error {
  constructor(readonly status: number) {
    super(`The facts route answered ${status}.`);
    this.name = "FactsError";
  }
}

// An event as the contract has it, or null: anything else is left out, never guessed at.
function factEvent(value: unknown): FactEvent | null {
  if (typeof value !== "object" || value === null) return null;
  const event = value as Record<string, unknown>;
  if (typeof event.place_id !== "string" || event.place_id === "") return null;
  switch (event.type) {
    case "start":
      // A kind the website does not know is left out on its own: the month still has to be read.
      return (typeof event.month_key === "string" || event.month_key === null) &&
        Array.isArray(event.kinds)
        ? ({ ...event, kinds: event.kinds.filter(isFactKind) } as FactEvent)
        : null;
    case "fact": {
      const widget = event.widget as { kind?: unknown } | null | undefined;
      return isFactKind(widget?.kind) ? (event as FactEvent) : null;
    }
    case "absent":
      return isFactKind(event.kind) ? (event as FactEvent) : null;
    case "done":
      return event as FactEvent;
    default:
      return null;
  }
}

// One frame's `data:` lines as an event.
function eventOfFrame(frame: string): FactEvent | null {
  const data = frame
    .split("\n")
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice("data:".length))
    .join("\n");
  return data.trim() === "" ? null : factEvent(JSON.parse(data));
}

/**
 * Asks for the trip's facts and yields each event. It throws a `FactsError` for an error status,
 * and whatever `fetch` or the stream throws for a lost connection. A stream that ends without a
 * `done` event was cut short: the caller checks for it.
 */
export async function* streamFacts(
  tripId: string,
  retry?: FactKind,
  send: typeof fetch = (input, init) => fetch(input, init),
): AsyncGenerator<FactEvent> {
  const response = await send(`/api/v1/trips/${encodeURIComponent(tripId)}/facts`, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "text/event-stream" },
    body: JSON.stringify({ retry: retry ?? null }),
  });
  if (!response.ok || !response.body) {
    await response.body?.cancel();
    throw new FactsError(response.status);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const event = eventOfFrame(frame);
        if (event) yield event;
      }
    }
  } finally {
    // A caller that stops early (a new place) closes the request.
    void reader.cancel().catch(() => {});
  }
}
