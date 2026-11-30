// @vitest-environment node
// The backend writes the AG-UI events itself (decision register, 29 Nov 2026), so every shared
// chat sample is checked against @ag-ui/core's own published schemas here, on the website side.
import { EventSchemas } from "@ag-ui/core/schemas";

import { readFileSync } from "node:fs";
import path from "node:path";

import { MAX_MESSAGE_LENGTH } from "./client";
import { CHAT_SAMPLES, sampleRun, tripCreated } from "./testing";

describe("the chat samples", () => {
  it("are all there", () => {
    expect(CHAT_SAMPLES.length).toBeGreaterThanOrEqual(7);
  });

  it.each(CHAT_SAMPLES)("%s: every event parses with @ag-ui/core's event schemas", (name) => {
    const events = sampleRun(name);
    expect(events.length).toBeGreaterThan(0);
    for (const event of events) {
      const parsed = EventSchemas.safeParse(event);
      expect(parsed.success, `${name}: ${JSON.stringify(event)}`).toBe(true);
    }
  });

  it.each(CHAT_SAMPLES)("%s: starts with RUN_STARTED and ends the run", (name) => {
    const types = sampleRun(name).map((event) => event.type);
    expect(types[0]).toBe("RUN_STARTED");
    expect(["RUN_FINISHED", "RUN_ERROR"]).toContain(types.at(-1));
  });

  it("the trip_created event (plan, Task 11) parses as an AG-UI CUSTOM event", () => {
    expect(EventSchemas.safeParse(tripCreated("AbCdEfGhIjKlMnOpQrStUv")).success).toBe(true);
  });

  it("the message box's limit is the contract's", () => {
    const schema = JSON.parse(
      readFileSync(
        path.resolve(process.cwd(), "..", "schemas", "chat", "chat-input.schema.json"),
        "utf8",
      ),
    );
    expect(schema.$defs.UserMessage.properties.content.maxLength).toBe(MAX_MESSAGE_LENGTH);
  });
});
