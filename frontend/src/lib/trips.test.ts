// @vitest-environment node
import {
  factsOf,
  pinnedCardsOf,
  pinWidget,
  tripIsMissing,
  toChatMessages,
  tripNameOf,
} from "./trips";

const ID = "AbCdEfGhIjKlMnOpQrStUv";

function answering(status: number) {
  return vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
    async () => new Response("{}", { status }),
  );
}

describe("tripIsMissing", () => {
  it("is true only when the backend says 404", async () => {
    const send = answering(404);
    expect(await tripIsMissing(ID, { baseUrl: "http://api.test", fetch: send })).toBe(true);
    expect(send).toHaveBeenCalledWith(`http://api.test/v1/trips/${ID}`, expect.anything());
  });

  it("is false for a trip that exists", async () => {
    expect(await tripIsMissing(ID, { baseUrl: "http://api.test/", fetch: answering(200) })).toBe(
      false,
    );
  });

  it.each([500, 503, 422])(
    "leaves a %s to the page (its error page), not a 404",
    async (status) => {
      expect(
        await tripIsMissing(ID, { baseUrl: "http://api.test", fetch: answering(status) }),
      ).toBe(false);
    },
  );

  it("leaves an unreachable backend or an unset API_BASE_URL to the page", async () => {
    const failing = vi.fn(async () => {
      throw new TypeError("fetch failed");
    });
    expect(await tripIsMissing(ID, { baseUrl: "http://api.test", fetch: failing })).toBe(false);
    expect(await tripIsMissing(ID, { baseUrl: undefined, fetch: answering(404) })).toBe(false);
  });
});

describe("toChatMessages", () => {
  it("reads a saved Live label back as Cached with its capture time (decision 0025)", () => {
    const live = { status: "live", source: "Frankfurter", captured_at: "2026-11-18T09:00:00Z" };
    const [message] = toChatMessages([
      {
        seq: 2,
        role: "layover",
        text: "",
        widgets: [{ kind: "money", sources: [live] } as never],
        created_at: "2026-11-18T09:00:01Z",
      },
    ]);
    const part = message?.role === "layover" ? message.parts[0] : null;
    expect(part).toMatchObject({
      type: "widget",
      widget: { sources: [{ status: "cached", captured_at: live.captured_at }] },
    });
  });

  it("turns the saved messages into the chat's, text first, then the widgets", () => {
    const widget = { kind: "not_known", state: "not_known", missing: "x", sources: [] };
    const messages = toChatMessages([
      { seq: 1, role: "traveller", text: "Hello", widgets: [], created_at: "2026-11-30T09:00:00Z" },
      {
        seq: 2,
        role: "layover",
        text: "Here it is",
        widgets: [widget as never],
        created_at: "2026-11-30T09:00:01Z",
      },
      {
        seq: 3,
        role: "layover",
        text: "",
        widgets: [widget as never],
        created_at: "2026-11-30T09:00:02Z",
      },
    ]);
    expect(messages).toEqual([
      { id: "saved-1", role: "traveller", text: "Hello" },
      {
        id: "saved-2",
        role: "layover",
        seq: 2,
        parts: [
          { type: "text", id: "saved-2-text", text: "Here it is" },
          { type: "widget", id: "saved-2-0", widget },
        ],
      },
      {
        id: "saved-3",
        role: "layover",
        seq: 3,
        parts: [{ type: "widget", id: "saved-3-0", widget }],
      },
    ]);
  });
});

describe("tripNameOf", () => {
  const brief = (name: string) => ({ kind: "brief_summary", state: "filled", trip_name: name });
  const at = (seq: number, widgets: unknown[]) => ({
    seq,
    role: "layover" as const,
    text: "",
    widgets: widgets as never,
    created_at: "2026-11-30T09:00:00Z",
  });

  it("is the saved brief's name first", () => {
    expect(
      tripNameOf({
        id: "x",
        brief: brief("Saved") as never,
        departure: null,
        place: null,
        name: null,
        month_key: null,
        passed_month: null,
        facts: [],
        pinned: [],
        messages: [at(1, [brief("Shown")])],
      }),
    ).toBe("Saved");
  });

  it("is the last brief the chat showed when none is saved", () => {
    expect(
      tripNameOf({
        id: "x",
        brief: null,
        departure: null,
        place: null,
        name: null,
        month_key: null,
        passed_month: null,
        facts: [],
        pinned: [],
        messages: [at(1, [brief("Older")]), at(2, [brief("Newer")])],
      }),
    ).toBe("Newer");
  });

  it("is 'A new trip' with no brief at all", () => {
    expect(
      tripNameOf({
        id: "x",
        brief: null,
        departure: null,
        place: null,
        name: null,
        month_key: null,
        passed_month: null,
        facts: [],
        pinned: [],
        messages: [],
      }),
    ).toBe("A new trip");
  });
});

describe("pinnedCardsOf", () => {
  const daylight = { kind: "daylight", state: "filled", sources: [] };
  const message = (seq: number, widgets: unknown[]) => ({
    seq,
    role: "layover" as const,
    text: "",
    widgets: widgets as never,
    created_at: "2026-12-15T09:00:00Z",
  });
  const pin = (message_seq: number, widget_index: number) => ({
    message_seq,
    widget_index,
    kind: "daylight",
    pinned_at: "2026-12-15T09:00:00Z",
  });

  it("reads a saved Live label back as Cached (decision 0025)", () => {
    const live = { status: "live", source: "Frankfurter", captured_at: "2026-11-18T09:00:00Z" };
    const cards = pinnedCardsOf({
      messages: [message(2, [{ kind: "money", sources: [live] }])],
      pinned: [pin(2, 0)],
    });
    expect(cards[0]?.widget).toEqual({
      kind: "money",
      sources: [{ ...live, status: "cached" }],
    });
  });

  it("finds each pin's widget in its message, in the order pinned", () => {
    const cards = pinnedCardsOf({
      messages: [message(2, [{ kind: "money" }, daylight]), message(4, [daylight])],
      pinned: [pin(4, 0), pin(2, 1)],
    });
    expect(cards.map((c) => [c.message_seq, c.widget_index])).toEqual([
      [4, 0],
      [2, 1],
    ]);
    expect(cards[1]?.widget).toEqual(daylight);
  });

  it("leaves out a pin whose widget is gone or no longer loads", () => {
    const cards = pinnedCardsOf({
      messages: [message(2, [{ kind: "unloadable", state: "error" }])],
      pinned: [pin(2, 0), pin(2, 5), pin(9, 0)],
    });
    expect(cards).toEqual([]);
  });
});

describe("pinWidget", () => {
  const reply = (status: number, body: unknown) =>
    vi.fn<(url: string, init?: RequestInit) => Promise<Response>>(
      async () => new Response(JSON.stringify(body), { status }),
    );

  it("posts the position to the trip's pinned route and returns the list", async () => {
    const send = reply(200, [{ message_seq: 2, widget_index: 0 }]);
    const pins = await pinWidget(ID, { message_seq: 2, widget_index: 0 }, send);
    expect(pins).toEqual([{ message_seq: 2, widget_index: 0 }]);
    expect(send.mock.calls[0]?.[0]).toBe(`/api/v1/trips/${ID}/pinned`);
    expect(JSON.parse(String(send.mock.calls[0]?.[1]?.body))).toEqual({
      message_seq: 2,
      widget_index: 0,
    });
  });

  it.each([404, 409, 422, 500])("is null for a %s", async (status) => {
    expect(await pinWidget(ID, { message_seq: 2, widget_index: 0 }, reply(status, {}))).toBeNull();
  });

  it("is null when the network fails", async () => {
    const failing = vi.fn(async () => {
      throw new TypeError("network");
    });
    expect(await pinWidget(ID, { message_seq: 2, widget_index: 0 }, failing)).toBeNull();
  });
});

// Step 3: the saved place, name and facts of a working trip.
describe("a trip with a place", () => {
  const live = { status: "live", source: "Frankfurter", captured_at: "2026-11-18T09:00:00Z" };

  it("reads saved facts back as Cached (decision 0025)", () => {
    const [fact] = factsOf({ facts: [{ kind: "money", sources: [live] } as never] });
    expect(fact).toMatchObject({ sources: [{ status: "cached" }] });
  });

  it("is named by the server's name", () => {
    expect(tripNameOf({ name: "Lisbon, May 2027", brief: null, messages: [] } as never)).toBe(
      "Lisbon, May 2027",
    );
  });

  it("keeps which place each pin was saved with", () => {
    const [pinned] = pinnedCardsOf({
      messages: [
        {
          seq: 2,
          role: "layover",
          text: "",
          widgets: [{ kind: "money", sources: [] } as never],
          created_at: "2026-11-18T09:00:01Z",
        },
      ],
      pinned: [
        {
          message_seq: 2,
          widget_index: 0,
          kind: "money",
          pinned_at: "2026-11-18T09:00:02Z",
          place_id: "Q597",
          place_name: "Lisbon",
        },
      ],
    });
    expect(pinned).toMatchObject({ place_id: "Q597", place_name: "Lisbon" });
  });
});
