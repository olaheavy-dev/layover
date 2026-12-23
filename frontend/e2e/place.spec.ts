import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";

import { newTrip } from "./chat";
import { expect, test } from "./fixtures";

// A trip's place, from the offer to the filled panel (build step 3, #369). The projects run it at
// 1280 px (light and dark) and 390 px (mobile). The offer, the chat and the facts route are the
// real ones; the backend answers from the scripted model and from scripted facts
// (CHAT_REPLIES=scripted), so no model or outside service is called. Every message sent here that
// code does not read by itself has its entry in backend/src/app/llm/maf/scripted_replies.json.
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

const PLAN_LISBON = "Four nights in Lisbon in May, about £800 for two, from Manchester";
const PLAN_BARCELONA = "A week in Barcelona";
const PLAN_PORTO = "Plan it around Porto instead";
const BACK_TO_LISBON = "Go back to Lisbon";
const IN_JUNE = "Go in June instead";

const panel = (page: Page) => page.getByRole("region", { name: "Your trip", exact: true });
const log = (page: Page) => page.getByRole("log", { name: "Conversation with Layover" });
const heading = (page: Page, name: string) =>
  panel(page).getByRole("heading", { level: 2, name, exact: true });
const card = (page: Page, name: string | RegExp) =>
  panel(page).getByRole("heading", { level: 3, name });
const FACTS = ["Money", "Daylight", "Public holidays", /^Time/, /^Sea/];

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
  for (const name of FACTS) await expect(card(page, name)).toBeVisible();
  await expect(panel(page).locator('[aria-busy="true"]')).toHaveCount(0);
}

async function agreeToLisbon(page: Page) {
  await newTrip(page, PLAN_LISBON);
  await answer(page, "Yes, use Lisbon");
  await filled(page, "Lisbon");
}

// Lets a test watch a facts run arrive in steps. The website still calls the real route: its events
// are only handed to the page stage by stage. A stage opens with `next(page)`.
declare global {
  interface Window {
    factsStages?: string[][];
    nextFactsStage?: () => void;
  }
}
async function stageFacts(page: Page, stages: string[][]) {
  await page.evaluate((wanted) => {
    const real = window.fetch.bind(window);
    let opened = 0;
    let wake: () => void = () => {};
    window.nextFactsStage = () => {
      opened += 1;
      wake();
    };
    window.fetch = async (input, init) => {
      const response = await real(input, init);
      if (init?.method !== "POST" || !String(input).endsWith("/facts")) return response;
      window.fetch = real;
      const frames = (await response.text()).split("\n\n").filter(Boolean);
      const stageOf = (frame: string) => {
        const event = JSON.parse(frame.slice("data: ".length));
        const name = event.widget?.kind ?? event.type;
        const at = wanted.findIndex((names) => names.includes(name));
        return at === -1 ? 1 : at;
      };
      const encoder = new TextEncoder();
      const body = new ReadableStream<Uint8Array>({
        async start(controller) {
          for (let stage = 0; stage < wanted.length; stage += 1) {
            while (opened < stage) await new Promise<void>((resolve) => (wake = resolve));
            for (const frame of frames.filter((frame) => stageOf(frame) === stage)) {
              controller.enqueue(encoder.encode(`${frame}\n\n`));
            }
          }
          controller.close();
        },
      });
      return new Response(body, { status: response.status, headers: response.headers });
    };
  }, stages);
}
const next = (page: Page) => page.evaluate(() => window.nextFactsStage!());

test.describe("a trip's place", () => {
  test("name a place, agree, see the panel fill and the map move, and keep it", async ({
    page,
  }) => {
    await newTrip(page, PLAN_LISBON);
    await expect(log(page).getByText("Plan this trip around Lisbon?").first()).toBeVisible();
    await stageFacts(page, [["start"], []]);
    await answer(page, "Yes, use Lisbon");
    await expect(log(page).getByText(/Your trip is now about Lisbon\./)).toBeVisible();
    await open(page, "Trip");
    await expect(heading(page, "Lisbon")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lisbon, May 2027");
    await expect(page).toHaveTitle("Lisbon, May 2027 · Layover");
    await expect(panel(page).getByText("Loading Money")).toBeAttached();
    await scan(page);

    await next(page);
    // New cards are announced once, as a count.
    await expect(page.getByText(/^\d+ new cards in your trip\.$/)).toHaveCount(1);
    await filled(page, "Lisbon");
    await expect(page.locator('[data-pin="centre"]')).toBeInViewport();
    await scan(page);

    await page.reload();
    await filled(page, "Lisbon");
    await open(page, "Chat");
    // The answered offer is locked, with the answer pressed.
    const yes = log(page).getByRole("button", { name: "Yes, use Lisbon" });
    await expect(yes).toBeDisabled();
    await expect(yes).toHaveAttribute("aria-pressed", "true");
    await expect(log(page).getByRole("button", { name: "Not yet" })).toBeDisabled();
  });

  test("a sea card that arrives late joins the others without moving focus", async ({ page }) => {
    await newTrip(page, PLAN_LISBON);
    await stageFacts(page, [["start"], [], ["sea_conditions", "done"]]);
    await answer(page, "Yes, use Lisbon");
    await open(page, "Trip");
    await expect(panel(page).getByText("Loading Daylight")).toBeAttached();
    // The sea is never promised: no loading card.
    await expect(card(page, /^Sea/)).toHaveCount(0);

    await next(page);
    await expect(card(page, "Daylight")).toBeVisible();
    await expect(panel(page).locator('[aria-busy="true"]')).toHaveCount(0);
    await expect(card(page, /^Sea/)).toHaveCount(0);
    // Nothing is said until the run is done.
    await expect(page.getByText(/new cards? in your trip\./)).toHaveCount(0);
    const details = panel(page)
      .getByRole("button", { name: /details/i })
      .first();
    await details.focus();

    await next(page);
    await expect(card(page, /^Sea/)).toBeVisible();
    await expect(details).toBeFocused();
    await expect(page.getByText(/^\d+ new cards in your trip\.$/)).toHaveCount(1);
  });

  test("a long sea period fits the row and the card", async ({ page }) => {
    // The longest period the backend writes, with a year left out (app/sources/sea.py).
    const period = "February 2023 to February 2026, without 2025";
    await page.route("**/api/v1/trips/*/facts", async (route) => {
      const response = await route.fetch();
      const body = await response.text();
      await route.fulfill({ response, body: body.replaceAll("a sample period", period) });
    });
    await agreeToLisbon(page);
    const text = panel(page).getByText(`Averages for ${period}`);
    await expect(text.first()).toBeVisible();
    const fits = () =>
      page.evaluate((wanted) => {
        const lines = [...document.querySelectorAll("span")].filter(
          (el) => el.textContent === wanted && el.getClientRects().length > 0,
        );
        const inside = lines.every((line) => {
          const box = line.getBoundingClientRect();
          const around = line.closest("li, article, section")!.getBoundingClientRect();
          return box.left >= around.left && box.right <= around.right;
        });
        const root = document.documentElement;
        return { lines: lines.length, inside, sideways: root.scrollWidth - root.clientWidth };
      }, `Averages for ${period}`);
    expect(await fits()).toEqual({ lines: 1, inside: true, sideways: 0 });

    // The row's details open the full card, which says the period again.
    const row = panel(page)
      .locator("li[data-fact-row]")
      .filter({ has: page.getByText(`Averages for ${period}`) });
    await row.getByRole("button", { name: /details/i }).click();
    await expect(text).toHaveCount(2);
    expect(await fits()).toEqual({ lines: 2, inside: true, sideways: 0 });
    await row.screenshot({ path: test.info().outputPath("long-sea-period.png") });
  });

  test("a new month never shows the old month's cards", async ({ page }) => {
    await agreeToLisbon(page);
    const may = /\b(1|15) May\b/;
    await expect(panel(page).getByText(may).first()).toBeVisible();
    await stageFacts(page, [["start"], []]);
    await say(page, IN_JUNE);
    await open(page, "Trip");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lisbon, June 2027");
    await expect(panel(page).getByText("Loading Daylight")).toBeAttached();
    await expect(panel(page).getByText(may)).toHaveCount(0);

    await next(page);
    await filled(page, "Lisbon");
    await expect(
      panel(page)
        .getByText(/\b(1|15) June\b/)
        .first(),
    ).toBeVisible();
    await expect(panel(page).getByText(may)).toHaveCount(0);
  });

  test("change the place and go back: the facts follow", async ({ page }) => {
    await agreeToLisbon(page);

    await say(page, PLAN_PORTO);
    await expect(log(page).getByText("Change this trip from Lisbon to Porto?")).toBeVisible();
    await expect(log(page).getByRole("button", { name: "Keep Lisbon" })).toBeEnabled();
    await answer(page, "Yes, change to Porto");
    await expect(log(page).getByText(/Lisbon's cards are kept if you go back\./)).toBeVisible();
    await filled(page, "Porto");
    await expect(heading(page, "Lisbon")).toHaveCount(0);
    await expect(panel(page).getByText(/\bLisbon\b/)).toHaveCount(0);

    await say(page, BACK_TO_LISBON);
    await answer(page, "Yes, change to Lisbon");
    await filled(page, "Lisbon");
    await expect(panel(page).getByText(/\bPorto\b/)).toHaveCount(0);
  });

  test("Keep and Not yet leave the trip as it was", async ({ page }) => {
    await newTrip(page, PLAN_LISBON);
    await answer(page, "Not yet");
    await expect(log(page).getByText(/No problem\./)).toBeVisible();
    await expect(log(page).getByRole("button", { name: "Not yet" })).toBeDisabled();
    await open(page, "Trip");
    await expect(heading(page, "Lisbon")).toHaveCount(0);
    await expect(card(page, "Daylight")).toHaveCount(0);

    await say(page, "use Lisbon");
    await filled(page, "Lisbon");
    await say(page, PLAN_PORTO);
    await answer(page, "Keep Lisbon");
    await expect(log(page).getByText(/Your trip stays about Lisbon\./)).toBeVisible();
    await filled(page, "Lisbon");
    await expect(heading(page, "Porto")).toHaveCount(0);
  });

  test("Which Barcelona: the pick is the yes, and stays picked after a reload", async ({
    page,
  }) => {
    await newTrip(page, PLAN_BARCELONA);
    await expect(
      log(page).getByText("Which Barcelona should this trip be about?").first(),
    ).toBeVisible();
    await scan(page);
    await answer(page, "Barcelona, Spain");
    await expect(log(page).getByText(/Your trip is now about Barcelona\./)).toBeVisible();
    await open(page, "Trip");
    await expect(heading(page, "Barcelona")).toBeVisible();
    // No month was given: the panel says so instead of showing weather or daylight.
    await expect(card(page, "Money")).toBeVisible();
    await expect(
      panel(page).getByText(
        "Tell Layover when you would go to see the weather, daylight and holidays.",
      ),
    ).toBeVisible();
    await expect(card(page, "Daylight")).toHaveCount(0);

    await page.reload();
    await open(page, "Chat");
    const picked = log(page).getByRole("button", { name: "Barcelona, Spain" });
    await expect(picked).toBeDisabled();
    await expect(picked).toHaveAttribute("aria-pressed", "true");
  });

  test("a yes sent again after a lost reply fills the panel once", async ({ page }) => {
    await newTrip(page, PLAN_LISBON);
    // The server answers and saves, but the reply never reaches the page.
    let lost = false;
    await page.route("**/api/v1/trips/*/chat", async (route) => {
      if (lost) return route.continue();
      lost = true;
      await route.fetch();
      await route.abort();
    });
    await answer(page, "Yes, use Lisbon");
    await expect(page.getByRole("alert").getByText("Lost connection.")).toBeVisible();
    await page.getByRole("alert").getByRole("button", { name: "Try again" }).click();
    await expect(log(page).getByText(/Your trip is now about Lisbon\./)).toHaveCount(1);
    await filled(page, "Lisbon");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lisbon, May 2027");
  });
});
