import { readFileSync } from "node:fs";
import path from "node:path";

import { DATED_KINDS, FACT_KINDS, FactsError, streamFacts, type FactEvent } from "./facts";

const TRIP = "AbCdEfGhIjKlMnOpQrStUv";

const schema = (file: string) =>
  JSON.parse(readFileSync(path.resolve(process.cwd(), "..", "schemas", "facts", file), "utf8"));

const EVENTS: FactEvent[] = [
  { type: "start", place_id: "Q597", month_key: null, kinds: ["map", "money"] },
  { type: "absent", place_id: "Q597", kind: "time_difference" },
  { type: "done", place_id: "Q597" },
];

// The frames as the backend writes them (backend/src/app/chat/sse.py): `data: <json>`, blank line.
function answer(frames: string[], status = 200) {
  const encoder = new TextEncoder();
  return vi.fn<typeof fetch>(
    async () =>
      new Response(
        new ReadableStream({
          start(controller) {
            for (const frame of frames) controller.enqueue(encoder.encode(frame));
            controller.close();
          },
        }),
        { status },
      ),
  );
}
const frame = (event: unknown) => `data: ${JSON.stringify(event)}\n\n`;

async function read(events: AsyncGenerator<FactEvent>) {
  const seen: FactEvent[] = [];
  for await (const event of events) seen.push(event);
  return seen;
}

describe("streamFacts", () => {
  it("posts to the trip's facts route, naming a retried fact", async () => {
    const send = answer([]);
    await read(streamFacts(TRIP, undefined, send));
    await read(streamFacts(TRIP, "money", send));
    expect(send.mock.calls[0]![0]).toBe(`/api/v1/trips/${TRIP}/facts`);
    expect(send.mock.calls[0]![1]?.method).toBe("POST");
    expect(JSON.parse(String(send.mock.calls[0]![1]?.body))).toEqual({ retry: null });
    expect(JSON.parse(String(send.mock.calls[1]![1]?.body))).toEqual({ retry: "money" });
  });

  it("yields each event, also when a frame arrives in pieces", async () => {
    const whole = EVENTS.map(frame).join("");
    const send = answer([whole.slice(0, 7), whole.slice(7, 60), whole.slice(60)]);
    expect(await read(streamFacts(TRIP, undefined, send))).toEqual(EVENTS);
  });

  it("leaves out an event that is not one of the contract's", async () => {
    const send = answer([
      frame({ type: "guess", place_id: "Q597" }),
      frame({ type: "start", place_id: "Q597" }),
      // A run that does not say which month it is for can't be matched to the page.
      frame({ type: "start", place_id: "Q597", kinds: ["map"] }),
      frame({ type: "fact", place_id: "Q597", widget: null }),
      frame({ type: "done" }),
      frame(EVENTS[2]),
    ]);
    expect(await read(streamFacts(TRIP, undefined, send))).toEqual([EVENTS[2]]);
  });

  it("throws with the status of a refused request", async () => {
    const error = await read(streamFacts(TRIP, undefined, answer([], 409))).catch((e) => e);
    expect(error).toBeInstanceOf(FactsError);
    expect((error as FactsError).status).toBe(409);
  });
});

describe("streamFacts, a kind the website does not know", () => {
  it("drops that kind from a start and keeps the rest", async () => {
    const start = {
      type: "start",
      place_id: "Q597",
      month_key: "2027-06",
      kinds: ["map", "new_kind", "money"],
    };
    expect(await read(streamFacts(TRIP, undefined, answer([frame(start)])))).toEqual([
      { ...start, kinds: ["map", "money"] },
    ]);
  });
});

describe("the facts contract (schemas/facts)", () => {
  it("has the website's event types and required fields", () => {
    const events = schema("fact-event.schema.json");
    expect(Object.keys(events.discriminator.mapping).sort()).toEqual([
      "absent",
      "done",
      "fact",
      "start",
    ]);
    expect(events.$defs.FactsStart.required.sort()).toEqual([
      "kinds",
      "month_key",
      "place_id",
      "type",
    ]);
    expect(events.$defs.FactReady.required.sort()).toEqual(["place_id", "type", "widget"]);
    expect(events.$defs.FactAbsent.required.sort()).toEqual(["kind", "place_id", "type"]);
    expect(events.$defs.FactsDone.required.sort()).toEqual(["place_id", "type"]);
  });

  it("has the website's fact kinds", () => {
    const events = schema("fact-event.schema.json");
    expect(events.$defs.FactAbsent.properties.kind.enum).toEqual([...FACT_KINDS]);
    const request = schema("facts-request.schema.json");
    expect(request.properties.retry.anyOf[0].enum).toEqual([...FACT_KINDS]);
  });

  it("has the contract's whole set of dated kinds", () => {
    // No schema names the set, so it is read from the contract itself.
    const source = readFileSync(
      path.resolve(process.cwd(), "..", "backend/src/app/contract/facts.py"),
      "utf8",
    );
    const set = /DATED_KINDS: frozenset\[FactKind\] = frozenset\(\s*\{([^}]*)\}/.exec(source)![1]!;
    const names = [...set.matchAll(/"([a-z_]+)"/g)].map((match) => match[1]);
    expect([...DATED_KINDS].sort()).toEqual(names.sort());
  });
});
