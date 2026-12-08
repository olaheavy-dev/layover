// Test helpers for the chat: the shared chat samples (schemas/samples/chat, which the backend's
// contract tests also read; no route streams them any more) and a fake fetch that streams them as
// server-sent events.
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import type { BaseEvent } from "@ag-ui/core";

const ROOT = path.resolve(process.cwd(), "..", "schemas", "samples", "chat");

export const CHAT_SAMPLES: string[] = readdirSync(ROOT)
  .filter((file) => file.endsWith(".json"))
  .map((file) => file.slice(0, -".json".length))
  .sort();

/** One sample run's events, as the backend's contract defines them. */
export function sampleRun(name: string): BaseEvent[] {
  const file = JSON.parse(readFileSync(path.join(ROOT, `${name}.json`), "utf8")) as {
    events: BaseEvent[];
  };
  return file.events;
}

/** The AG-UI `CUSTOM` event that says a first message created a trip (plan, Task 11). */
export function tripCreated(tripId: string): BaseEvent {
  return { type: "CUSTOM", name: "trip_created", value: { tripId } } as BaseEvent;
}

/** The run as a first message that creates the trip `tripId` sends it: its own `trip_created`
 * names that trip, and a run without one gets it straight after `RUN_STARTED`, where the backend
 * sends it (PR B). Never two `trip_created` events in one run. */
export function withTripCreated(events: BaseEvent[], tripId: string): BaseEvent[] {
  const isTripCreated = (event: BaseEvent) =>
    event.type === "CUSTOM" && (event as { name?: string }).name === "trip_created";
  if (events.some(isTripCreated)) {
    return events.map((event) => (isTripCreated(event) ? tripCreated(tripId) : event));
  }
  const [first, ...rest] = events;
  if (!first) return [];
  return [first, tripCreated(tripId), ...rest];
}

/** The events as one server-sent events body: `data: <json>` and a blank line each. */
export function sseBody(events: BaseEvent[]): string {
  return events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join("");
}

export type SeenRequest = { url: string; body: unknown };

/**
 * A fetch that answers each call with the next of `replies` (events streamed as SSE, or a status
 * with a problem body, or a thrown network error) and records what was sent.
 */
export function fakeFetch(
  replies: ({ events: BaseEvent[] } | { status: number } | { error: Error })[],
): { fetch: (url: string, init: RequestInit) => Promise<Response>; seen: SeenRequest[] } {
  const seen: SeenRequest[] = [];
  let index = 0;
  return {
    seen,
    fetch: async (url, init) => {
      seen.push({ url, body: JSON.parse(String(init.body)) });
      const reply = replies[index++];
      if (!reply) throw new Error(`fakeFetch: no reply for call ${index}`);
      if ("error" in reply) throw reply.error;
      if ("status" in reply) {
        return new Response(JSON.stringify({ status: reply.status, title: "Problem" }), {
          status: reply.status,
          headers: { "content-type": "application/problem+json" },
        });
      }
      return new Response(sseBody(reply.events), {
        status: 200,
        headers: { "content-type": "text/event-stream" },
      });
    },
  };
}
