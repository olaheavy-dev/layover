// Test helpers for the facts route: places, cards from the shared samples with the place they are
// about, and a fake fetch whose streams the test writes one event at a time.
import { readFileSync } from "node:fs";
import path from "node:path";

import type { FactKind, FactWidget, TripPlace } from "./facts";

export const LISBON: TripPlace = {
  id: "Q597",
  name: "Lisbon",
  country: "Portugal",
  country_code: "PT",
  kind: "town",
  position: { lat: 38.708, lon: -9.139 },
  facts_at: null,
};

export const PORTO: TripPlace = {
  id: "Q36433",
  name: "Porto",
  country: "Portugal",
  country_code: "PT",
  kind: "town",
  position: { lat: 41.15, lon: -8.61 },
  facts_at: null,
};

/** The sample card of one kind (schemas/samples/widgets), about `place`. */
export function card<K extends FactKind>(
  kind: K,
  place: TripPlace = LISBON,
  changes: object = {},
): Extract<FactWidget, { kind: K }> {
  const file = path.resolve(
    process.cwd(),
    "..",
    "schemas",
    "samples",
    "widgets",
    kind,
    "filled.json",
  );
  const sample = JSON.parse(readFileSync(file, "utf8")) as object;
  return {
    ...sample,
    about: { id: place.id, country: place.country },
    ...changes,
  } as Extract<FactWidget, { kind: K }>;
}

export type FactsStream = {
  /** The body the website posted. */
  body: unknown;
  send: (...events: object[]) => void;
  close: () => void;
  drop: () => void;
};

/**
 * A fetch for the facts route and the trip. Each POST opens a stream the test writes; `refuse`
 * answers that many posts with a status first. Each GET answers with `trip`.
 */
export function fakeFacts() {
  const streams: FactsStream[] = [];
  const reads: string[] = [];
  const refusals: number[] = [];
  const state: { trip: object } = { trip: { place: LISBON, facts: [] } };
  // The travel month of a trip that does not say (`state.trip` may override it, also with null).
  const defaults = { month_key: "2027-05", passed_month: null, messages: [], pinned: [] };
  const encoder = new TextEncoder();
  const fetch = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    if (!init || init.method === undefined || init.method === "GET") {
      reads.push(String(url));
      return new Response(JSON.stringify({ ...defaults, ...state.trip }), { status: 200 });
    }
    const status = refusals.shift();
    if (status !== undefined) return new Response("{}", { status });
    let controller!: ReadableStreamDefaultController<Uint8Array>;
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        controller = c;
      },
    });
    streams.push({
      body: JSON.parse(String(init.body)),
      send: (...events) => {
        for (const event of events) {
          controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
        }
      },
      close: () => controller.close(),
      drop: () => controller.error(new TypeError("network")),
    });
    return new Response(body, { status: 200 });
  });
  return {
    fetch,
    streams,
    reads,
    refuse: (...statuses: number[]) => refusals.push(...statuses),
    state,
  };
}
