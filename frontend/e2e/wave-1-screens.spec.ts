import AxeBuilder from "@axe-core/playwright";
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
// stage opens with `next(page)`. "cut" loses the run's last event, as a dropped connection does.
declare global {
  interface Window {
    nextReplyStage?: () => void;
  }
}
async function stageReply(page: Page, hold: "cards" | "the end" = "cards", cut = false) {
  await page.evaluate(
    ({ hold, cut }) => {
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
        if (cut) stages[stages.length - 1] = stages.at(-1)!.slice(0, -1);
        const encoder = new TextEncoder();
        const body = new ReadableStream<Uint8Array>({
          async start(controller) {
            // Stop aborts the request, and the stream with it.
            let stopped = false;
            init?.signal?.addEventListener("abort", () => {
              stopped = true;
              controller.error(new DOMException("Stopped", "AbortError"));
            });
            for (let stage = 0; stage < stages.length; stage += 1) {
              while (opened < stage) await new Promise<void>((resolve) => (wake = resolve));
              if (stopped) return;
              for (const frame of stages[stage]!)
                controller.enqueue(encoder.encode(`${frame}\n\n`));
            }
            controller.close();
          },
        });
        return new Response(body, { status: response.status, headers: response.headers });
      };
    },
    { hold, cut },
  );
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
      await expect(newest(page).getByText(/In September, Lisbon typically has/)).toBeVisible();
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
      await expect(newest(page).getByText(/In September, Lisbon typically has/)).toBeVisible();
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
    await expect(newest(page).getByText(/In September, Lisbon typically has/)).toBeVisible();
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

// Leaves the trip for the welcome page by its own link, then presses Back.
async function leaveAndReturn(page: Page) {
  await page.getByRole("link", { name: "Layover, home" }).locator("visible=true").first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Where to next?" })).toBeVisible();
  await page.goBack();
  await page.waitForURL(/\/trip\//);
  // The address changes before the page does: `open` would find no tab yet and do nothing.
  await expect(page.getByRole("heading", { level: 1, name: "Where to next?" })).toBeHidden();
}
// Two frames: a scroll the page makes on showing has happened by then.
const settle = (page: Page) =>
  page.evaluate(
    () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))),
  );
async function switchAndBack(page: Page) {
  await open(page, "Trip");
  await open(page, "Chat");
  await settle(page);
}

const PHONE = { width: 390, height: SHORT };

test.describe("a reply the traveller has read is left alone", () => {
  test.beforeEach(async ({ page }, info) => {
    onlyOnce(info, 390);
    await page.setViewportSize(PHONE);
    await lisbon(page);
  });

  test("scrolled up while it arrived, then read to the end", async ({ page }) => {
    await stageReply(page);
    await say(page, LISBON_IN_SEPTEMBER);
    await expect(newest(page).getByText(/In September, Lisbon typically has/)).toBeVisible();
    await chat(page).hover();
    await page.mouse.wheel(0, -4000);
    await expect.poll(() => scrollTop(page)).toBe(0);
    await next(page);
    await next(page);
    await expect(log(page).getByRole("button", { name: "Add to trip" })).toBeAttached();
    await page.mouse.wheel(0, 4000);
    await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
    await settle(page);
    await switchAndBack(page);
    expect(await fromEnd(page)).toBeLessThanOrEqual(1);
  });

  test("it fitted when it arrived, and the window shrank later", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 1300 });
    await say(page, LISBON_IN_SEPTEMBER);
    await finished(page);
    await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
    await page.setViewportSize({ width: 390, height: 600 });
    const before = await scrollTop(page);
    await settle(page);
    await switchAndBack(page);
    // Followed to the end or left where it was, never taken back to the reply's first line.
    expect([before, (await scrollTop(page)) + (await fromEnd(page))]).toContain(
      await scrollTop(page),
    );
    expect(
      await below(page, newest(page).getByText(/In September, Lisbon typically has/)),
    ).toBeLessThan(-24);
  });

  test("leaving a held reply and pressing Back keeps the place", async ({ page }) => {
    await say(page, LISBON_IN_SEPTEMBER);
    await finished(page);
    await startsInView(page);
    const held = await scrollTop(page);
    expect(held).toBeGreaterThan(0);
    await leaveAndReturn(page);
    await finished(page);
    await settle(page);
    expect(await scrollTop(page)).toBe(held);
  });

  test("leaving the trip panel and pressing Back keeps its place", async ({ page }) => {
    await page.getByRole("button", { name: "View trip" }).click();
    await atThePlace(page);
    await panel(page).evaluate((el) => (el.scrollTop += 500));
    const left = await panel(page).evaluate((el) => el.scrollTop);
    await settle(page);
    await leaveAndReturn(page);
    await open(page, "Trip");
    await expect(placeHeading(page)).toBeAttached();
    await settle(page);
    expect(await panel(page).evaluate((el) => el.scrollTop)).toBe(left);
  });
});

// A reply that stopped or failed says so where it can be seen, and says it once.
for (const scrolled of [false, true]) {
  const how = scrolled ? ", scrolled away" : "";
  for (const outcome of ["stopped", "failed"] as const) {
    test(`a ${outcome} reply says so in view${how}`, async ({ page }, info) => {
      onlyOnce(info, 390);
      await page.setViewportSize(PHONE);
      await lisbon(page);
      await stageReply(page, "cards", outcome === "failed");
      await say(page, LISBON_IN_SEPTEMBER);
      await next(page);
      await expect(replyCard(page).last()).toBeVisible();
      await startsInView(page);
      if (scrolled) {
        await chat(page).hover();
        await page.mouse.wheel(0, -4000);
        await expect.poll(() => scrollTop(page)).toBe(0);
      }
      if (outcome === "stopped") {
        await page.getByRole("button", { name: "Stop the answer" }).click();
      } else await next(page);
      const words =
        outcome === "stopped"
          ? "You stopped this answer."
          : "Layover could not finish this answer.";
      await noticeInView(page, words);
      if (!scrolled) await startsInView(page);
    });
  }
}

async function noticeInView(page: Page, words: string) {
  const notice = page.getByText(words);
  await expect(notice).toHaveCount(1);
  const button = page.getByRole("button", { name: /^(Ask again|Try again)$/ });
  for (const element of [notice, button]) await expect(element).toBeInViewport({ ratio: 1 });
  // Inside the chat's own view, not only the window.
  await expect
    .poll(async () => (await below(page, button)) + (await button.boundingBox())!.height)
    .toBeLessThanOrEqual((await chat(page).boundingBox())!.height);
}

test("a control focused under a failure notice comes out above it", async ({ page }, info) => {
  onlyOnce(info, 390);
  await page.setViewportSize(PHONE);
  await lisbon(page);
  await stageReply(page, "cards", true);
  await say(page, LISBON_IN_SEPTEMBER);
  await next(page);
  await expect(replyCard(page).last()).toBeVisible();
  await next(page);
  const notice = page.locator("[data-failure]");
  await expect(notice).toBeVisible();
  const control = log(page).locator("summary").last();
  // Scrolled so that the control is at the chat's foot, behind the notice.
  const hidden = (await below(page, control)) - (await chat(page).boundingBox())!.height + 50;
  await chat(page).evaluate((box, by) => (box.scrollTop += by), hidden);
  await control.focus();
  await expect
    .poll(async () => {
      const box = (await control.boundingBox())!;
      return box.y + box.height - (await notice.boundingBox())!.y;
    })
    .toBeLessThanOrEqual(0);
});

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const UNFINISHED = "Layover could not finish this answer.";
const position = (element: Locator) => element.evaluate((el) => getComputedStyle(el).position);
const welcomeChat = (page: Page) =>
  page.getByRole("region", { name: "Chat messages and examples" });
// How far a box's foot is below the foot of the view it scrolls in.
const under = async (element: Locator, view: Locator) => {
  const box = (await element.boundingBox())!;
  const around = (await view.boundingBox())!;
  return box.y + box.height - (around.y + around.height);
};

// A reply that failed on a trip, or a first reply that failed on the welcome page.
async function failedReply(page: Page, where: "trip" | "welcome", window: object) {
  if (where === "trip") {
    await page.setViewportSize(PHONE);
    await lisbon(page);
    await page.setViewportSize(window as { width: number; height: number });
    await stageReply(page, "cards", true);
    await say(page, LISBON_IN_SEPTEMBER);
    await next(page);
    await expect(replyCard(page).last()).toBeAttached();
  } else {
    await page.setViewportSize(window as { width: number; height: number });
    await page.goto("/");
    await stageReply(page, "the end", true);
    await page.getByLabel("Message to Layover").fill(ABOUT_LISBON);
    await page.getByRole("button", { name: "Send" }).click();
    await expect(log(page).getByRole("button", { name: "Yes, use Lisbon" })).toBeAttached();
  }
  await next(page);
  await expect(page.getByText(UNFINISHED)).toBeAttached();
  return where === "trip" ? chat(page) : welcomeChat(page);
}

for (const where of ["trip", "welcome"] as const) {
  for (const size of [
    { width: 844, height: 390 },
    { width: 720, height: 450 },
  ]) {
    test(`in a short window the notice scrolls with the chat (${where}, ${size.width}x${size.height})`, async ({
      page,
    }, info) => {
      onlyOnce(info, size.width);
      const view = await failedReply(page, where, size);
      const notice = page.locator("[data-failure]");
      expect(await position(notice)).not.toBe("sticky");
      const button = page.getByRole("button", { name: "Try again" });
      // Brought into view once: its button ends at the foot of the view (in a phone held sideways
      // the chat is smaller than the notice).
      await expect.poll(() => under(button, view)).toBeLessThanOrEqual(1);
      await expect.poll(() => under(button, view)).toBeGreaterThan(-24);
      // And the traveller can move off it: it covers nothing and does not pull them back.
      await view.evaluate((box) => (box.scrollTop = 0));
      await settle(page);
      expect(await view.evaluate((box) => box.scrollTop)).toBe(0);
    });
  }

  for (const colorScheme of ["light", "dark"] as const) {
    test(`with room, the notice stays at the very foot and passes axe (${where}, ${colorScheme})`, async ({
      page,
    }, info) => {
      onlyOnce(info, 390);
      await page.emulateMedia({ colorScheme });
      const view = await failedReply(page, where, PHONE);
      const notice = page.locator("[data-failure]");
      expect(await position(notice)).toBe("sticky");
      // Scrolled away: nothing of the reply shows under the notice.
      await view.evaluate((box) => (box.scrollTop = 0));
      await settle(page);
      await expect.poll(() => under(notice, view)).toBeGreaterThanOrEqual(-1);
      const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
      expect(violations.map(({ id, help }) => ({ id, help }))).toEqual([]);
    });
  }
}

const UPRIGHT = { width: 390, height: 844 };
const SIDEWAYS = { width: 844, height: 450 };
const retryInView = async (page: Page, view: Locator) => {
  const button = page.getByRole("button", { name: "Try again" });
  await expect.poll(() => under(button, view)).toBeLessThanOrEqual(1);
  await expect.poll(() => under(button, view)).toBeGreaterThan(-24);
};
const resize = async (page: Page, size: { width: number; height: number }) => {
  await page.setViewportSize(size);
  await settle(page);
};

for (const where of ["trip", "welcome"] as const) {
  test(`a notice that stops being held at the foot is brought into view, each time (${where})`, async ({
    page,
  }, info) => {
    onlyOnce(info, 390);
    const view = await failedReply(page, where, UPRIGHT);
    await settle(page);
    for (let turn = 0; turn < 2; turn++) {
      // Read from the top while the notice is held, then the phone is turned sideways.
      await view.evaluate((box) => (box.scrollTop = 0));
      await settle(page);
      await resize(page, SIDEWAYS);
      await retryInView(page, view);
      await resize(page, UPRIGHT);
    }

    // Short all along from here: the traveller's place is theirs.
    await resize(page, SIDEWAYS);
    await retryInView(page, view);
    await view.evaluate((box) => (box.scrollTop = 0));
    await settle(page);
    await resize(page, { ...SIDEWAYS, height: 430 });
    await settle(page);
    expect(await view.evaluate((box) => box.scrollTop)).toBe(0);
  });
}

test("a window turned short behind the Trip tab brings the notice into view on Chat", async ({
  page,
}, info) => {
  onlyOnce(info, 390);
  await page.setViewportSize(PHONE);
  await lisbon(page);
  await page.setViewportSize(UPRIGHT);
  await stageReply(page, "cards", true);
  await say(page, LISBON_IN_SEPTEMBER);
  await open(page, "Trip");
  await next(page);
  await next(page);
  await expect(page.getByText(UNFINISHED)).toBeAttached();
  await resize(page, SIDEWAYS);
  await open(page, "Chat");
  await retryInView(page, chat(page));
});

test("a reply that fails behind the Trip tab says so when the chat opens, once", async ({
  page,
}, info) => {
  onlyOnce(info, 720);
  await page.setViewportSize(PHONE);
  await lisbon(page);
  await page.setViewportSize({ width: 720, height: 450 });
  await stageReply(page, "cards", true);
  await say(page, LISBON_IN_SEPTEMBER);
  await open(page, "Trip");
  await next(page);
  await next(page);
  await expect(page.getByText(UNFINISHED)).toBeAttached();
  await settle(page);
  await open(page, "Chat");
  const button = page.getByRole("button", { name: "Try again" });
  await expect.poll(() => under(button, chat(page))).toBeLessThanOrEqual(1);
  await expect.poll(() => under(button, chat(page))).toBeGreaterThan(-24);

  // Shown once: the traveller's own place is theirs from then on.
  await chat(page).evaluate((box) => (box.scrollTop -= 300));
  await settle(page);
  const left = await scrollTop(page);
  await switchAndBack(page);
  await settle(page);
  expect(await scrollTop(page)).toBe(left);
});

test.describe("a box behind the other tab keeps its place on Back", () => {
  test.beforeEach(async ({ page }, info) => {
    onlyOnce(info, 390);
    await page.setViewportSize(PHONE);
    await lisbon(page);
  });
  const leaveFromHere = async (page: Page) => {
    await settle(page);
    await leaveAndReturn(page);
    await settle(page);
  };

  test("the chat, left on the Trip tab", async ({ page }) => {
    await say(page, LISBON_IN_SEPTEMBER);
    await finished(page);
    await startsInView(page);
    const held = await scrollTop(page);
    await open(page, "Trip");
    await leaveFromHere(page);
    await open(page, "Chat");
    await expect.poll(() => scrollTop(page)).toBe(held);
  });

  test("the panel, left on the Chat tab", async ({ page }) => {
    await page.getByRole("button", { name: "View trip" }).click();
    await atThePlace(page);
    await panel(page).evaluate((el) => (el.scrollTop += 500));
    const left = await panel(page).evaluate((el) => el.scrollTop);
    await settle(page);
    await open(page, "Chat");
    await leaveFromHere(page);
    await open(page, "Trip");
    await expect.poll(() => panel(page).evaluate((el) => el.scrollTop)).toBe(left);
  });
});

test("a small scroll while the answer arrives still stops it at its first line", async ({
  page,
}, info) => {
  onlyOnce(info, 390);
  await page.setViewportSize(PHONE);
  await lisbon(page);
  await stageReply(page);
  await say(page, LISBON_IN_SEPTEMBER);
  await expect(newest(page).getByText(/In September, Lisbon typically has/)).toBeVisible();
  await expect.poll(() => fromEnd(page)).toBeLessThanOrEqual(1);
  await chat(page).hover();
  await page.mouse.wheel(0, -20);
  await expect.poll(() => fromEnd(page)).toBeGreaterThan(10);
  await next(page);
  await expect(replyCard(page).last()).toBeVisible();
  await startsInView(page);
});

test("on the welcome page, a failed first reply says so in view", async ({ page }, info) => {
  onlyOnce(info, 390);
  await page.setViewportSize(PHONE);
  await page.goto("/");
  await stageReply(page, "the end", true);
  await page.getByLabel("Message to Layover").fill(ABOUT_LISBON);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(log(page).getByRole("button", { name: "Yes, use Lisbon" })).toBeAttached();
  await next(page);
  const region = page.getByRole("region", { name: "Chat messages and examples" });
  const words = page.getByText("Layover could not finish this answer.");
  await expect(words).toHaveCount(1);
  const button = page.getByRole("button", { name: "Try again" });
  await expect(button).toBeInViewport({ ratio: 1 });
  await expect
    .poll(async () => {
      const box = (await button.boundingBox())!;
      const around = (await region.boundingBox())!;
      return box.y + box.height - (around.y + around.height);
    })
    .toBeLessThanOrEqual(0);
});

test("in the comparison strip, a source name on its own row sits close under its status", async ({
  page,
}, info) => {
  onlyOnce(info, 390);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/how-it-works");
  const label = page
    .getByRole("region", { name: "A sample comparison of places" })
    .locator("[data-source-label]")
    .first();
  await expect(label).toBeVisible();
  const gap = await label.evaluate((root) => {
    const lines = (element: Element) => {
      const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
      const range = document.createRange();
      range.selectNodeContents(walker.nextNode()!);
      return range.getClientRects()[0]!;
    };
    return lines(root.children[1]!).top - lines(root.children[0]!).bottom;
  });
  expect(gap).toBeGreaterThan(0);
  // It was 4 px of padding under the status, no more.
  expect(gap).toBeLessThanOrEqual(5);
});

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
    // A label that names its source only has no status word to be level with.
    [...document.querySelectorAll("[data-source-label]:not([data-name-only])")]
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
