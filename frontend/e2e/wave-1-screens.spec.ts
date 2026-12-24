import type { Locator, Page, TestInfo } from "@playwright/test";

import { newTrip } from "./chat";
import { mockExplore } from "./explore";
import { expect, test } from "./fixtures";

// Four problems found in the visual review of build step 3's first wave (#466): a long answer that
// opened at its end, a weather chart that grew with the screen, "View trip" opening at the brief,
// and two slips on the cards. Each width is set here, so the tests run in one project only; the
// phone's also run in the mobile project, which has touch.

const PLAN_LISBON = "Four nights in Lisbon in May, about £800 for two, from Manchester";
const LISBON_IN_SEPTEMBER = "What's Lisbon like in September?";
const ABOUT_LISBON = "What's Lisbon like in May?";

// The widths below 1280 px have the Chat | Trip switcher; 1440 px shows both at once.
const TAB_WIDTHS = [390, 768, 1024];
const WIDTHS = [...TAB_WIDTHS, 1440];
// Short enough that a weather answer is taller than the chat, and tall enough that it fits.
const SHORT = 700;
const TALL = 1800;

const onlyOnce = (info: TestInfo, width: number) =>
  test.skip(
    info.project.name !== "light" && !(info.project.name === "mobile" && width === 390),
    "the width is set by the test",
  );

const panel = (page: Page) => page.getByRole("region", { name: "Your trip", exact: true });
const log = (page: Page) => page.getByRole("log", { name: "Conversation with Layover" });
const chat = (page: Page) => page.getByRole("region", { name: "Chat messages" });
const newest = (page: Page) => log(page).locator(":scope > div").last();
const placeHeading = (page: Page) =>
  panel(page).getByRole("heading", { level: 2, name: "Lisbon", exact: true });

async function open(page: Page, tab: "Chat" | "Trip") {
  const button = page.getByRole("tab", { name: new RegExp(`^${tab}`) });
  if (await button.isVisible()) await button.click();
}

async function say(page: Page, text: string) {
  await open(page, "Chat");
  await page.getByLabel("Message to Layover").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

// A trip about Lisbon, agreed in the chat; the Chat tab stays open.
async function lisbon(page: Page) {
  await newTrip(page, PLAN_LISBON);
  await open(page, "Chat");
  await log(page).getByRole("button", { name: "Yes, use Lisbon", exact: true }).click();
  await expect(log(page).getByText(/Your trip is now about Lisbon\./)).toBeVisible();
  await expect(page.getByText(/^\d+ new cards in your trip\.$/)).toHaveCount(1);
}

// The chat's reply, handed to the page in stages: the words, then the first card, then the rest;
// or, for "the end", everything but the run's last event, then that. The route is the real one. A
// stage opens with `next(page)`.
declare global {
  interface Window {
    nextReplyStage?: () => void;
  }
}
async function stageReply(page: Page, hold: "cards" | "the end" = "cards") {
  await page.evaluate((hold) => {
    const real = window.fetch.bind(window);
    let opened = 0;
    let wake: () => void = () => {};
    window.nextReplyStage = () => {
      opened += 1;
      wake();
    };
    window.fetch = async (input, init) => {
      const url = input instanceof Request ? input.url : String(input);
      const response = await real(input, init);
      if (!url.endsWith("/chat")) return response;
      window.fetch = real;
      const frames = (await response.text()).split("\n\n").filter(Boolean);
      const card = frames.findIndex((frame) => frame.includes('"ACTIVITY_SNAPSHOT"'));
      const stages =
        hold === "cards"
          ? [frames.slice(0, card), [frames[card]!], frames.slice(card + 1)]
          : [frames.slice(0, -1), frames.slice(-1)];
      const encoder = new TextEncoder();
      const body = new ReadableStream<Uint8Array>({
        async start(controller) {
          for (let stage = 0; stage < stages.length; stage += 1) {
            while (opened < stage) await new Promise<void>((resolve) => (wake = resolve));
            for (const frame of stages[stage]!) controller.enqueue(encoder.encode(`${frame}\n\n`));
          }
          controller.close();
        },
      });
      return new Response(body, { status: response.status, headers: response.headers });
    };
  }, hold);
}
const next = (page: Page) => page.evaluate(() => window.nextReplyStage!());

const scrollTop = (page: Page) => chat(page).evaluate((el) => el.scrollTop);
const fromEnd = (page: Page) =>
  chat(page).evaluate((el) => el.scrollHeight - el.clientHeight - el.scrollTop);
// How far below the top of the chat's view an element starts.
async function below(page: Page, element: Locator) {
  return (await element.boundingBox())!.y - (await chat(page).boundingBox())!.y;
}
// The newest reply starts at the top of the chat: its first line is in view.
async function startsInView(page: Page) {
  await expect.poll(() => below(page, newest(page))).toBeGreaterThanOrEqual(-1);
  await expect.poll(() => below(page, newest(page))).toBeLessThanOrEqual(24);
}
const finished = (page: Page) =>
  expect(log(page).getByRole("button", { name: "Add to trip" })).toBeVisible();
const replyCard = (page: Page) => log(page).getByRole("img", { name: /^Chart of typical weather/ });

for (const width of WIDTHS) {
  test.describe(`a new answer in the chat (${width})`, () => {
    test.beforeEach(async ({ page }, info) => {
      onlyOnce(info, width);
      await page.setViewportSize({ width, height: SHORT });
      await lisbon(page);
    });

    test("taller than the chat, it stops with its first line in view", async ({ page }) => {
      await say(page, LISBON_IN_SEPTEMBER);
      await finished(page);
      const height = (await newest(page).boundingBox())!.height;
      expect(height).toBeGreaterThan((await chat(page).boundingBox())!.height);
      await startsInView(page);
    });

    test("shorter than the chat, it shows its end", async ({ page }) => {
      await page.setViewportSize({ width, height: TALL });
      await say(page, LISBON_IN_SEPTEMBER);
      await finished(page);
      await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
    });

    test("it holds its start as the reply grows, and the next message goes to the end", async ({
      page,
    }) => {
      await stageReply(page);
      await say(page, LISBON_IN_SEPTEMBER);
      await expect(newest(page).getByText(/Lisbon in September, typically/)).toBeVisible();
      await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
      await next(page);
      await expect(replyCard(page).last()).toBeVisible();
      await startsInView(page);
      const held = await scrollTop(page);
      await next(page);
      await finished(page);
      expect(await scrollTop(page)).toBe(held);

      await stageReply(page);
      await say(page, ABOUT_LISBON);
      await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
      await expect(log(page).getByText(ABOUT_LISBON, { exact: true })).toBeInViewport();
    });

    test("a traveller who scrolled up is not moved", async ({ page }) => {
      await stageReply(page);
      await say(page, LISBON_IN_SEPTEMBER);
      await expect(newest(page).getByText(/Lisbon in September, typically/)).toBeVisible();
      await chat(page).hover();
      await page.mouse.wheel(0, -4000);
      await expect.poll(() => scrollTop(page)).toBe(0);
      await next(page);
      await expect(replyCard(page).last()).toBeAttached();
      await next(page);
      await expect(log(page).getByRole("button", { name: "Add to trip" })).toBeAttached();
      expect(await scrollTop(page)).toBe(0);
    });

    test("a traveller who reads on down a held reply is not moved back", async ({ page }) => {
      await stageReply(page);
      await say(page, LISBON_IN_SEPTEMBER);
      await next(page);
      await expect(replyCard(page).last()).toBeVisible();
      await startsInView(page);
      // To the end, where the chat follows again: never back to the reply's start.
      await chat(page).hover();
      await page.mouse.wheel(0, 4000);
      await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
      await next(page);
      await finished(page);
      await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
    });
  });
}

test("a saved trip opens at the end of its chat", async ({ page }, info) => {
  onlyOnce(info, 390);
  await page.setViewportSize({ width: 390, height: SHORT });
  await lisbon(page);
  await say(page, LISBON_IN_SEPTEMBER);
  await finished(page);
  await page.reload();
  await open(page, "Chat");
  await expect(replyCard(page).last()).toBeAttached();
  await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
});

// The first message: its reply is read on the welcome page, then on the trip it made.
for (const width of [390, 768]) {
  test(`the first reply stops at its first line, on the welcome page and the trip (${width})`, async ({
    page,
  }, info) => {
    onlyOnce(info, width);
    await page.setViewportSize({ width, height: SHORT });
    await page.goto("/");
    await stageReply(page, "the end");
    await page.getByLabel("Message to Layover").fill(ABOUT_LISBON);
    await page.getByRole("button", { name: "Send" }).click();
    const welcome = page.getByRole("region", { name: "Chat messages and examples" });
    await expect(log(page).getByRole("button", { name: "Yes, use Lisbon" }).first()).toBeVisible();
    const fromTop = async (region: Locator) =>
      (await newest(page).boundingBox())!.y - (await region.boundingBox())!.y;
    expect((await newest(page).boundingBox())!.height).toBeGreaterThan(
      (await welcome.boundingBox())!.height,
    );
    await expect.poll(() => fromTop(welcome)).toBeGreaterThanOrEqual(-1);
    await expect.poll(() => fromTop(welcome)).toBeLessThanOrEqual(24);

    await next(page);
    await page.waitForURL(/\/trip\/[A-Za-z0-9_-]{22}$/);
    await expect(chat(page)).toBeVisible();
    expect((await newest(page).boundingBox())!.height).toBeGreaterThan(
      (await chat(page).boundingBox())!.height,
    );
    await startsInView(page);

    // The same trip, opened again, is an older one: it opens at its end.
    await page.reload();
    await expect(log(page).getByRole("button", { name: "Yes, use Lisbon" }).first()).toBeAttached();
    await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
  });
}

for (const width of TAB_WIDTHS) {
  test(`a reply that arrives behind the Trip tab is read from its first line (${width})`, async ({
    page,
  }, info) => {
    onlyOnce(info, width);
    await page.setViewportSize({ width, height: SHORT });
    await lisbon(page);
    await stageReply(page);
    await say(page, LISBON_IN_SEPTEMBER);
    await expect(newest(page).getByText(/Lisbon in September, typically/)).toBeVisible();
    await open(page, "Trip");
    await next(page);
    await next(page);
    // The chat is hidden, so it is found by its markup.
    await expect(
      page
        .locator('[role="log"]')
        .getByRole("button", { name: "Add to trip", includeHidden: true }),
    ).toBeAttached();
    await open(page, "Chat");
    await startsInView(page);
  });
}

// Month names are 10 units of a drawing 300 wide, so their size in px follows the chart's width.
const monthPx = (chart: Locator) =>
  chart.evaluate((svg) => (10 * svg.getBoundingClientRect().width) / 300);

for (const width of WIDTHS) {
  test(`the weather chart's month names are no larger than body text (${width})`, async ({
    page,
  }, info) => {
    onlyOnce(info, width);
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/dev/widgets");
    const charts = page.locator('svg[aria-label^="Chart of typical weather"]:visible');
    await expect(charts.first()).toBeVisible();
    const body = await page.evaluate(() => parseFloat(getComputedStyle(document.body).fontSize));
    for (const chart of await charts.all()) {
      expect(await monthPx(chart)).toBeLessThanOrEqual(body);
    }
    const height = async (state: string) =>
      (await page.locator(`[data-specimen="card-climate_chart-${state}"]`).boundingBox())!.height;
    expect(Math.abs((await height("loading")) - (await height("filled")))).toBeLessThanOrEqual(1);

    await lisbon(page);
    await say(page, LISBON_IN_SEPTEMBER);
    await finished(page);
    expect(await monthPx(replyCard(page).last())).toBeLessThanOrEqual(body);
    // The same card added to the trip.
    await log(page).getByRole("button", { name: "Add to trip" }).click();
    await expect(log(page).getByText("Already in your trip")).toBeVisible();
    await open(page, "Trip");
    const added = panel(page).getByRole("img", { name: /^Chart of typical weather/ });
    await added.scrollIntoViewIfNeeded();
    expect(await monthPx(added)).toBeLessThanOrEqual(body);
  });
}

// The place's heading is in view, just under the sticky index, which marks it.
async function atThePlace(page: Page) {
  const index = panel(page).getByRole("navigation", { name: "Sections of the trip" });
  const clear = async () => {
    const nav = (await index.boundingBox())!;
    return (await placeHeading(page).boundingBox())!.y - (nav.y + nav.height);
  };
  await expect.poll(clear).toBeGreaterThanOrEqual(0);
  await expect.poll(clear).toBeLessThanOrEqual(64);
  await expect(placeHeading(page)).toBeInViewport();
  await expect(index.getByRole("link", { name: "Lisbon" })).toHaveAttribute("aria-current", "true");
  // The small line above the name does not touch the index.
  const kicker = panel(page).getByText("The place you chose", { exact: true });
  const space = async () => {
    const nav = (await index.boundingBox())!;
    return (await kicker.boundingBox())!.y - (nav.y + nav.height);
  };
  await expect.poll(space).toBeGreaterThanOrEqual(10);
  await expect.poll(space).toBeLessThanOrEqual(14);
}

for (const width of [390, 1440]) {
  test(`each index link marks its section, with space above the place (${width})`, async ({
    page,
  }, info) => {
    onlyOnce(info, width);
    await page.setViewportSize({ width, height: 844 });
    await lisbon(page);
    await open(page, "Trip");
    const index = panel(page).getByRole("navigation", { name: "Sections of the trip" });
    for (const name of ["Brief", "Lisbon", "Brief"]) {
      await index.getByRole("link", { name }).click();
      await expect(index.getByRole("link", { name })).toHaveAttribute("aria-current", "true");
      if (name === "Lisbon") await atThePlace(page);
    }
    // The sample trip has short sections at its end, which cannot reach the index.
    await page.goto("/trip/sample-lisbon");
    const links = index.getByRole("link");
    await expect(links.first()).toBeVisible();
    const names = await links.allTextContents();
    expect(names.length).toBeGreaterThan(3);
    for (const name of [...names, ...[...names].reverse()]) {
      await index.getByRole("link", { name, exact: true }).click();
      await expect(index.getByRole("link", { name, exact: true })).toHaveAttribute(
        "aria-current",
        "true",
      );
    }
  });
}

for (const width of TAB_WIDTHS) {
  for (const way of ["View trip", "the Trip tab"] as const) {
    test(`with new facts, ${way} opens at the place (${width})`, async ({ page }, info) => {
      onlyOnce(info, width);
      await page.setViewportSize({ width, height: 844 });
      await lisbon(page);
      const tab = page.getByRole("tab", { name: /^Trip \d+ new$/ });
      await expect(tab).toBeVisible();
      if (way === "View trip") await page.getByRole("button", { name: "View trip" }).click();
      else await tab.click();
      await atThePlace(page);
      if (way === "the Trip tab")
        await expect(page.getByRole("tab", { name: "Trip" })).toBeFocused();

      // Nothing new now: the panel stays where the traveller leaves it.
      await panel(page).evaluate((el) => (el.scrollTop = 40));
      await open(page, "Chat");
      if (way === "View trip") await page.getByRole("button", { name: "View trip" }).click();
      else await open(page, "Trip");
      await expect(placeHeading(page)).toBeAttached();
      expect(await panel(page).evaluate((el) => el.scrollTop)).toBe(40);
    });
  }
}

test("with new facts, a sheet left at peek opens to show the place", async ({ page }, info) => {
  onlyOnce(info, 390);
  await page.setViewportSize({ width: 390, height: 844 });
  await newTrip(page, PLAN_LISBON);
  await open(page, "Trip");
  await page.getByRole("button", { name: "Show less" }).click();
  await open(page, "Chat");
  await log(page).getByRole("button", { name: "Yes, use Lisbon", exact: true }).click();
  await expect(page.getByRole("tab", { name: /^Trip \d+ new$/ })).toBeVisible();
  await page.getByRole("button", { name: "View trip" }).click();
  await atThePlace(page);
});

// The first line of the status word and of the source name start level, in every label shown.
const offsets = (page: Page) =>
  page.evaluate(() =>
    [...document.querySelectorAll("[data-source-label]")]
      .filter((label) => label.getClientRects().length > 0 && label.children.length > 1)
      .map((label) => {
        const firstLine = (element: Element) => {
          const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
          const range = document.createRange();
          range.selectNodeContents(walker.nextNode()!);
          return range.getClientRects()[0]!.top;
        };
        const [status, name] = [label.children[0]!, label.children[1]!];
        return {
          linked: name.tagName === "A",
          off: Math.abs(firstLine(status) - firstLine(name)),
          text: label.textContent,
        };
      }),
  );

for (const width of [390, 1024]) {
  test(`a source name is level with its status word, linked or not (${width})`, async ({
    page,
  }, info) => {
    onlyOnce(info, width);
    await page.setViewportSize({ width, height: 900 });
    // A recorded answer for Explore: no test reaches the outside services behind it.
    await mockExplore(page);
    const seen = new Set<boolean>();
    for (const path of ["/dev/widgets", "/trip/sample-lisbon", "/explore/lisbon"]) {
      await page.goto(path);
      await expect(page.locator("[data-source-label]").first()).toBeAttached();
      await page.evaluate(() => document.fonts.ready);
      const check = async () => {
        const labels = await offsets(page);
        for (const label of labels) seen.add(label.linked);
        expect(labels.filter((label) => label.off > 1)).toEqual([]);
      };
      await check();
      // Long names, so they wrap.
      await page.evaluate(() => {
        for (const label of document.querySelectorAll("[data-source-label]")) {
          const name = label.children[1];
          if (name) name.textContent = "A source with a very long name indeed ".repeat(3);
        }
      });
      await check();
    }
    expect([...seen].sort()).toEqual([false, true]);
  });
}
