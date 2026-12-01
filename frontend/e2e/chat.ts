import { readFileSync } from "node:fs";
import path from "node:path";

import type { Page } from "@playwright/test";

// Helpers for the chat journeys. Two of them stand in for backend behaviour that arrives with
// build step 2's PR B (#155, plan Task 11), and each says so where it is used:
//
// - `announceNewTrips`: the backend's sample route creates a trip for every first message but
//   does not yet send the `trip_created` event the website waits for. This adds it to the real
//   stream (after RUN_STARTED, with the trip the route really created), so the rest of the journey
//   runs against the real routes and database. It adds nothing to a stream that already has the
//   event, and fails the test once PR B has merged and sends it, so it can't outlive its use.
//   Remove it once PR B sends the event.
// - `streamSample`: answers one chat request with a shared sample run (schemas/samples/chat), for
//   runs the sample routes can't stream yet (a declined first message, "which one?"). Remove each
//   use once PR B can stream that run.

const SAMPLES = path.resolve(__dirname, "..", "..", "schemas", "samples", "chat");

function sampleEvents(name: string): Record<string, unknown>[] {
  return (
    JSON.parse(readFileSync(path.join(SAMPLES, `${name}.json`), "utf8")) as {
      events: Record<string, unknown>[];
    }
  ).events;
}

function sse(events: Record<string, unknown>[]): string {
  return events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join("");
}

export async function announceNewTrips(page: Page) {
  await page.route("**/api/v1/chat", async (route) => {
    const response = await route.fetch();
    const frames = (await response.text()).split("\n\n").filter(Boolean);
    const events = frames.map((frame) => JSON.parse(frame.replace(/^data: /, "")));
    if (events.some((event) => event.type === "CUSTOM" && event.name === "trip_created")) {
      throw new Error(
        "The backend now sends trip_created (PR B, #155): remove announceNewTrips from e2e/chat.ts",
      );
    }
    const [started, ...rest] = events;
    const tripCreated = {
      type: "CUSTOM",
      name: "trip_created",
      value: { tripId: started.threadId },
    };
    await route.fulfill({ response, body: sse([started, tripCreated, ...rest]) });
  });
}

export async function streamSample(page: Page, url: string, name: string) {
  // Once only: the traveller's next message goes to the real route again.
  await page.route(
    url,
    (route) =>
      route.fulfill({
        status: 200,
        headers: { "content-type": "text/event-stream" },
        body: sse(sampleEvents(name)),
      }),
    { times: 1 },
  );
}

/** A new working trip made through the real route, as the welcome page makes it; its ID. */
export async function newTrip(
  page: Page,
  text = "Somewhere warm in May, about £800 for two",
): Promise<string> {
  await announceNewTrips(page);
  await page.goto("/");
  await page.getByLabel("Message to Layover").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
  await page.waitForURL(/\/trip\/[A-Za-z0-9_-]{22}$/);
  return new URL(page.url()).pathname.split("/").at(-1)!;
}
