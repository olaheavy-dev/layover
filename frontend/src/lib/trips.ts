// Working trips: whether one exists (asked by the proxy before a /trip/{id} page streams) and its
// saved messages as the chat's. Not server-only: the proxy (src/proxy.ts) reads it too.
import type { components } from "@/lib/api/schema";
import { readBackAll } from "@/lib/readBack";
import { SERVER_API_TIMEOUT_MS } from "@/lib/api/timeout";
import type { ChatMessage, ChatWidget } from "@/lib/chat/client";

type WorkingMessage = components["schemas"]["WorkingMessage"];
type WorkingTrip = components["schemas"]["WorkingTrip"];
export type Pin = components["schemas"]["Pin"];

// A pinned side answer with the stored widget it points at, found again in the trip's messages
// (a pin holds a position, never a copy).
export type PinnedCard = {
  message_seq: number;
  widget_index: number;
  widget: ChatWidget;
  // The place it was saved with; null or unset for a card pinned before the trip had one.
  place_id?: string | null;
  place_name?: string | null;
};

// A working trip's name before any brief has one.
export const UNNAMED_TRIP = "A new trip";

/**
 * The trip's name: the one the server gives (the place, and the month once there is one), or else
 * the saved brief's, or else the last brief the chat showed (the sample routes
 * save each reply's widgets but not the brief itself), or else "A new trip".
 */
export function tripNameOf(trip: WorkingTrip): string {
  if (trip.name) return trip.name;
  if (trip.brief?.trip_name) return trip.brief.trip_name;
  for (const message of [...trip.messages].reverse()) {
    for (const widget of [...message.widgets].reverse()) {
      if (widget.kind === "brief_summary" && widget.trip_name) return widget.trip_name;
    }
  }
  return UNNAMED_TRIP;
}

/**
 * True only when the backend answers 404 for `GET /v1/trips/{id}`. Anything else (the trip is
 * there, the backend fails or can't be reached, no API_BASE_URL) is left to the page, which shows
 * the trip or the error page.
 */
export async function tripIsMissing(
  tripId: string,
  {
    baseUrl,
    fetch: send = fetch,
  }: {
    baseUrl: string | undefined;
    fetch?: (url: string, init?: RequestInit) => Promise<Response>;
  },
): Promise<boolean> {
  if (!baseUrl) return false;
  const base = baseUrl.endsWith("/") ? baseUrl.slice(0, -1) : baseUrl;
  try {
    const response = await send(`${base}/v1/trips/${encodeURIComponent(tripId)}`, {
      signal: AbortSignal.timeout(SERVER_API_TIMEOUT_MS),
      headers: { accept: "application/json" },
    });
    await response.body?.cancel();
    return response.status === 404;
  } catch {
    return false;
  }
}

/** The saved messages as the chat shows them: each Layover reply's text, then its widgets. */
export function toChatMessages(messages: WorkingMessage[]): ChatMessage[] {
  return messages.map((message): ChatMessage => {
    const id = `saved-${message.seq}`;
    if (message.role === "traveller") return { id, role: "traveller", text: message.text };
    return {
      id,
      role: "layover",
      seq: message.seq,
      parts: [
        ...(message.text ? [{ type: "text" as const, id: `${id}-text`, text: message.text }] : []),
        ...message.widgets.map((widget, index) => ({
          type: "widget" as const,
          id: `${id}-${index}`,
          // A value that was Live when saved is a stored copy now: Cached (decision 0025).
          widget: readBackAll(widget),
        })),
      ],
    };
  });
}

/** The saved facts of the trip's place, as stored copies: Live reads Cached (decision 0025). */
export function factsOf(trip: Pick<WorkingTrip, "facts">): ChatWidget[] {
  return readBackAll(trip.facts);
}

/**
 * The pinned cards of a trip: each pin looked up in its message. A pin whose widget is gone, or
 * that no longer loads, is left out (a card that cannot be read is not shown as a fact).
 */
export function pinnedCardsOf(trip: Pick<WorkingTrip, "messages" | "pinned">): PinnedCard[] {
  return trip.pinned.flatMap((pin) => {
    const widget = trip.messages.find((m) => m.seq === pin.message_seq)?.widgets[pin.widget_index];
    if (!widget || widget.kind === "unloadable") return [];
    return [
      {
        message_seq: pin.message_seq,
        widget_index: pin.widget_index,
        widget: readBackAll(widget),
        place_id: pin.place_id ?? null,
        place_name: pin.place_name ?? null,
      },
    ];
  });
}

type Send = (url: string, init?: RequestInit) => Promise<Response>;

/**
 * Pins a stored widget to the trip (`POST /v1/trips/{id}/pinned`, through the website's `/api`
 * proxy). Returns the trip's pins, or null when the answer was not a success or could not be
 * reached: the caller says so and leaves the button.
 */
export async function pinWidget(
  tripId: string,
  at: { message_seq: number; widget_index: number },
  send: Send = (url, init) => fetch(url, init),
): Promise<Pin[] | null> {
  try {
    const response = await send(`/api/v1/trips/${encodeURIComponent(tripId)}/pinned`, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify(at),
    });
    if (!response.ok) return null;
    return (await response.json()) as Pin[];
  } catch {
    return null;
  }
}
