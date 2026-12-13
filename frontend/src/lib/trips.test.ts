// @vitest-environment node
import { tripIsMissing, toChatMessages, tripNameOf } from "./trips";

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
        parts: [
          { type: "text", id: "saved-2-text", text: "Here it is" },
          { type: "widget", id: "saved-2-0", widget },
        ],
      },
      { id: "saved-3", role: "layover", parts: [{ type: "widget", id: "saved-3-0", widget }] },
    ]);
  });
});

describe("saved messages", () => {
  it("saved messages are not marked live", () => {
    const widget = { kind: "not_known", state: "not_known", missing: "x", sources: [] };
    const messages = toChatMessages([
      {
        seq: 1,
        role: "layover",
        text: "Here it is",
        widgets: [widget as never],
        created_at: "2026-11-30T09:00:00Z",
      },
    ]);
    expect(messages.every((message) => !("live" in message))).toBe(true);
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
        messages: [at(1, [brief("Older")]), at(2, [brief("Newer")])],
      }),
    ).toBe("Newer");
  });

  it("is 'A new trip' with no brief at all", () => {
    expect(tripNameOf({ id: "x", brief: null, departure: null, messages: [] })).toBe("A new trip");
  });
});
