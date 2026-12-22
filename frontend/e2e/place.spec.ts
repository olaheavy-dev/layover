import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";

import { newTrip } from "./chat";
import { expect, test } from "./fixtures";

// A trip's place, from the offer to the filled panel (build step 3, #369). The projects run it at
// 1280 px (light and dark) and 390 px (mobile). NOT IN THE RUN YET: it needs the offer (#430) and
// the facts route (#431). Take `.fixme` off the describe once both are merged, and add the scripted
// replies for the messages below (backend/src/app/llm/maf/scripted_replies.json).
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

const PLAN_LISBON = "Four nights in Lisbon in May, about £800 for two, from Manchester";
const PLAN_PORTO = "Plan it around Porto instead";
const BACK_TO_LISBON = "Go back to Lisbon";

const panel = (page: Page) => page.getByRole("region", { name: "Your trip", exact: true });
const log = (page: Page) => page.getByRole("log", { name: "Conversation with Layover" });
const heading = (page: Page, name: string) =>
  panel(page).getByRole("heading", { level: 2, name, exact: true });

// On a phone the chat and the trip are two tabs; from 1280 px both show at once.
async function open(page: Page, tab: "Chat" | "Trip") {
  const button = page.getByRole("tab", { name: new RegExp(`^${tab}`) });
  if (await button.isVisible()) await button.click();
}

async function say(page: Page, text: string) {
  await open(page, "Chat");
  await page.getByLabel("Message to Layover").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

async function answer(page: Page, label: string) {
  await open(page, "Chat");
  await log(page).getByRole("button", { name: label, exact: true }).last().click();
}

async function scan(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect(violations.map(({ id, help, nodes }) => ({ id, help, nodes: nodes.length }))).toEqual([]);
}

async function filled(page: Page, place: string) {
  await open(page, "Trip");
  await expect(heading(page, place)).toBeVisible();
  for (const name of ["Daylight", `Time in ${place}`, "Public holidays"]) {
    await expect(panel(page).getByRole("heading", { name, exact: true })).toBeVisible();
  }
  await expect(panel(page).locator('[aria-busy="true"]')).toHaveCount(0);
}

test.describe.fixme("a trip's place", () => {
  test("name a place, agree, see the panel fill and the map move, and keep it", async ({
    page,
  }) => {
    // Holds the facts back until the loading panel has been scanned.
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    await page.route("**/api/v1/trips/*/facts", async (route) => {
      await gate;
      await route.continue();
    });

    await newTrip(page, PLAN_LISBON);
    await expect(log(page).getByText("Plan this trip around Lisbon?").first()).toBeVisible();
    await answer(page, "Yes, use Lisbon");
    await expect(log(page).getByText("Your trip is now about Lisbon.")).toBeVisible();
    await open(page, "Trip");
    await expect(heading(page, "Lisbon")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Lisbon/);
    await expect(page.locator('[data-pin="centre"]')).toHaveCount(1);
    await scan(page);

    release();
    // New cards are announced once, as a count.
    await expect(page.getByText(/^\d+ new cards? in your trip\.$/)).toHaveCount(1);
    await filled(page, "Lisbon");
    await expect(page.locator('[data-pin="centre"]')).toBeInViewport();
    await scan(page);

    await page.reload();
    await filled(page, "Lisbon");
  });

  test("change the place and go back: the facts and saved cards follow", async ({ page }) => {
    await newTrip(page, PLAN_LISBON);
    await answer(page, "Yes, use Lisbon");
    await filled(page, "Lisbon");

    // A side answer pinned under Lisbon.
    await say(page, "Are there public holidays in Lisbon in May?");
    const add = log(page).getByRole("button", { name: "Add to trip" });
    if (await add.isVisible()) await add.click();
    else await expect(log(page).getByText("Already in your trip").last()).toBeVisible();

    await say(page, PLAN_PORTO);
    await answer(page, "Yes, change to Porto");
    await filled(page, "Porto");
    await expect(heading(page, "Lisbon")).toHaveCount(0);
    await expect(
      panel(page).getByRole("heading", { name: "Time in Lisbon", exact: true }),
    ).toHaveCount(0);

    await say(page, BACK_TO_LISBON);
    await answer(page, "Yes, change to Lisbon");
    await filled(page, "Lisbon");
  });

  test("Not yet leaves the panel as it was", async ({ page }) => {
    await newTrip(page, PLAN_LISBON);
    await open(page, "Trip");
    const before = await panel(page).getByRole("heading").allTextContents();
    await answer(page, "Not yet");
    await expect(log(page).getByRole("button", { name: "Not yet" })).toBeDisabled();
    await open(page, "Trip");
    await expect(heading(page, "Lisbon")).toHaveCount(0);
    expect(await panel(page).getByRole("heading").allTextContents()).toEqual(before);
  });
});
