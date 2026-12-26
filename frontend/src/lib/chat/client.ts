/**
 * The chat client: sends the traveller's message to the backend's chat routes (through the
 * website's own `/api` proxy) and reads the reply as an AG-UI event stream with `@ag-ui/client`.
 *
 * - `LayoverAgent` is AG-UI's `HttpAgent` with one change: the request body is the contract's
 *   `ChatInput` (`{threadId?, runId, message: {id, content}}`), not AG-UI's `RunAgentInput`. The
 *   server keeps the history, so the client sends only the new message (design §6a).
 * - `chatReducer` turns the events into Layover's own messages: the traveller's text, and each
 *   Layover reply as text and widgets in the order they arrived.
 * - `useChat` ties the two together for a React component.
 *
 * Docs: AG-UI's events and HttpAgent (https://docs.ag-ui.com/concepts/events,
 * https://docs.ag-ui.com/sdk/js/client/http-agent), read here from the installed package's own
 * type definitions (`@ag-ui/client` 1.0.5, `dist/index.d.mts`), because the sandbox can't open
 * docs.ag-ui.com.
 */
// First: zod (inside @ag-ui/client) must not probe for eval under the CSP. See zodJitless.ts.
import "./zodJitless";

import { HttpAgent, type BaseEvent, type RunAgentInput } from "@ag-ui/client";
import { useCallback, useEffect, useReducer, useRef } from "react";

import type { components } from "@/lib/api/schema";

export type ChatWidget = components["schemas"]["SampleWidget"]["widget"];

export type ChatPart =
  { type: "text"; id: string; text: string } | { type: "widget"; id: string; widget: ChatWidget };

export type ChatMessage =
  // `unsent`: the run never started, so the message has no answer. `mayHaveArrived`: the page
  // can't tell whether the server has it, so it is not shown as "Not sent".
  | { id: string; role: "traveller"; text: string; unsent?: boolean; mayHaveArrived?: boolean }
  // `seq` is the reply's position in the saved trip (what a pin points at): set on a saved reply,
  // and on a live one from the stream's `reply_saved` event. Unset means no "Add to trip".
  // `checks` are the steps the run said it took to answer (one for each fact looked up). They are
  // of the live stream only: a reloaded reply has none.
  | { id: string; role: "layover"; parts: ChatPart[]; seq?: number; checks?: string[] };

export type ChatStatus = "idle" | "sending" | "streaming" | "error";

// Why the last run failed:
// - `lost`: the page can't tell whether the message arrived: a network error, the proxy's 502 or
//   504 or another server fault, leaving the page before the run started, or a refused retry of a
//   message that was lost;
// - `refused`: the server refused a message it never kept (a 4xx, for example 409 while another
//   reply is still running, or 503 while chat is closed), so the message was not sent;
// - `unfinished`: the run started and ended before it finished (a RUN_ERROR, or a stream that
//   ended early), or a retry of an unfinished or stopped answer did not start;
// - `stopped`: the traveller pressed Stop.
export type ChatFailure = "lost" | "refused" | "unfinished" | "stopped";

/** The failure for a request that never reached a run: its HTTP status, if it had one. */
export function failureOf(status: number | undefined): "lost" | "refused" {
  const refused = status !== undefined && ((status >= 400 && status < 500) || status === 503);
  return refused ? "refused" : "lost";
}

// The longest message the chat routes take (the contract's `UserMessage.content`, checked against
// schemas/chat/chat-input.schema.json in contract.test.ts).
export const MAX_MESSAGE_LENGTH = 4000;

// The IDs the backend makes for trips (`create_trip`: 22 characters: letters, digits, "-" and "_"). A `trip_created`
// event with anything else is ignored: the ID goes into a URL.
const TRIP_ID = /^[A-Za-z0-9_-]{22}$/;

export function isTripId(value: unknown): value is string {
  return typeof value === "string" && TRIP_ID.test(value);
}

export function chatUrl(tripId: string | null): string {
  return tripId ? `/api/v1/trips/${encodeURIComponent(tripId)}/chat` : "/api/v1/chat";
}

/** AG-UI's HttpAgent, sending the contract's `ChatInput` instead of `RunAgentInput`. */
export class LayoverAgent extends HttpAgent {
  constructor(
    private readonly tripId: string | null,
    fetchFn?: (url: string, init: RequestInit) => Promise<Response>,
  ) {
    super({ url: chatUrl(tripId), ...(fetchFn ? { fetch: fetchFn } : {}) });
  }

  protected override requestInit(input: RunAgentInput): RequestInit {
    const init = super.requestInit(input);
    const message = input.messages.findLast((m) => m.role === "user");
    if (!message || typeof message.content !== "string") {
      throw new Error("LayoverAgent: a run needs the traveller's message");
    }
    // AbstractAgent always has a threadId (it makes one up), so the trip's own ID is used, and
    // left out on a new trip's first message.
    const body = {
      ...(this.tripId ? { threadId: this.tripId } : {}),
      runId: input.runId,
      message: { id: message.id, content: message.content },
    };
    return { ...init, body: JSON.stringify(body) };
  }
}

type TripPlace = components["schemas"]["TripPlace"];

// The CUSTOM event "trip_update" (`TripUpdateValue`, contract/chat.py): the trip's full current
// state after a change. A null `monthKey` means there is no travel month: `passedKey` says when
// that is because the trip's month is over. The type is not in
// schema.d.ts, because no OpenAPI route names the chat's events.
export type TripUpdate = {
  place: TripPlace | null;
  name: string | null;
  monthKey: string | null;
  passedKey: string | null;
};

const textOrNull = (value: unknown) => value === null || typeof value === "string";

// The update, or null when it is not as the contract sends it: every field, every time.
function tripUpdateOf(value: unknown): TripUpdate | null {
  if (typeof value !== "object" || value === null) return null;
  const { place, name, monthKey, passedKey } = value as Record<string, unknown>;
  if (![name, monthKey, passedKey].every(textOrNull)) return null;
  if (place !== null) {
    const p = place as Record<string, unknown> | undefined;
    const texts = [p?.id, p?.name, p?.country, p?.kind];
    if (!texts.every((text) => typeof text === "string")) return null;
  }
  return { place, name, monthKey, passedKey } as TripUpdate;
}

export type ChatState = {
  // The newest "trip_update" the chat has heard, or null before any.
  tripUpdate: TripUpdate | null;
  messages: ChatMessage[];
  status: ChatStatus;
  failure: ChatFailure | null;
  tripId: string | null;
  // Set while a run is going: whether RUN_STARTED, RUN_FINISHED or RUN_ERROR has arrived.
  // `earlier`: how the last try of this same message failed, when this run is a retry.
  run: {
    started: boolean;
    finished: boolean;
    errored: boolean;
    replyId: string;
    earlier: ChatFailure | null;
  } | null;
  // For the trip panel, from the live stream only, never the saved history: how many replies the
  // server has said it saved, and the newest brief card a reply has brought.
  savedReplies: number;
  liveBrief: Extract<ChatWidget, { kind: "brief_summary" }> | null;
};

export type ChatAction =
  | { type: "send"; message: { id: string; text: string }; replyId: string }
  | { type: "event"; event: BaseEvent }
  | { type: "ended"; error: boolean; status?: number; stopped?: boolean };

export function initialChat(messages: ChatMessage[], tripId: string | null = null): ChatState {
  return {
    messages,
    status: "idle",
    failure: null,
    tripId,
    run: null,
    tripUpdate: null,
    savedReplies: 0,
    liveBrief: null,
  };
}

// The reply being written: the last message when it is this run's, otherwise a new one.
function withReply(state: ChatState, change: (parts: ChatPart[]) => ChatPart[]): ChatState {
  if (!state.run) return state;
  const { replyId } = state.run;
  const last = state.messages.at(-1);
  if (last && last.role === "layover" && last.id === replyId) {
    return {
      ...state,
      messages: [...state.messages.slice(0, -1), { ...last, parts: change(last.parts) }],
    };
  }
  return {
    ...state,
    messages: [...state.messages, { id: replyId, role: "layover", parts: change([]) }],
  };
}

function applyEvent(state: ChatState, event: BaseEvent): ChatState {
  if (!state.run) return state;
  const e = event as BaseEvent & Record<string, unknown>;
  switch (event.type) {
    case "RUN_STARTED":
      return { ...state, status: "streaming", run: { ...state.run, started: true } };
    case "RUN_FINISHED":
      return { ...state, run: { ...state.run, finished: true } };
    case "RUN_ERROR":
      return { ...state, run: { ...state.run, errored: true } };
    case "SUBAGENT_STARTED": {
      const line = e.description;
      if (e.name !== "place_fact" || typeof line !== "string") return state;
      const next = withReply(state, (parts) => parts);
      return {
        ...next,
        messages: next.messages.map((m, i) =>
          i === next.messages.length - 1 && m.role === "layover"
            ? { ...m, checks: [...(m.checks ?? []), line] }
            : m,
        ),
      };
    }
    case "TEXT_MESSAGE_START": {
      const id = String(e.messageId);
      return withReply(state, (parts) =>
        parts.some((part) => part.id === id) ? parts : [...parts, { type: "text", id, text: "" }],
      );
    }
    case "TEXT_MESSAGE_CONTENT": {
      const id = String(e.messageId);
      const delta = typeof e.delta === "string" ? e.delta : "";
      return withReply(state, (parts) =>
        parts.some((part) => part.id === id)
          ? parts.map((part) =>
              part.id === id && part.type === "text" ? { ...part, text: part.text + delta } : part,
            )
          : [...parts, { type: "text", id, text: delta }],
      );
    }
    case "ACTIVITY_SNAPSHOT": {
      const id = String(e.messageId);
      // The widget as the contract sends it: `content` is the widget and `activityType` its kind
      // (the backend checks they match). A kind the website doesn't know shows Not known; a
      // snapshot with no widget at all is left out rather than breaking the chat.
      const content = e.content as { kind?: unknown } | null | undefined;
      if (!content || typeof content !== "object" || typeof content.kind !== "string") {
        return state;
      }
      const widget = content as ChatWidget;
      const next = widget.kind === "brief_summary" ? { ...state, liveBrief: widget } : state;
      return withReply(next, (parts) =>
        parts.some((part) => part.id === id)
          ? parts.map((part) => (part.id === id ? { type: "widget", id, widget } : part))
          : [...parts, { type: "widget", id, widget }],
      );
    }
    case "CUSTOM": {
      // A first message that creates a trip says so with `trip_created` (plan, Task 11). Only a
      // new trip's run can name one; a trip never changes its ID.
      const value = e.value as { tripId?: unknown } | undefined;
      if (e.name === "trip_created" && state.tripId === null && isTripId(value?.tripId)) {
        return { ...state, tripId: value.tripId };
      }
      if (e.name === "trip_update") {
        const update = tripUpdateOf(e.value);
        return update ? { ...state, tripUpdate: update } : state;
      }
      // The reply that follows is the saved one at this position (a pin points at it). A position
      // that is not a whole number from 1 is ignored: the reply then has none, and no button.
      if (e.name === "reply_saved") {
        const seq = (e.value as { messageSeq?: unknown } | undefined)?.messageSeq;
        if (typeof seq !== "number" || !Number.isInteger(seq) || seq < 1) return state;
        const next = withReply(state, (parts) => parts);
        const last = next.messages.length - 1;
        return {
          ...next,
          savedReplies: state.savedReplies + 1,
          messages: next.messages.map((m, i) =>
            i === last && m.role === "layover" ? { ...m, seq } : m,
          ),
        };
      }
      return state;
    }
    default:
      return state;
  }
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "send": {
      // "Try again" sends the same message again: it stays once, and the unfinished reply after
      // it goes, since the new run writes the reply again.
      const index = state.messages.findIndex(
        (m) => m.role === "traveller" && m.id === action.message.id,
      );
      const kept =
        index === -1
          ? [
              ...state.messages,
              { id: action.message.id, role: "traveller" as const, text: action.message.text },
            ]
          : [
              ...state.messages.slice(0, index),
              { id: action.message.id, role: "traveller" as const, text: action.message.text },
            ];
      return {
        ...state,
        messages: kept,
        status: "sending",
        failure: null,
        run: {
          started: false,
          finished: false,
          errored: false,
          replyId: action.replyId,
          earlier: index === -1 ? null : state.failure,
        },
      };
    }
    case "event":
      return applyEvent(state, action.event);
    case "ended": {
      if (!state.run) return state;
      const { started, finished, errored } = state.run;
      if (finished && !errored && !action.error) {
        return { ...state, status: "idle", failure: null, run: null };
      }
      if (action.stopped) return { ...state, status: "error", failure: "stopped", run: null };
      if (!started) {
        const { earlier } = state.run;
        // A retry of an answer that was cut short or stopped: it is still unfinished, and the
        // message is not marked, since it is not one that went missing.
        if (earlier === "unfinished" || earlier === "stopped") {
          return { ...state, status: "error", failure: "unfinished", run: null };
        }
        // Nothing reached a run: the traveller's message has no answer. A lost try may have left
        // it on the server, and a later refusal says nothing about that.
        const failure = earlier === "lost" ? "lost" : failureOf(action.status);
        const messages = state.messages.map((m, i) =>
          i === state.messages.length - 1 && m.role === "traveller"
            ? { ...m, unsent: true, mayHaveArrived: failure === "lost" }
            : m,
        );
        return { ...state, messages, status: "error", failure, run: null };
      }
      return { ...state, status: "error", failure: "unfinished", run: null };
    }
  }
}

export type UseChatOptions = {
  initialMessages?: ChatMessage[];
  // Tests pass their own fetch; the website uses the browser's.
  fetch?: (url: string, init: RequestInit) => Promise<Response>;
};

export function useChat(tripId: string | null, options: UseChatOptions = {}) {
  const [state, dispatch] = useReducer(
    chatReducer,
    initialChat(options.initialMessages ?? [], tripId),
  );
  // The latest state for callbacks, without making them change on every event.
  const latest = useRef(state);
  useEffect(() => {
    latest.current = state;
  });
  const running = useRef<LayoverAgent | null>(null);
  const stopping = useRef(false);
  const fetchFn = options.fetch;

  // Leaving the page stops a run that is still going.
  useEffect(() => () => running.current?.abortRun(), []);

  const run = useCallback(
    async (message: { id: string; text: string }) => {
      if (running.current) return;
      const agent = new LayoverAgent(latest.current.tripId, fetchFn);
      running.current = agent;
      agent.addMessage({ id: message.id, role: "user", content: message.text });
      dispatch({ type: "send", message, replyId: crypto.randomUUID() });
      stopping.current = false;
      let error = false;
      let status: number | undefined;
      try {
        await agent.runAgent(
          { runId: crypto.randomUUID() },
          {
            onEvent: ({ event }) => {
              dispatch({ type: "event", event });
            },
            // A failed request (network, an error status) also rejects runAgent, caught below.
            // @ag-ui/client puts an error status on the error as `status` (run/http-request.ts).
            onRunFailed: ({ error: failed }) => {
              error = true;
              status = (failed as Error & { status?: number }).status;
            },
          },
        );
      } catch (failed) {
        error = true;
        status ??= (failed as { status?: number } | null)?.status;
      } finally {
        running.current = null;
        dispatch({ type: "ended", error, status, stopped: stopping.current });
      }
    },
    [fetchFn],
  );

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || running.current) return;
      await run({ id: crypto.randomUUID(), text: trimmed });
    },
    [run],
  );

  // Stops the reply that is streaming: the part already shown stays, marked as stopped.
  const stop = useCallback(() => {
    if (!running.current) return;
    stopping.current = true;
    running.current.abortRun();
  }, []);

  // Sends the last traveller message again, with the same id: the backend saves it once.
  const retry = useCallback(async () => {
    const last = latest.current.messages.findLast((m) => m.role === "traveller");
    if (!last || last.role !== "traveller" || latest.current.status !== "error") return;
    await run({ id: last.id, text: last.text });
  }, [run]);

  return {
    messages: state.messages,
    status: state.status,
    failure: state.failure,
    tripId: state.tripId,
    tripUpdate: state.tripUpdate,
    savedReplies: state.savedReplies,
    liveBrief: state.liveBrief,
    send,
    retry,
    stop,
  };
}
