import { readFileSync } from "node:fs";
import path from "node:path";

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { PinsProvider } from "@/components/chat/pins";
import { ChatColumn } from "@/components/layout/ChatColumn";
import type { ChatMessage } from "@/lib/chat/client";
import { fakeFetch, sampleRun, withTripCreated } from "@/lib/chat/testing";

const TRIP = "AbCdEfGhIjKlMnOpQrStUv";

function renderChat(
  replies: Parameters<typeof fakeFetch>[0],
  options: {
    tripId?: string | null;
    initialMessages?: ChatMessage[];
    onTripCreated?: (id: string) => void;
  } = {},
) {
  const fake = fakeFetch(replies);
  render(
    <ChatColumn
      chat={{
        tripId: options.tripId === undefined ? TRIP : options.tripId,
        initialMessages: options.initialMessages,
        onTripCreated: options.onTripCreated,
        fetch: fake.fetch,
      }}
    />,
  );
  return fake;
}

async function type(text: string) {
  fireEvent.change(screen.getByLabelText("Message to Layover"), { target: { value: text } });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
  });
}

const log = () => screen.getByRole("log", { name: "Conversation with Layover" });

describe("the connected chat", () => {
  it("shows the traveller's message and Layover's reply built from its deltas", async () => {
    renderChat([{ events: sampleRun("brief-first-message") }]);
    await type("Somewhere warm in May");
    expect(within(log()).getByText("Somewhere warm in May")).toBeInTheDocument();
    expect(
      await within(log()).findByText(
        "I read that as two adults, about £800 in total, from Manchester. Is that right? Nothing is searched until you confirm.",
      ),
    ).toBeInTheDocument();
  });

  it("draws each ACTIVITY_SNAPSHOT's widget in the reply", async () => {
    renderChat([{ events: sampleRun("brief-first-message") }]);
    await type("Somewhere warm in May");
    expect(await within(log()).findByText("Your brief")).toBeInTheDocument();
    expect(within(log()).getByText("Waiting for your OK")).toBeInTheDocument();
  });

  it('the brief\'s Confirm sends "Confirm" and the confirmed brief shows', async () => {
    const fake = renderChat([
      { events: sampleRun("brief-first-message") },
      { events: sampleRun("brief-confirmed") },
    ]);
    await type("Somewhere warm in May");
    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: "Confirm brief" }));
    });
    expect(fake.seen[1]?.body).toMatchObject({ message: { content: "Confirm" } });
    expect(await screen.findByText("Confirmed by you")).toBeInTheDocument();
    // The older brief can't be confirmed a second time: it is now a record.
    expect(screen.queryByRole("button", { name: "Confirm brief" })).not.toBeInTheDocument();
  });

  it("the which-one options are buttons that send their label, and lock after the answer", async () => {
    const fake = renderChat([
      { events: sampleRun("departure-choices") },
      { events: sampleRun("brief-first-message") },
    ]);
    await type("From London");
    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: "London Gatwick (LGW)" }));
    });
    expect(fake.seen[1]?.body).toMatchObject({ message: { content: "London Gatwick (LGW)" } });
    await screen.findByText("Your brief");
    const gatwick = screen.getByRole("button", { name: "London Gatwick (LGW)" });
    expect(gatwick).toBeDisabled();
    expect(gatwick).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(gatwick);
    expect(fake.seen).toHaveLength(2);
  });

  it("a web_results reply has no Add to trip button (WIDGET-15)", async () => {
    renderChat([{ events: sampleRun("web-results") }]);
    await type("Can I take a pushchair on Lisbon trams?");
    expect(await within(log()).findByText(/From a web search/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /add to trip/i })).not.toBeInTheDocument();
  });

  it("a not_known reply shows the not-known widget, never a zero", async () => {
    renderChat([{ events: sampleRun("not-known-facts") }]);
    await type("How much are buses in Lisbon?");
    expect((await within(log()).findAllByText(/Local bus fares in Lisbon/)).length).toBeGreaterThan(
      0,
    );
    expect(within(log()).queryByText(/£0/)).not.toBeInTheDocument();
  });

  it("disables the message box while Layover is answering", async () => {
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    const events = sampleRun("declined");
    render(
      <ChatColumn
        chat={{
          tripId: TRIP,
          fetch: async () => {
            await gate;
            return new Response(events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join(""), {
              headers: { "content-type": "text/event-stream" },
            });
          },
        }}
      />,
    );
    await type("Hello");
    expect(screen.getByLabelText("Message to Layover")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Send" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop the answer" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Layover is answering");
    await act(async () => release());
    await waitFor(() => expect(screen.getByLabelText("Message to Layover")).toBeEnabled());
  });

  it("keeps the log a polite live region", () => {
    renderChat([]);
    expect(log()).toHaveAttribute("aria-live", "polite");
  });

  it("shows Try again when the stream ends without RUN_FINISHED, and Try again resends the message", async () => {
    const fake = renderChat([
      { events: sampleRun("brief-first-message").slice(0, 4) },
      { events: sampleRun("brief-first-message") },
    ]);
    await type("Somewhere warm in May");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Layover could not finish this answer.",
    );
    // The partial reply stays on screen.
    expect(within(log()).getByText("I read that as two adults,")).toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    });
    expect(fake.seen).toHaveLength(2);
    expect(fake.seen[1]?.body).toMatchObject({
      message: (fake.seen[0]?.body as { message: unknown }).message,
    });
    expect(await screen.findByText("Your brief")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(within(log()).getAllByText("Somewhere warm in May")).toHaveLength(1);
  });

  it("a RUN_ERROR shows the same Try again", async () => {
    renderChat([{ events: sampleRun("run-error") }]);
    await type("Hello");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Layover could not finish this answer.",
    );
  });

  it("a failed web search ends in Try again, and Try again resends the question (Codex round 4)", async () => {
    const fake = renderChat([
      { events: sampleRun("web-search-error") },
      { events: sampleRun("web-results") },
    ]);
    await type("Can I take a pushchair on Lisbon trams?");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Layover could not finish this answer.",
    );
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    });
    expect(fake.seen).toHaveLength(2);
    expect(fake.seen[1]?.body).toMatchObject({
      message: (fake.seen[0]?.body as { message: unknown }).message,
    });
    expect(
      await screen.findByText("From a web search, not checked by Layover"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("a message that never reached Layover is marked Not sent, with its text kept", async () => {
    renderChat([{ error: new TypeError("Failed to fetch") }]);
    await type("Hello");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "Lost connection. Layover could not be reached, so your message was not sent.",
    );
    expect(within(log()).getByText("Not sent")).toBeInTheDocument();
    expect(within(log()).getByText("Hello")).toBeInTheDocument();
  });

  it("tells the page about a new trip once its first run has finished", async () => {
    const onTripCreated = vi.fn();
    renderChat([{ events: withTripCreated(sampleRun("brief-first-message"), TRIP) }], {
      tripId: null,
      onTripCreated,
    });
    await type("Somewhere warm in May");
    await waitFor(() => expect(onTripCreated).toHaveBeenCalledWith(TRIP));
  });

  it("a declined first message creates no trip and stays put", async () => {
    const onTripCreated = vi.fn();
    renderChat([{ events: sampleRun("declined") }], { tripId: null, onTripCreated });
    await type("Write me a poem about my cat");
    expect(await within(log()).findByText(/I can't help with that/)).toBeInTheDocument();
    expect(onTripCreated).not.toHaveBeenCalled();
  });

  it("shows a reloaded trip's messages, with an older widget locked", async () => {
    const brief = (
      sampleRun("brief-first-message").find((e) => e.type === "ACTIVITY_SNAPSHOT") as unknown as {
        content: unknown;
      }
    ).content;
    renderChat([], {
      initialMessages: [
        { id: "1", role: "traveller", text: "Somewhere warm in May" },
        {
          id: "2",
          role: "layover",
          parts: [
            { type: "text", id: "2-text", text: "Is that right?" },
            { type: "widget", id: "2-0", widget: brief as never },
          ],
        },
        { id: "3", role: "traveller", text: "Make it 4 nights" },
      ],
    });
    expect(within(log()).getByText("Make it 4 nights")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm brief" })).toBeDisabled();
  });

  it("an error answer from the route says the message was not sent, not that the connection was lost", async () => {
    renderChat([{ status: 409 }]);
    await type("Hello");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "Layover could not take your message just now, so it was not sent.",
    );
    expect(alert).not.toHaveTextContent("Lost connection");
  });

  it("puts Stop in Send's place while answering; Stop keeps the partial reply and offers Ask again", async () => {
    const encoder = new TextEncoder();
    const events = sampleRun("brief-first-message").slice(0, 4);
    render(
      <ChatColumn
        chat={{
          tripId: TRIP,
          fetch: async (_url, init) =>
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
            ),
        }}
      />,
    );
    await type("Somewhere warm in May");
    await within(log()).findByText("I read that as two adults,");
    expect(screen.queryByRole("button", { name: "Send" })).not.toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Stop the answer" }));
    });
    expect(await screen.findByText("You stopped this answer.")).toBeInTheDocument();
    expect(within(log()).getByText("I read that as two adults,")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ask again" })).toBeInTheDocument();
    expect(screen.getByLabelText("Message to Layover")).toBeEnabled();
  });

  it("gives the message box its focus back when the reply ends", async () => {
    renderChat([{ events: sampleRun("declined") }]);
    const input = screen.getByLabelText("Message to Layover");
    input.focus();
    fireEvent.change(input, { target: { value: "Hello" } });
    await act(async () => {
      fireEvent.submit(input.closest("form")!);
    });
    await within(log()).findByText(/I can't help with that/);
    await waitFor(() => expect(input).toHaveFocus());
  });

  it("keeps what is happening now outside the log, so it is not read twice", async () => {
    renderChat([{ events: sampleRun("run-error") }]);
    await type("Hello");
    const alert = await screen.findByRole("alert");
    expect(log()).not.toContainElement(alert);
  });

  it("an older brief becomes an earlier version once a newer one arrives, with nothing to press", async () => {
    renderChat([
      { events: sampleRun("brief-first-message") },
      { events: sampleRun("brief-confirmed") },
    ]);
    await type("Somewhere warm in May");
    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: "Confirm brief" }));
    });
    expect(await screen.findByText("Confirmed by you")).toBeInTheDocument();
    expect(screen.getByText("Earlier version")).toBeInTheDocument();
    expect(screen.queryByText("Waiting for your OK")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm brief" })).not.toBeInTheDocument();
  });

  it("says web results stay in the chat", async () => {
    renderChat([{ events: sampleRun("web-results") }]);
    await type("Can I take a pushchair on Lisbon trams?");
    expect(
      await within(log()).findByText(
        "Web results stay in the chat. They are not added to your trip.",
      ),
    ).toBeInTheDocument();
  });

  it("a message that was not sent does not lock the brief before it", async () => {
    renderChat([{ events: sampleRun("brief-first-message") }, { status: 409 }]);
    await type("Somewhere warm in May");
    await screen.findByText("Waiting for your OK");
    await type("Make it 4 nights");
    await screen.findByRole("alert");
    expect(screen.getByRole("button", { name: "Confirm brief" })).toBeEnabled();
  });

  it("moves focus to the message box after Confirm, once the reply ends", async () => {
    renderChat([
      { events: sampleRun("brief-first-message") },
      { events: sampleRun("brief-confirmed") },
    ]);
    await type("Somewhere warm in May");
    await act(async () => {
      fireEvent.click(await screen.findByRole("button", { name: "Confirm brief" }));
    });
    await screen.findByText("Confirmed by you");
    await waitFor(() => expect(screen.getByLabelText("Message to Layover")).toHaveFocus());
  });

  describe("the trace row (N3)", () => {
    it("the trace row appears only on a finished reply", async () => {
      // A run that stays open after its widgets: Layover is still answering.
      const events = sampleRun("web-results").filter((event) => event.type !== "RUN_FINISHED");
      const encoder = new TextEncoder();
      const openStream = async () =>
        new Response(
          new ReadableStream({
            start(controller) {
              for (const event of events) {
                controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
              }
            },
          }),
          { headers: { "content-type": "text/event-stream" } },
        );
      render(<ChatColumn chat={{ tripId: TRIP, fetch: openStream }} />);
      await type("What is on in Lisbon?");
      await within(log()).findByText(/From a web search/);
      expect(screen.getByRole("status")).toHaveTextContent("Layover is answering");
      expect(screen.queryByRole("button", { name: /Show/ })).not.toBeInTheDocument();
      expect(screen.queryByText(/\d+ checks?\b/)).not.toBeInTheDocument();
    });

    // A finished run that shows one sample widget (schemas/samples/widgets/<kind>/filled.json).
    const widgetRun = (kind: string) => {
      const widget = JSON.parse(
        readFileSync(
          path.resolve(process.cwd(), "..", "schemas", "samples", "widgets", kind, "filled.json"),
          "utf8",
        ),
      );
      return [
        { type: "RUN_STARTED", threadId: TRIP, runId: "run-w" },
        { type: "ACTIVITY_SNAPSHOT", messageId: "run-w-w0", activityType: kind, content: widget },
        { type: "RUN_FINISHED", threadId: TRIP, runId: "run-w" },
      ] as never;
    };

    it("shows '{n} checks' on a finished reply with sourced widgets, and none on a brief", async () => {
      // The money and climate samples carry Frankfurter and Open-Meteo labels.
      renderChat([{ events: widgetRun("money") }, { events: sampleRun("brief-first-message") }]);
      await type("What is the euro rate?");
      expect(await within(log()).findByText(/^\d+ checks?\b/)).toBeInTheDocument();
      await type("Somewhere warm in May");
      await within(log()).findByText("Your brief");
      // The brief carries no source, so its reply has no trace row, and the first reply keeps its own.
      expect(within(log()).getAllByRole("button", { name: /Show/ })).toHaveLength(1);
    });

    it("a web-only reply says '1 web search', never '1 check'", async () => {
      renderChat([{ events: sampleRun("web-results") }]);
      await type("What is on in Lisbon?");
      const row = await within(log()).findByRole("button", { name: /Show/ });
      expect(row).toHaveTextContent(/^1 web search\b/);
      expect(row).not.toHaveTextContent(/check/i);
    });
  });

  describe("error cards (#290)", () => {
    const unloadable = {
      kind: "unloadable",
      state: "error",
      original_kind: "daylight",
      sources: [{ status: "unavailable", source: "Layover" }],
    };

    it("a trip opened with saved error cards has no alert", () => {
      renderChat([], {
        initialMessages: [
          { id: "1", role: "traveller", text: "Show my trip" },
          {
            id: "2",
            role: "layover",
            parts: [0, 1, 2].map((n) => ({
              type: "widget" as const,
              id: `2-${n}`,
              widget: unloadable as never,
            })),
          },
        ],
      });
      // The three cards are on the page, and none is announced.
      expect(
        within(log()).getAllByText(
          "Layover could not show this part of your trip. The rest is unchanged.",
        ),
      ).toHaveLength(3);
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });

    it("an error card that arrives in the stream is an alert", async () => {
      const run = [
        { type: "RUN_STARTED", threadId: TRIP, runId: "run-1" },
        {
          type: "ACTIVITY_SNAPSHOT",
          messageId: "run-1-w0",
          activityType: "unloadable",
          content: unloadable,
        },
        { type: "RUN_FINISHED", threadId: TRIP, runId: "run-1" },
      ] as never;
      renderChat([{ events: run }]);
      await type("Show my trip");
      const alert = await within(log()).findByRole("alert");
      expect(alert).toHaveTextContent("Unavailable");
    });
  });
});

describe("Add to trip in the chat", () => {
  const daylight = JSON.parse(
    readFileSync(
      path.resolve(process.cwd(), "..", "schemas", "samples", "widgets", "daylight", "filled.json"),
      "utf8",
    ),
  ) as { kind: string };
  const factRun = [
    { type: "RUN_STARTED", threadId: TRIP, runId: "r1" },
    {
      type: "ACTIVITY_SNAPSHOT",
      messageId: "m1",
      activityType: "daylight",
      content: daylight,
    },
    { type: "RUN_FINISHED", threadId: TRIP, runId: "r1" },
  ] as never;
  const PIN = {
    message_seq: 2,
    widget_index: 0,
    kind: "daylight",
    pinned_at: "2026-12-15T09:00:00Z",
  };

  function renderPinning(
    saved: unknown,
    events: ReturnType<typeof sampleRun> = factRun,
    send = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
      async () => new Response(JSON.stringify([PIN]), { status: 200 }),
    ),
  ) {
    const fake = fakeFetch([{ events }]);
    render(
      <PinsProvider tripId={TRIP} initial={[]} place="Lisbon" send={send}>
        <ChatColumn
          chat={{
            tripId: TRIP,
            fetch: fake.fetch,
            readSaved: async () => saved as never,
          }}
        />
      </PinsProvider>,
    );
    return send;
  }

  const savedReply = (seq: number, kinds: string[]) => [
    { seq: seq - 1, role: "traveller", text: "x", widgets: [], created_at: "" },
    { seq, role: "layover", text: "", widgets: kinds.map((kind) => ({ kind })), created_at: "" },
  ];

  it("offers Add to trip on a live fact card once its saved position is known, and pins that position", async () => {
    const send = renderPinning(savedReply(2, ["daylight"]));
    await type("When does it get dark in Lisbon?");
    const add = await screen.findByRole("button", { name: "Add to trip" });
    await act(async () => {
      fireEvent.click(add);
    });
    expect(JSON.parse(String(send.mock.calls[0]?.[1]?.body))).toEqual({
      message_seq: 2,
      widget_index: 0,
    });
    expect(await screen.findByText("Already in your trip")).toBeInTheDocument();
  });

  it("puts the button inside the card, above its source footer", async () => {
    renderPinning(savedReply(2, ["daylight"]));
    await type("When does it get dark in Lisbon?");
    const add = await screen.findByRole("button", { name: "Add to trip" });
    const card = add.closest("[data-widget]")!;
    const footer = card.querySelector("footer")!;
    expect(add.compareDocumentPosition(footer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("offers nothing when the saved reply is not this reply", async () => {
    renderPinning(savedReply(2, ["money"]));
    await type("When does it get dark in Lisbon?");
    await within(log()).findByText("Daylight");
    expect(screen.queryByRole("button", { name: "Add to trip" })).not.toBeInTheDocument();
  });

  it("offers nothing when the trip cannot be read again", async () => {
    renderPinning(null);
    await type("When does it get dark in Lisbon?");
    await within(log()).findByText("Daylight");
    expect(screen.queryByRole("button", { name: "Add to trip" })).not.toBeInTheDocument();
  });

  it("drops a saved-messages read that comes back after the next run has started", async () => {
    // Two quick runs with the same cards: the first run's read is slow, and by the time it comes
    // back the newest saved reply is the second run's (seq 4). It must not give the first reply
    // that position; the second run's own read does give it to the second reply.
    let releaseFirst: (value: unknown) => void = () => {};
    const firstRead = new Promise((resolve) => {
      releaseFirst = resolve;
    });
    const reads = [firstRead, Promise.resolve(savedReply(4, ["daylight"]))];
    const send = vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
      async () => new Response(JSON.stringify([{ ...PIN, message_seq: 4 }]), { status: 200 }),
    );
    const fake = fakeFetch([{ events: factRun }, { events: factRun }]);
    render(
      <PinsProvider tripId={TRIP} initial={[]} place="Lisbon" send={send}>
        <ChatColumn
          chat={{
            tripId: TRIP,
            fetch: fake.fetch,
            readSaved: async () => (await reads.shift()) as never,
          }}
        />
      </PinsProvider>,
    );
    await type("When does it get dark in Lisbon?");
    await within(log()).findByText("Daylight");
    await type("And in Porto?");
    const [add] = await screen.findAllByRole("button", { name: "Add to trip" });
    await act(async () => {
      releaseFirst(savedReply(4, ["daylight"]));
    });
    expect(screen.getAllByRole("button", { name: "Add to trip" })).toHaveLength(1);
    await act(async () => {
      fireEvent.click(add!);
    });
    expect(JSON.parse(String(send.mock.calls[0]?.[1]?.body))).toEqual({
      message_seq: 4,
      widget_index: 0,
    });
  });

  it("never offers it on web results, even on a working trip (WIDGET-15)", async () => {
    renderPinning(savedReply(2, ["web_results"]), sampleRun("web-results"));
    await type("Can I take a pushchair on Lisbon trams?");
    expect(await within(log()).findByText(/From a web search/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /add to trip/i })).not.toBeInTheDocument();
  });
});
