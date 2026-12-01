import type { Page } from "@playwright/test";

// Helpers for the chat journeys. They run against the real routes and database: the backend
// streams sample runs in the end-to-end tests (CHAT_REPLIES=samples, playwright.config.ts), sends
// `trip_created` itself when a first message keeps a trip, and streams the sample a first message
// names (`sample: declined`, `sample: departure-choices`; backend/src/app/api/chat.py). PR C's
// stand-ins for these (`announceNewTrips`, `streamSample`) were removed when PR B (#155) landed.

/** A new working trip made through the real route, as the welcome page makes it; its ID. */
export async function newTrip(
  page: Page,
  text = "Somewhere warm in May, about £800 for two",
): Promise<string> {
  await page.goto("/");
  await page.getByLabel("Message to Layover").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
  await page.waitForURL(/\/trip\/[A-Za-z0-9_-]{22}$/);
  return new URL(page.url()).pathname.split("/").at(-1)!;
}
