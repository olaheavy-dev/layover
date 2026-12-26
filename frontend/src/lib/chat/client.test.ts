import { readFileSync } from "node:fs";
import path from "node:path";

import { act, renderHook, waitFor } from "@testing-library/react";

import { nth } from "@/components/widgets/testing";

import type { BaseEvent } from "@ag-ui/core";

import { chatReducer, initialChat, useChat, type ChatMessage, type TripUpdate } from "./client";
import { fakeFetch, sampleRun, tripCreated, withTripCreated } from "./testing";

const TRIP = "AbCdEfGhIjKlMnOpQrStUv";

function layoverParts(messages: ChatMessage[]) {
  const last = messages.at(-1);
  if (!last || last.role !== "layover") throw new Error("the last message is not Layover's");
  return last.parts;
}

async function sendWith(
  replies: Parameters<typeof fakeFetch>[0],
  tripId: string | null = null,
  text = "Somewhere warm in May",
) {
  const fake = fakeFetch(replies);
  const hook = renderHook(() => useChat(tripId, { fetch: fake.fetch }));
  await act(async () => {
    await hook.result.current.send(text);
  });
  return { ...hook, seen: fake.seen };
}

describe("useChat", () => {
  it("keeps a reply's text and its widgets when each has its own message ID, as the backend sends them", async () => {
    // The shape of the backend's reply_events (backend/src/app/chat/run.py): the text under the
    // reply's ID, then each widget under `<id>-w<index>` (Codex round 2 on #189).
    const choices = nth(
      sampleRun("departure-choices").filter((event) => event.type === "ACTIVITY_SNAPSHOT"),
      0,
    ) as BaseEvent & { content: unknown; activityType: string };
    const run = [
      { type: "RUN_STARTED", threadId: TRIP, runId: "run-1" },
      { type: "TEXT_MESSAGE_START", messageId: "run-1-ab12", role: "assistant" },
      {
        type: "TEXT_MESSAGE_CONTENT",
        messageId: "run-1-ab12",
        delta: "London has more than one airport.",
      },
      { type: "TEXT_MESSAGE_END", messageId: "run-1-ab12" },
      { ...choices, messageId: "run-1-ab12-w0" },
      { ...choices, messageId: "run-1-ab12-w1" },
      { type: "RUN_FINISHED", threadId: TRIP, runId: "run-1" },
    ] as BaseEvent[];
    const { result } = await sendWith([{ events: run }], TRIP);
    const parts = layoverParts(result.current.messages);
    expect(parts.map((part) => part.type)).toEqual(["text", "widget", "widget"]);
    expect(nth(parts, 0)).toMatchObject({ text: "London has more than one airport." });
  });

  it("sends the contract's ChatInput to the new-trip route, not AG-UI's RunAgentInput", async () => {
    const { seen } = await sendWith([{ events: sampleRun("brief-first-message") }]);
    expect(seen).toHaveLength(1);
    expect(nth(seen, 0).url).toBe("/api/v1/chat");
    const body = nth(seen, 0).body as Record<string, unknown>;
    expect(Object.keys(body).sort()).toEqual(["message", "runId"]);
    expect(body.message).toEqual({ id: expect.any(String), content: "Somewhere warm in May" });
  });

  it("sends later messages to the trip's route with its threadId", async () => {
    const { seen } = await sendWith([{ events: sampleRun("brief-confirmed") }], TRIP, "Confirm");
    expect(nth(seen, 0).url).toBe(`/api/v1/trips/${TRIP}/chat`);
    expect(nth(seen, 0).body).toMatchObject({ threadId: TRIP, message: { content: "Confirm" } });
  });

  it("builds the reply's text from the deltas and draws its widget (brief-first-message)", async () => {
    const { result } = await sendWith([{ events: sampleRun("brief-first-message") }]);
    expect(result.current.status).toBe("idle");
    expect(nth(result.current.messages, 0)).toMatchObject({
      role: "traveller",
      text: "Somewhere warm in May",
    });
    const parts = layoverParts(result.current.messages);
    expect(nth(parts, 0)).toEqual({
      type: "text",
      id: "sample-msg-1",
      text: "I read that as two adults, about £800 in total, from Manchester. Is that right? Nothing is searched until you confirm.",
    });
    expect(nth(parts, 1)).toMatchObject({
      type: "widget",
      widget: { kind: "brief_summary", brief_state: "waiting" },
    });
  });

  it.each([
    ["brief-confirmed", ["text", "widget"]],
    ["web-results", ["text", "widget"]],
    ["not-known-facts", ["text", "widget"]],
    ["declined", ["text"]],
    ["clarifying", ["text"]],
    ["departure-choices", ["text", "widget"]],
  ])(
    "%s: the reply's parts arrive in the stream's order and the run ends idle",
    async (name, kinds) => {
      const { result } = await sendWith([{ events: sampleRun(name) }], TRIP);
      expect(result.current.status).toBe("idle");
      expect(result.current.failure).toBeNull();
      expect(layoverParts(result.current.messages).map((part) => part.type)).toEqual(kinds);
    },
  );

  it("a RUN_ERROR ends in error, with the reply marked unfinished (run-error)", async () => {
    const { result } = await sendWith([{ events: sampleRun("run-error") }], TRIP);
    expect(result.current.status).toBe("error");
    expect(result.current.failure).toBe("unfinished");
  });

  it("a stream that ends without RUN_FINISHED ends in error and keeps the partial reply", async () => {
    const cut = sampleRun("brief-first-message").slice(0, 4); // started, trip_created, text start, one delta
    const { result } = await sendWith([{ events: cut }], TRIP);
    expect(result.current.status).toBe("error");
    expect(result.current.failure).toBe("unfinished");
    expect(nth(layoverParts(result.current.messages), 0)).toMatchObject({
      text: "I read that as two adults, ",
    });
  });

  it("a request that fails before the run starts marks the message not sent (lost)", async () => {
    const { result } = await sendWith([{ error: new TypeError("Failed to fetch") }], TRIP);
    expect(result.current.status).toBe("error");
    expect(result.current.failure).toBe("lost");
    expect(result.current.messages).toHaveLength(1);
    expect(nth(result.current.messages, 0)).toMatchObject({ role: "traveller", unsent: true });
  });

  it.each([503, 409, 404, 422])(
    "an error status %i from the route marks the message not sent (refused, not lost)",
    async (status) => {
      const { result } = await sendWith([{ status }], TRIP);
      expect(result.current.failure).toBe("refused");
      expect(nth(result.current.messages, 0)).toMatchObject({ unsent: true });
    },
  );

  it.each([500, 502, 504])(
    "a %i, from which the page can't tell whether the message arrived, is a lost connection",
    async (status) => {
      const { result } = await sendWith([{ status }], TRIP);
      expect(result.current.failure).toBe("lost");
    },
  );

  it("stop ends the reply, keeps what arrived and marks it stopped", async () => {
    const encoder = new TextEncoder();
    const events = sampleRun("brief-first-message").slice(0, 4);
    const fetchOpen = async (_url: string, init: RequestInit) =>
      new Response(
        new ReadableStream({
          start(controller) {
            for (const event of events) {
              controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
            }
            init.signal?.addEventListener("abort", () =>
              controller.error(new DOMException("Aborted", "AbortError")),
            );
          },
        }),
        { headers: { "content-type": "text/event-stream" } },
      );
    const { result } = renderHook(() => useChat(TRIP, { fetch: fetchOpen }));
    let sending: Promise<void> = Promise.resolve();
    act(() => {
      sending = result.current.send("Hello");
    });
    await waitFor(() => expect(result.current.status).toBe("streaming"));
    await waitFor(() => expect(result.current.messages).toHaveLength(2));
    await act(async () => {
      result.current.stop();
      await sending;
    });
    expect(result.current.status).toBe("error");
    expect(result.current.failure).toBe("stopped");
    expect(nth(layoverParts(result.current.messages), 0)).toMatchObject({
      text: "I read that as two adults, ",
    });
  });

  it("leaves out a snapshot that carries no widget", () => {
    let state = chatReducer(initialChat([]), {
      type: "send",
      message: { id: "m1", text: "Hi" },
      replyId: "r1",
    });
    state = chatReducer(state, {
      type: "event",
      event: { type: "ACTIVITY_SNAPSHOT", messageId: "x", activityType: "map" } as never,
    });
    expect(state.messages).toHaveLength(1);
  });

  it("retry resends the same message (same id), drops the partial reply and adds no second message", async () => {
    const cut = sampleRun("brief-first-message").slice(0, 4);
    const fake = fakeFetch([{ events: cut }, { events: sampleRun("brief-first-message") }]);
    const { result } = renderHook(() => useChat(TRIP, { fetch: fake.fetch }));
    await act(async () => {
      await result.current.send("Somewhere warm in May");
    });
    await act(async () => {
      await result.current.retry();
    });
    const first = nth(fake.seen, 0).body as { runId: string; message: { id: string } };
    const second = nth(fake.seen, 1).body as { runId: string; message: { id: string } };
    expect(second.message).toEqual(first.message);
    expect(second.runId).not.toBe(first.runId);
    expect(result.current.status).toBe("idle");
    expect(result.current.messages.map((m) => m.role)).toEqual(["traveller", "layover"]);
    expect(layoverParts(result.current.messages)).toHaveLength(2);
  });

  it("learns the new trip only from the trip_created event", async () => {
    const run = withTripCreated(sampleRun("brief-first-message"), TRIP);
    const { result } = await sendWith([{ events: run }]);
    expect(result.current.tripId).toBe(TRIP);
  });

  it("a first message without trip_created leaves no trip, even though RUN_STARTED has a threadId", async () => {
    const { result } = await sendWith([{ events: sampleRun("declined") }]);
    expect(result.current.tripId).toBeNull();
  });

  it("sends the next message to the trip that trip_created named", async () => {
    const run = withTripCreated(sampleRun("brief-first-message"), TRIP);
    const fake = fakeFetch([{ events: run }, { events: sampleRun("brief-confirmed") }]);
    const { result } = renderHook(() => useChat(null, { fetch: fake.fetch }));
    await act(async () => {
      await result.current.send("Somewhere warm in May");
    });
    await act(async () => {
      await result.current.send("Confirm");
    });
    expect(nth(fake.seen, 1).url).toBe(`/api/v1/trips/${TRIP}/chat`);
  });

  it("retry after trip_created posts to the trip's own route, with the same message", async () => {
    // #178: the connection is lost right after trip_created. "Try again" must not start a second
    // trip on /v1/chat: it goes to the trip that trip_created named.
    const cut = withTripCreated(sampleRun("brief-first-message"), TRIP).slice(0, 2);
    const fake = fakeFetch([{ events: cut }, { events: sampleRun("brief-first-message") }]);
    const { result } = renderHook(() => useChat(null, { fetch: fake.fetch }));
    await act(async () => {
      await result.current.send("Somewhere warm in May");
    });
    expect(result.current.status).toBe("error");
    expect(result.current.failure).toBe("unfinished");
    expect(result.current.tripId).toBe(TRIP);
    await act(async () => {
      await result.current.retry();
    });
    expect(nth(fake.seen, 0).url).toBe("/api/v1/chat");
    expect(nth(fake.seen, 1).url).toBe(`/api/v1/trips/${TRIP}/chat`);
    const first = nth(fake.seen, 0).body as { message: { id: string } };
    const second = nth(fake.seen, 1).body as { threadId: string; message: { id: string } };
    expect(second.message.id).toBe(first.message.id);
    expect(second.threadId).toBe(TRIP);
  });

  it("retry before trip_created posts to /v1/chat again with the same id and text", async () => {
    // #178: the connection is lost before trip_created, so the website does not know the trip.
    // "Try again" must send the same message id AND the same text to /v1/chat, which is what lets
    // the backend rejoin the trip the first send made.
    const cut = sampleRun("brief-first-message").slice(0, 1); // RUN_STARTED only
    const fake = fakeFetch([{ events: cut }, { events: sampleRun("brief-first-message") }]);
    const { result } = renderHook(() => useChat(null, { fetch: fake.fetch }));
    await act(async () => {
      await result.current.send("Somewhere warm in May");
    });
    expect(result.current.tripId).toBeNull();
    await act(async () => {
      await result.current.retry();
    });
    expect(nth(fake.seen, 0).url).toBe("/api/v1/chat");
    expect(nth(fake.seen, 1).url).toBe("/api/v1/chat");
    const first = nth(fake.seen, 0).body as { message: { id: string; content: string } };
    const second = nth(fake.seen, 1).body as { message: { id: string; content: string } };
    expect(second.message).toEqual(first.message);
    expect(second.message.content).toBe("Somewhere warm in May");
  });

  it("ignores a trip_created whose id is not a trip id", async () => {
    const run = [
      nth(sampleRun("declined"), 0),
      tripCreated("../admin"),
      ...sampleRun("declined").slice(1),
    ];
    const { result } = await sendWith([{ events: run }]);
    expect(result.current.tripId).toBeNull();
  });

  it("starts from the messages it is given (a reloaded trip)", () => {
    const initial: ChatMessage[] = [{ id: "t-1", role: "traveller", text: "Hello" }];
    const { result } = renderHook(() => useChat(TRIP, { initialMessages: initial }));
    expect(result.current.messages).toEqual(initial);
    expect(result.current.status).toBe("idle");
  });

  it("is sending until the run starts, then streaming", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    const events = sampleRun("declined");
    const fetchSlow = async () => {
      await gate;
      const encoder = new TextEncoder();
      return new Response(
        new ReadableStream({
          start(controller) {
            controller.enqueue(encoder.encode(`data: ${JSON.stringify(events[0])}\n\n`));
            // The rest never comes in this test: the run stays open.
          },
        }),
        { headers: { "content-type": "text/event-stream" } },
      );
    };
    const { result } = renderHook(() => useChat(TRIP, { fetch: fetchSlow }));
    act(() => {
      void result.current.send("Hello");
    });
    expect(result.current.status).toBe("sending");
    release();
    await waitFor(() => expect(result.current.status).toBe("streaming"));
  });

  it("ignores a send while a run is going", async () => {
    const fake = fakeFetch([{ events: sampleRun("declined") }]);
    const { result } = renderHook(() => useChat(TRIP, { fetch: fake.fetch }));
    await act(async () => {
      const first = result.current.send("One");
      void result.current.send("Two");
      await first;
    });
    expect(fake.seen).toHaveLength(1);
  });

  it("ignores an empty message", async () => {
    const fake = fakeFetch([]);
    const { result } = renderHook(() => useChat(TRIP, { fetch: fake.fetch }));
    await act(async () => {
      await result.current.send("   ");
    });
    expect(fake.seen).toHaveLength(0);
    expect(result.current.messages).toHaveLength(0);
  });
});

describe("chatReducer", () => {
  it("adds deltas to the text part they belong to", () => {
    let state = chatReducer(initialChat([]), {
      type: "send",
      message: { id: "m1", text: "Hi" },
      replyId: "r1",
    });
    for (const event of sampleRun("brief-first-message").slice(0, 5)) {
      state = chatReducer(state, { type: "event", event });
    }
    expect(nth(layoverParts(state.messages), 0)).toMatchObject({
      text: "I read that as two adults, about £800 in total, from Manchester. Is that right? Nothing is searched until you confirm.",
    });
  });
});

describe("a streamed reply's saved position (reply_saved)", () => {
  const reply = (...events: unknown[]) =>
    [
      { type: "RUN_STARTED", threadId: TRIP, runId: "r1" },
      ...events,
      { type: "TEXT_MESSAGE_START", messageId: "t1", role: "assistant" },
      { type: "TEXT_MESSAGE_CONTENT", messageId: "t1", delta: "Here." },
      { type: "RUN_FINISHED", threadId: TRIP, runId: "r1" },
    ] as BaseEvent[];
  const saved = (seq: number) => ({
    type: "CUSTOM",
    name: "reply_saved",
    value: { messageSeq: seq },
  });

  it("sets the reply's position from the streamed seq", async () => {
    const { result } = await sendWith([{ events: reply(saved(4)) }], TRIP);
    const last = result.current.messages.at(-1);
    expect(last?.role === "layover" && last.seq).toBe(4);
  });

  it("leaves the position unset when the stream sends none (fail closed)", async () => {
    const { result } = await sendWith([{ events: reply() }], TRIP);
    const last = result.current.messages.at(-1);
    expect(last?.role === "layover" && last.seq).toBeUndefined();
  });

  it.each([0, -1, 1.5, "3", null])(
    "ignores a seq that is not a whole position: %s",
    async (bad) => {
      const { result } = await sendWith(
        [{ events: reply({ type: "CUSTOM", name: "reply_saved", value: { messageSeq: bad } }) }],
        TRIP,
      );
      const last = result.current.messages.at(-1);
      expect(last?.role === "layover" && last.seq).toBeUndefined();
    },
  );

  it("a newer reply saved elsewhere changes nothing: each reply keeps its own streamed position", async () => {
    const { result } = await sendWith(
      [{ events: reply(saved(2)) }, { events: reply(saved(6)) }],
      TRIP,
    );
    await act(async () => {
      await result.current.send("And Porto?");
    });
    const replies = result.current.messages.filter((m) => m.role === "layover");
    expect(replies.map((m) => m.role === "layover" && m.seq)).toEqual([2, 6]);
  });
});

// The CUSTOM event "trip_update" (step 3): the trip's full current state, all three fields always.
describe("the trip_update event", () => {
  const lisbon = {
    id: "Q597",
    name: "Lisbon",
    country: "Portugal",
    country_code: "PT",
    kind: "town",
    position: { lat: 38.708, lon: -9.139 },
    facts_at: null,
  };
  const after = (value: unknown) => {
    let state = chatReducer(initialChat([], "AbCdEfGhIjKlMnOpQrStUv"), {
      type: "send",
      message: { id: "m1", text: "Yes, use Lisbon" },
      replyId: "r1",
    });
    state = chatReducer(state, {
      type: "event",
      event: { type: "CUSTOM", name: "trip_update", value } as never,
    });
    return state.tripUpdate;
  };

  it("keeps the place, the name and the month, with their nulls", () => {
    const update = {
      place: lisbon,
      name: "Lisbon, May 2027",
      monthKey: "2027-05",
      passedKey: null,
    };
    expect(after(update)).toEqual(update);
    const passed = { place: null, name: null, monthKey: null, passedKey: "2026-12" };
    expect(after(passed)).toEqual(passed);
  });

  it("ignores one that is missing a field or has a broken place", () => {
    expect(after({ place: lisbon, name: "Lisbon" })).toBeNull();
    const broken = { place: { name: "Lisbon" }, name: null, monthKey: null, passedKey: null };
    expect(after(broken)).toBeNull();
    expect(after({ place: null, name: null, monthKey: null })).toBeNull();
    expect(after(null)).toBeNull();
  });
});

describe("the trip_update event (schemas/chat)", () => {
  const { $defs } = JSON.parse(
    readFileSync(
      path.resolve(process.cwd(), "..", "schemas", "chat", "chat-event.schema.json"),
      "utf8",
    ),
  );
  // Typed by the website's type, so a renamed field there fails to compile here.
  const fields: Record<keyof TripUpdate, null> = {
    place: null,
    name: null,
    monthKey: null,
    passedKey: null,
  };

  it("has the website's envelope and field names", () => {
    expect($defs.TripUpdate.properties.type.const).toBe("CUSTOM");
    expect($defs.TripUpdate.properties.name.const).toBe("trip_update");
    expect($defs.TripUpdate.required.sort()).toEqual(["name", "type", "value"]);
    expect(Object.keys($defs.TripUpdateValue.properties).sort()).toEqual(
      Object.keys(fields).sort(),
    );
    expect($defs.TripUpdateValue.required.sort()).toEqual(Object.keys(fields).sort());
  });
});

describe("chatReducer and the steps of a reply", () => {
  const replyAfter = (events: Record<string, unknown>[]) => {
    let state = chatReducer(initialChat([]), {
      type: "send",
      message: { id: "m-1", text: "What currency is used in Lisbon?" },
      replyId: "r-1",
    });
    for (const event of events) {
      state = chatReducer(state, { type: "event", event: event as unknown as BaseEvent });
    }
    return state.messages.at(-1);
  };
  const started = (name: string, description?: string) => ({
    type: "SUBAGENT_STARTED",
    subagentRunId: name,
    name,
    description,
  });

  it("keeps a line for each fact looked up", () => {
    const reply = replyAfter([
      started("place_fact", "Checked money in Lisbon"),
      started("place_fact", "Checked daylight in Lisbon"),
    ]);
    expect(reply).toMatchObject({
      role: "layover",
      checks: ["Checked money in Lisbon", "Checked daylight in Lisbon"],
    });
  });

  it("adds nothing for the graph's own steps", () => {
    const reply = replyAfter([started("research", "Answers your question about a place")]);
    expect(reply).toMatchObject({ role: "traveller" });
  });
});
