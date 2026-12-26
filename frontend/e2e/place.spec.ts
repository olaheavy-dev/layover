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
const BARCELONA_IN_MAY = "A holiday in Barcelona in May";
const ABOUT_LISBON = "What's Lisbon like in May?";
const LISBON_IN_SEPTEMBER = "What's Lisbon like in September?";

const panel = (page: Page) => page.getByRole("region", { name: "Your trip", exact: true });
const log = (page: Page) => page.getByRole("log", { name: "Conversation with Layover" });
const heading = (page: Page, name: string) =>
  panel(page).getByRole("heading", { level: 2, name, exact: true });
const card = (page: Page, name: string | RegExp) =>
  panel(page).getByRole("heading", { level: 3, name });
const brief = (page: Page) => panel(page).locator("#brief");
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

// How far the place's pin is from the middle of the map that nothing floats over: right of the
// panel from 1280 px, above the sheet below it, and above the credit (camera.ts).
const pinFromMiddle = (page: Page) =>
  page.evaluate(() => {
    const box = (selector: string) => document.querySelector(selector)!.getBoundingClientRect();
    const map = box("[data-map-frame]");
    const panel = box("[data-panel-body]");
    const credit = document.querySelector<HTMLElement>(".maplibregl-ctrl-bottom-right")!;
    const wide = window.innerWidth >= 1280;
    const left = wide ? panel.right - map.left + (panel.left - map.left) : 0;
    const under = (wide ? 0 : panel.height) + credit.offsetHeight;
    const pin = box('[data-pin="centre"]');
    return Math.hypot(
      pin.x + pin.width / 2 - (map.left + left + (map.width - left) / 2),
      pin.y + pin.height / 2 - (map.top + (map.height - under) / 2),
    );
  });

async function scan(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect(violations.map(({ id, help, nodes }) => ({ id, help, nodes: nodes.length }))).toEqual([]);
}

// Whether anything sticks out of a box that scrolls or clips it, from the element up.
const overflowing = (element: Element) => {
  const found: string[] = [];
  for (let box = element.parentElement; box; box = box.parentElement) {
    const { overflowX } = getComputedStyle(box);
    if (overflowX !== "visible" && box.scrollWidth > box.clientWidth) {
      found.push(`${box.tagName} ${box.scrollWidth}px in ${box.clientWidth}px`);
    }
  }
  return found;
};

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
    // The camera moved to Lisbon: the starting view holds Lisbon too, well away from the middle.
    await expect.poll(() => pinFromMiddle(page)).toBeLessThan(20);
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
    await expect(brief(page)).toContainText("May · 4 nights");
    const may = /\b(1|15) May\b/;
    await expect(panel(page).getByText(may).first()).toBeVisible();
    await stageFacts(page, [["start"], []]);
    await say(page, IN_JUNE);
    await open(page, "Trip");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lisbon, June 2027");
    // The brief says the new month without a reload, though the reply holds no brief card.
    await expect(brief(page)).toContainText("June · 4 nights");
    await expect(brief(page)).not.toContainText("May");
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

    // The brief still says June after a reload, where the chat's older brief cards count for nothing.
    await page.reload();
    await open(page, "Trip");
    await expect(brief(page)).toContainText("June · 4 nights");
  });

  test("change the place and go back: the facts follow", async ({ page }) => {
    await agreeToLisbon(page);

    await say(page, PLAN_PORTO);
    await expect(log(page).getByText("Change this trip from Lisbon to Porto?")).toBeVisible();
    await expect(log(page).getByRole("button", { name: "Keep Lisbon" })).toBeEnabled();
    await answer(page, "Yes, change to Porto");
    await expect(log(page).getByText(/Lisbon's cards are kept if you go back\./)).toBeVisible();
    await filled(page, "Porto");
    await expect(brief(page)).toContainText("May · 4 nights");
    await expect(heading(page, "Lisbon")).toHaveCount(0);
    await expect(panel(page).getByText(/\bLisbon\b/)).toHaveCount(0);

    await say(page, BACK_TO_LISBON);
    await answer(page, "Yes, change to Lisbon");
    await filled(page, "Lisbon");
    await expect(panel(page).getByText(/\bPorto\b/)).toHaveCount(0);
  });

  test("an answer added to the trip leaves with its place and returns with it", async ({
    page,
  }) => {
    await agreeToLisbon(page);
    const added = panel(page).locator("[data-pinned-cards]");

    // A side question for another month, so its card is not one the panel already holds.
    await say(page, LISBON_IN_SEPTEMBER);
    await expect(
      log(page).getByText(
        "In September, Lisbon typically has highs of 20°C, lows of 10°C and 5 rainy days (averages for 1991 to 2020).",
      ),
    ).toBeVisible();
    await log(page).getByRole("button", { name: "Add to trip" }).click();
    await expect(log(page).getByText("Already in your trip")).toBeVisible();
    await open(page, "Trip");
    await expect(added).toContainText("September");

    await say(page, PLAN_PORTO);
    await answer(page, "Yes, change to Porto");
    await filled(page, "Porto");
    await expect(added).toHaveCount(0);

    await say(page, BACK_TO_LISBON);
    await answer(page, "Yes, change to Lisbon");
    await filled(page, "Lisbon");
    await expect(added).toContainText("September");
  });

  test("a yes that brings a month puts it in the brief", async ({ page }) => {
    await newTrip(page, ABOUT_LISBON);
    await answer(page, "Yes, use Lisbon");
    await expect(log(page).getByText(/Layover is using May 2027\./)).toBeVisible();
    await filled(page, "Lisbon");
    await expect(brief(page)).toContainText("May 2027");
  });

  test("Try again leaves the heading clear of the panel's index", async ({ page }) => {
    let failed = false;
    await page.route("**/api/v1/trips/*/facts", async (route) => {
      if (failed) return route.continue();
      failed = true;
      const response = await route.fetch();
      const frames = (await response.text()).split("\n\n").map((frame) => {
        if (!frame) return frame;
        const event = JSON.parse(frame.slice("data: ".length));
        if (event.widget?.kind !== "time_difference") return frame;
        const { kind, about, place, sources } = event.widget;
        event.widget = { kind, about, place, sources, state: "error" };
        return `data: ${JSON.stringify(event)}`;
      });
      await route.fulfill({ response, body: frames.join("\n\n") });
    });
    await newTrip(page, PLAN_LISBON);
    await answer(page, "Yes, use Lisbon");
    await open(page, "Trip");
    const title = card(page, "Time in Lisbon");
    const again = panel(page).getByRole("button", { name: "Try again" });
    await expect(again).toBeVisible();
    // The heading is scrolled under the index, with its button still in view.
    const index = panel(page).getByRole("navigation", { name: "Sections of the trip" });
    await again.evaluate((button) => button.scrollIntoView({ block: "center" }));
    const under = (await title.boundingBox())!.y - (await index.boundingBox())!.y - 20;
    await title.evaluate((heading, by) => {
      let box = heading.parentElement!;
      while (box.scrollHeight <= box.clientHeight) box = box.parentElement!;
      box.scrollTop += by;
    }, under);
    // Pressed from the keyboard: a click would scroll the button into view first.
    await again.evaluate((button: HTMLElement) => button.click());
    await expect(title).toBeFocused();
    const clear = async () => {
      const nav = (await index.boundingBox())!;
      return (await title.boundingBox())!.y - (nav.y + nav.height);
    };
    await expect.poll(clear).toBeGreaterThanOrEqual(4);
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

  // "A week in <place>" is an itinerary (the classifier's prompt); a holiday is planning. Both ask
  // which Barcelona, and the pick is the yes.
  for (const message of [PLAN_BARCELONA, BARCELONA_IN_MAY]) {
    test(`Which Barcelona, after "${message}": the pick stays picked`, async ({ page }) => {
      const month = message === BARCELONA_IN_MAY;
      await newTrip(page, message);
      await expect(
        log(page).getByText("Which Barcelona should this trip be about?").first(),
      ).toBeVisible();
      if (!month) {
        await expect(
          log(page)
            .getByText(/Layover can't make day-by-day plans yet\./)
            .first(),
        ).toBeVisible();
      }
      await scan(page);
      await answer(page, "Barcelona, Spain");
      await expect(log(page).getByText(/Your trip is now about Barcelona\./)).toBeVisible();
      await open(page, "Trip");
      await expect(heading(page, "Barcelona")).toBeVisible();
      await expect(card(page, "Money")).toBeVisible();
      // With no month, the panel says so instead of showing weather or daylight.
      const note = panel(page).getByText(
        "Tell Layover when you would go to see the weather, daylight and holidays.",
      );
      await expect(note).toHaveCount(month ? 0 : 1);
      await expect(card(page, "Daylight")).toHaveCount(month ? 1 : 0);

      await page.reload();
      await open(page, "Chat");
      const picked = log(page).getByRole("button", { name: "Barcelona, Spain" });
      await expect(picked).toBeDisabled();
      await expect(picked).toHaveAttribute("aria-pressed", "true");
    });
  }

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

// Far north, on some days only a sunrise or only a sunset happens (#443). The words that stand for
// the other one are longer than a time, so they are checked at the narrowest widths.
test.describe("a day with only a sunrise, or only a sunset", () => {
  const CASES = [
    { only: "sunrise", sunrise: "01:01:00", sunset: null, words: "No sunset after that" },
    { only: "sunset", sunrise: null, sunset: "23:31:00", words: "Already up" },
  ] as const;

  // Every box in the panel that is wider than what holds it, or runs off the screen.
  const overflowing = (page: Page) =>
    page.evaluate(() => {
      const body = document.querySelector("[data-panel-body]")!;
      return [body, ...body.querySelectorAll("dl, dd, dt, span, p")]
        .filter((el) => el.getClientRects().length > 0 && !el.closest(".sr-only"))
        .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 0.5)
        .map((el) => el.textContent);
    });

  for (const { only, sunrise, sunset, words } of CASES) {
    test(`only a ${only}: the words fit the row and the card`, async ({ page, isMobile }) => {
      test.skip(!isMobile, "a phone's widths");
      // The real route's answer, with the daylight card's times changed to the far north's.
      await page.route("**/facts", async (route) => {
        const response = await route.fetch();
        const body = (await response.text())
          .split("\n\n")
          .map((frame) => {
            if (!frame.startsWith("data: ")) return frame;
            const event = JSON.parse(frame.slice("data: ".length));
            if (event.widget?.kind !== "daylight") return frame;
            Object.assign(event.widget, { only, sunrise, sunset, day_length_minutes: null });
            return `data: ${JSON.stringify(event)}`;
          })
          .join("\n\n");
        await route.fulfill({ response, body });
      });
      await newTrip(page, PLAN_LISBON);
      await answer(page, "Yes, use Lisbon");
      await filled(page, "Lisbon");
      for (const width of [360, 390]) {
        await page.setViewportSize({ width, height: 844 });
        await open(page, "Trip");
        await expect(panel(page).getByText(words)).toBeVisible();
        expect(await overflowing(page), `the row at ${width} px`).toEqual([]);
      }
      await panel(page).getByRole("button", { name: "Show details Daylight" }).click();
      for (const width of [390, 360]) {
        await page.setViewportSize({ width, height: 844 });
        await expect(panel(page).getByRole("definition").filter({ hasText: words })).toBeVisible();
        expect(await overflowing(page), `the card at ${width} px`).toEqual([]);
      }
    });
  }
});

test("what a place is like for food is answered with the guide's own words", async ({ page }) => {
  await agreeToLisbon(page);

  // Scripted: the search gives four made-up passages, and the picker takes three of them.
  await say(page, "What's Lisbon like for food?");
  await expect(
    log(page).getByText(
      "Here is what Wikivoyage's travel guide to Lisbon says, quoted word for word.",
    ),
  ).toBeVisible();
  const quotes = log(page).locator("blockquote").filter({ visible: true });
  await expect(quotes).toHaveCount(3);
  // A nested list keeps its indent.
  await expect(quotes.nth(1)).toHaveCSS("white-space", "pre-wrap");
  await expect(page.getByRole("link", { name: "CC BY-SA 4.0" }).first()).toBeVisible();
  const wide = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(wide).toBe(0);
  await scan(page);
});

test("a long word in a guide heading stays inside the chat", async ({ page }) => {
  await agreeToLisbon(page);

  await say(page, "What's Lisbon like for nightlife?");
  const heading = log(page).getByRole("heading", { level: 4, name: /^Sample nightlife/ });
  await expect(heading).toBeVisible();
  await expect(
    log(page).getByRole("heading", { name: "Travel guide: Lisbon" }).first(),
  ).toBeVisible();
  // The quoted passage warns of bag theft, so the official advice is linked under it.
  await expect(
    log(page).getByRole("link", { name: "GOV.UK's travel advice for Portugal" }),
  ).toHaveAttribute("href", "https://www.gov.uk/foreign-travel-advice/portugal");
  await scan(page);

  expect(await heading.evaluate(overflowing)).toEqual([]);
  expect(await log(page).locator("blockquote").first().evaluate(overflowing)).toEqual([]);
});
