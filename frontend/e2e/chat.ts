import type { Page } from "@playwright/test";

// Helpers for the chat journeys. They run against the real routes, database and agent workflow:
// the backend answers from the scripted model (CHAT_REPLIES=scripted, playwright.config.ts;
// script: backend/src/app/llm/maf/scripted_replies.json, keyed by the exact message), so every
// message a journey sends needs an entry there. The backend sends `trip_created` itself when a
// first message keeps a trip.

/** A first message that gives the whole brief, with a departure that is one airport. */
export const FULL_BRIEF = "Four nights somewhere warm in May, about £800 for two, from Manchester";
/** A first message whose departure is a city with several airports. */
export const LONDON_BRIEF = "Four nights somewhere warm in May, about £800 for two, from London";
/** A first message that is not about travel: declined, no trip. */
export const NOT_TRAVEL = "Should I buy shares?";
/** A first message that needs a web search. */
export const WEB_QUESTION = "How do I get around Lisbon?";

/** A new working trip made through the real route, as the welcome page makes it; its ID. */
export async function newTrip(page: Page, text = FULL_BRIEF): Promise<string> {
  await page.goto("/");
  await page.getByLabel("Message to Layover").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
  await page.waitForURL(/\/trip\/[A-Za-z0-9_-]{22}$/);
  return new URL(page.url()).pathname.split("/").at(-1)!;
}
