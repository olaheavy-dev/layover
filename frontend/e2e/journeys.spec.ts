import { readFileSync } from "node:fs";
import path from "node:path";

import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";
import { FULL_BRIEF, LONDON_BRIEF, NOT_TRAVEL, WEB_QUESTION, newTrip } from "./chat";

// What a visitor does on each page, against the production build. The accessibility, CSP and
// screenshot checks for every page are in pages.spec.ts.

test.describe("the sample trip", () => {
  test("/trip/sample-lisbon shows the trip, labelled as a sample", async ({ page }) => {
    const response = await page.goto("/trip/sample-lisbon");
    expect(response?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lisbon, May");
    await expect(page.getByText("Sample trip").locator("visible=true").first()).toBeVisible();
  });

  test("/trip/sample-lisbon opens the Trip tab on a phone", async ({ page, isMobile }) => {
    test.skip(!isMobile, "the tabs are for phones and tablets");
    await page.goto("/trip/sample-lisbon");
    await expect(page.getByRole("tab", { name: "Trip" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Lisbon" })).toBeVisible();
  });

  for (const path of ["/trip/sample-lisbon", "/s/sample-lisbon"]) {
    test(`${path} marks the section in view in the index`, async ({ page, isMobile }) => {
      // The shared trip is one column below 1024 px; from there its place stays current while it
      // crosses the line, beside Stay and Days (Page 3 review), so this journey runs in one column.
      if (path.startsWith("/s/") && !isMobile)
        await page.setViewportSize({ width: 900, height: 720 });
      await page.goto(path);
      const index = page.getByRole("navigation", { name: "Sections of the trip" });
      const current = index.locator('a[aria-current="true"]');
      await expect(current).toHaveCount(1);
      // The shared trip's index starts with the place: its brief is in the frozen strip (owner's
      // answer to Question S1).
      await expect(current).toHaveText(path.startsWith("/s/") ? "Lisbon" : "Brief");
      await page.evaluate(() => {
        document.getElementById("days")?.scrollIntoView();
      });
      await expect(current).toHaveText("Days");
      await expect(index.locator('a[aria-current="true"]')).toHaveCount(1);
    });
  }

  for (const path of ["/trip/sample-lisbon", "/s/sample-lisbon"]) {
    test(`${path} index click marks the last section and keeps the top bar on screen`, async ({
      page,
    }) => {
      await page.goto(path);
      const index = page.getByRole("navigation", { name: "Sections of the trip" });
      if (await page.getByRole("tab", { name: "Trip" }).isVisible()) {
        await page.getByRole("tab", { name: "Trip" }).click();
      }
      const last = index.getByRole("link").last();
      const name = (await last.textContent()) ?? "";
      await last.click();
      await expect(index.locator('a[aria-current="true"]')).toHaveCount(1);
      await expect(index.locator('a[aria-current="true"]')).toHaveText(name);
      const top = await page.getByRole("banner").evaluate((el) => el.getBoundingClientRect().top);
      expect(top).toBe(0);
    });
  }

  for (const path of ["/trip/sample-lisbon", "/s/sample-lisbon"]) {
    test(`${path} index link activated by keyboard moves focus to the section heading`, async ({
      page,
      isMobile,
    }) => {
      test.skip(isMobile, "a keyboard journey: desktop only");
      await page.goto(path);
      const index = page.getByRole("navigation", { name: "Sections of the trip" });
      const link = index.getByRole("link").nth(1);
      const target = ((await link.getAttribute("href")) ?? "").slice(1);
      await link.focus();
      await page.keyboard.press("Enter");
      await expect(page.locator(`#${target}-title`)).toBeFocused();
      await expect(link).toHaveAttribute("aria-current", "true");
      const top = await page.getByRole("banner").evaluate((el) => el.getBoundingClientRect().top);
      expect(top).toBe(0);
    });
  }

  for (const path of ["/trip/sample-lisbon", "/s/sample-lisbon"]) {
    test(`${path} index follows the scroll on a wide, short canvas`, async ({ page, isMobile }) => {
      test.skip(isMobile, "sets its own desktop viewport");
      await page.setViewportSize({ width: 1920, height: 560 });
      await page.goto(path);
      const index = page.getByRole("navigation", { name: "Sections of the trip" });
      // Scroll the "place" section's top to just under the sticky index, as a reader would.
      await page.evaluate(() => {
        const canvas = document.querySelector('section[aria-label="Your trip"]') as HTMLElement;
        const target = document.getElementById("place") as HTMLElement;
        canvas.scrollTop +=
          target.getBoundingClientRect().top - canvas.getBoundingClientRect().top - 50;
      });
      await expect(index.locator('a[aria-current="true"]')).toHaveText(/Lisbon|Place/);
      // The shared trip is on its place from the start, so the check above cannot fail there: it
      // must also change, to the last section, when the canvas is scrolled to its end.
      if (path.startsWith("/s/")) {
        await page.evaluate(() => {
          const canvas = document.querySelector('section[aria-label="Your trip"]') as HTMLElement;
          canvas.scrollTop = canvas.scrollHeight;
        });
        await expect(index.locator('a[aria-current="true"]')).toHaveText("Compare");
      }
    });
  }

  test("the phone sheet at 390 px keeps the map credit visible", async ({ page, isMobile }) => {
    test.skip(!isMobile, "the sheet is for phones and tablets");
    await page.goto("/trip/sample-lisbon");
    const credit = page.locator(".maplibregl-ctrl-attrib").first();
    await expect(credit).toBeVisible();
    const sheet = page.locator("[data-sheet]").first();
    const more = page.getByRole("button", { name: "Show more" });
    const less = page.getByRole("button", { name: "Show less" });
    // Peek, half and full each leave the credit just above the sheet's top edge, never under it.
    for (const [action, height] of [
      [less, "peek"],
      [more, "half"],
      [more, "full"],
    ] as const) {
      await action.click();
      await expect(page.locator("[data-sheet-frame]")).toHaveAttribute("data-sheet", height);
      // The sheet and the credit finish moving together (250 ms).
      await expect
        .poll(async () => {
          const sheetBox = await page.locator("[data-panel-body]").boundingBox();
          const creditBox = await credit.boundingBox();
          return creditBox && sheetBox ? creditBox.y + creditBox.height <= sheetBox.y + 1 : false;
        })
        .toBe(true);
      await expect(credit).toBeInViewport();
    }
    await expect(sheet).toHaveAttribute("data-sheet", "full");
  });

  test("dragging the phone sheet keeps the map credit above it, mid-drag", async ({
    page,
    isMobile,
  }) => {
    test.skip(!isMobile, "the sheet is for phones and tablets");
    await page.goto("/trip/sample-lisbon");
    const credit = page.locator(".maplibregl-ctrl-attrib").first();
    await expect(credit).toBeVisible();
    const handle = await page.locator("[data-sheet-handle]").boundingBox();
    if (!handle) throw new Error("no handle");
    const x = handle.x + handle.width / 2;
    const y = handle.y + handle.height / 2;
    await page.mouse.move(x, y);
    await page.mouse.down();
    // Up in steps, never releasing: at each one the credit is the topmost thing at its centre.
    for (const up of [40, 80, 120, 160]) {
      await page.mouse.move(x, y - up);
      const covered = await page.evaluate(() => {
        const element = document.querySelector(".maplibregl-ctrl-attrib");
        if (!element) return true;
        const box = element.getBoundingClientRect();
        const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
        return !hit || !element.contains(hit) || hit.closest("[data-panel-body]") !== null;
      });
      expect(covered, `covered after dragging up ${up} px`).toBe(false);
    }
    await page.mouse.up();
  });

  test("the trip name is not clipped on a phone", async ({ page, isMobile }) => {
    test.skip(!isMobile, "the clipping shows on a phone");
    await page.goto("/trip/sample-lisbon");
    // The h1 is for screen readers; the name a phone shows is the header's own copy of it.
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Lisbon, May");
    const clipped = await page
      .locator("[data-trip-name]")
      .evaluate((el) => el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight);
    expect(clipped).toBe(false);
  });

  test("a long trip name stays within 390 px", async ({ page, isMobile }) => {
    test.skip(!isMobile, "the header's two-line name is for a phone");
    await page.goto("/trip/sample-lisbon");
    // No real run names a trip yet, so the long name is put in the heading here.
    const name = page.locator("[data-trip-name]");
    await name.evaluate((el) => {
      el.textContent = "A weekend in Newcastle upon Tyne, March";
    });
    const { scroll, inner } = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      inner: window.innerWidth,
    }));
    expect(scroll).toBeLessThanOrEqual(inner);
    for (const control of [
      page.getByRole("button", { name: "Share trip" }),
      page.getByRole("link", { name: "New trip" }),
    ]) {
      const box = await control.boundingBox();
      expect(box?.width).toBeGreaterThanOrEqual(44);
      expect(box?.height).toBeGreaterThanOrEqual(44);
    }
    // Both buttons stay on screen, to the right of the name.
    const share = await page.getByRole("button", { name: "Share trip" }).boundingBox();
    expect(share!.x + share!.width).toBeLessThanOrEqual(inner);
  });

  test("/s/sample-lisbon is a read-only copy with the as-of header", async ({ page }) => {
    const response = await page.goto("/s/sample-lisbon");
    expect(response?.status()).toBe(200);
    await expect(page.getByText("Sample trip").locator("visible=true").first()).toBeVisible();
    await expect(page.getByText("Shared trip, as of 18 Nov 2026")).toBeVisible();
    await expect(page.getByRole("link", { name: "Plan your own trip" }).first()).toHaveAttribute(
      "href",
      "/",
    );
    await expect(
      page.getByRole("button", { name: /edit|choose|add|swap|share trip|new trip/i }),
    ).toHaveCount(0);
    await expect(page.getByText(/budget/i)).toHaveCount(0);
    await expect(page.getByRole("textbox")).toHaveCount(0);
  });
});

test.describe("links that do not work", () => {
  for (const path of ["/trip/abc", "/s/abc"]) {
    test(`${path} answers 404 with the link-not-found page`, async ({ page }) => {
      const response = await page.goto(path);
      expect(response?.status()).toBe(404);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText("This link does not work");
      await expect(page.getByText("Link not found", { exact: true })).toBeVisible();
      await expect(page.getByRole("link", { name: "Plan a new trip" })).toHaveAttribute(
        "href",
        "/",
      );
    });
  }
});

test("/how-it-works shows the two rows, the promises, the drawer and no results", async ({
  page,
}) => {
  await page.goto("/how-it-works");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Plan a trip with figures you can actually check.",
  );
  await expect(page.getByRole("region", { name: "A sample fare and weather" })).toBeVisible();
  await expect(page.getByRole("region", { name: "A sample comparison of places" })).toBeVisible();
  await expect(
    page.getByRole("list", { name: "The six promises" }).getByRole("listitem"),
  ).toHaveCount(6);
  const drawer = page.locator("[data-sources-drawer]");
  await expect(drawer).not.toHaveAttribute("open", "");
  // Its own summary: a licence notice inside the drawer has one too.
  await page.locator("[data-sources-drawer] > summary").click();
  await expect(drawer.getByRole("heading", { level: 3 }).first()).toBeVisible();
  await expect(page.getByText(/evaluation results are not shown here yet/)).toBeVisible();
});

// Replaces "the welcome screen has the chat and the empty canvas": the v2 welcome page has the
// composer, the four prompts (Edinburgh in place of Porto) and a map with its card, and no Trip tab.
test("the welcome screen has the composer, the four examples and the map", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Where to next?");
  await expect(page.getByLabel("Message to Layover")).toBeVisible();
  for (const text of [
    "Somewhere warm in May, not sure where",
    "A weekend in Edinburgh, food and sights",
    "Do I need a visa for Turkey?",
    "Cheapest flights from Bristol in March",
  ]) {
    await expect(page.getByRole("button", { name: text })).toBeVisible();
  }
  await expect(page.getByRole("tab")).toHaveCount(0);
  await expect(page.getByText("Your trip builds on the map")).toBeVisible();
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
});

test.describe("the chat", () => {
  const conversation = (page: Page) => page.getByRole("log", { name: "Conversation with Layover" });

  test("a trip request opens its own trip page, with the conversation", async ({ page }) => {
    await newTrip(page);
    // No real run names a trip, so the page uses its fixed fallback name.
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("A new trip");
    const log = conversation(page);
    await expect(log.getByText(FULL_BRIEF)).toBeVisible();
    await expect(log.getByText("Waiting for your OK")).toBeVisible();
    await expect(log.getByText("I read that as:")).toBeVisible();
    await expect(
      log.getByText(/Is that right\? Nothing is searched until you confirm\./),
    ).toBeVisible();
  });

  test("a brief missing its nights asks for them and shows no summary", async ({ page }) => {
    await newTrip(page, "Somewhere warm in May, about £800 for two, from Manchester");
    const log = conversation(page);
    await expect(log.getByText("How many nights would you like to stay?")).toBeVisible();
    await expect(log.getByText("Waiting for your OK")).toHaveCount(0);
  });

  test("a declined first message stays on the welcome page", async ({ page }) => {
    // The classifier says not_travel: the run answers, makes no trip and sends no trip_created.
    await page.goto("/");
    await page.getByLabel("Message to Layover").fill(NOT_TRAVEL);
    await page.getByRole("button", { name: "Send" }).click();
    const log = conversation(page);
    await expect(log.getByText(/I can't help with that\./)).toBeVisible();
    await expect(page.getByLabel("Message to Layover")).toBeEnabled();
    expect(new URL(page.url()).pathname).toBe("/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Where to next?");
  });

  test("reload continues the brief", async ({ page }) => {
    const tripId = await newTrip(page);
    await page.reload();
    const log = conversation(page);
    // The same messages and the brief's chips come back from the saved trip.
    await expect(log.getByText(FULL_BRIEF)).toBeVisible();
    await expect(log.getByRole("button", { name: "From Manchester (MAN) (edit)" })).toBeVisible();
    await expect(log.getByText("Waiting for your OK")).toBeVisible();
    // Confirming goes on with the same trip, with no model call: the supervisor reads it.
    await log.getByRole("button", { name: "Confirm brief" }).click();
    await expect(log.getByText("Confirmed by you")).toBeVisible();
    expect(new URL(page.url()).pathname).toBe(`/trip/${tripId}`);
    // The trip panel follows the chat: it shows the same confirmed brief, with nothing left to press
    // (it is on the Trip tab on a phone, so it is only attached there).
    const panel = page.locator("#panel-trip");
    await expect(panel.getByText("Confirmed by you")).toBeAttached();
    await expect(panel.getByText("Waiting for your OK")).toHaveCount(0);
    await page.reload();
    await expect(log.getByText("Confirmed by you")).toBeVisible();
    await expect(log.getByText("Earlier version")).toBeVisible();
    await expect(log.getByRole("button", { name: "Confirm brief" })).toHaveCount(0);
  });

  test("which one? shows choices that send their label", async ({ page }) => {
    // London has more than one airport: the brief agent offers them and asks, and picks nothing.
    await newTrip(page, LONDON_BRIEF);
    const choices = page.getByRole("group", { name: "Which airport would you fly from?" });
    await expect(choices.getByRole("button")).toHaveCount(7);
    await choices.getByRole("button", { name: "London Gatwick (LGW)" }).click();
    const log = conversation(page);
    await expect(log.getByText("London Gatwick (LGW)", { exact: true }).last()).toBeVisible();
    await expect(choices.getByRole("button", { name: "London Gatwick (LGW)" })).toBeDisabled();
  });

  test("a web question shows results labelled as a web search", async ({ page }) => {
    await newTrip(page, WEB_QUESTION);
    const log = conversation(page);
    await expect(
      log.getByText("These results come from a web search. Layover has not checked them."),
    ).toBeVisible();
    await expect(log.getByText(/From a web search, not checked by Layover/).first()).toBeVisible();
    await expect(log.getByText(/Retrieved \d{1,2} \w{3} \d{4}/).first()).toBeVisible();
    // The recorded search has results: one of them is a link, shown by its own host.
    await expect(log.locator('a[href*="celina-tours.com"]').first()).toBeVisible();
  });

  test("a finished web reply shows its trace row, which opens and has a 44 px target", async ({
    page,
  }) => {
    // The scripted backend's only sourced reply is the web search, so the row counts "1 web
    // search" (never a "check"; owner, 14 Dec 2026). The "n checks" wording is unit-tested.
    await newTrip(page, WEB_QUESTION);
    const log = conversation(page);
    const row = log.getByRole("button", { name: /1 web search/ });
    await expect(row).toBeVisible();
    await expect(row).toHaveAttribute("aria-expanded", "false");
    expect((await row.boundingBox())!.height).toBeGreaterThanOrEqual(44);
    await row.focus();
    // The focus ring is drawn by the global :focus-visible rule.
    await page.keyboard.press("Tab");
    await page.keyboard.press("Shift+Tab");
    await expect(row).toBeFocused();
    expect(await row.evaluate((el) => getComputedStyle(el).outlineStyle)).not.toBe("none");
    await page.keyboard.press("Enter");
    await expect(row).toHaveAttribute("aria-expanded", "true");
    await expect(row).toContainText("Hide");
    await expect(log.getByText(/From a web search, not checked by Layover/).first()).toBeVisible();
    await row.scrollIntoViewIfNeeded();
    if (process.env.TRACE_SHOT) await page.screenshot({ path: process.env.TRACE_SHOT });
  });

  test("a retry after trip_created keeps one trip", async ({ page }) => {
    // The real backend runs the first message and makes the trip; the browser only gets the
    // stream up to trip_created, as if the connection dropped just after it (#178). The retry
    // therefore goes to the trip's own route. The backend's join when the connection drops
    // BEFORE trip_created is covered by test_chat_run.py, and the website's resend of the same
    // id and text by client.test.ts.
    let posts = 0;
    await page.route("**/api/v1/chat", async (route) => {
      posts += 1;
      const real = await route.fetch();
      const events = (await real.text()).split("\n\n").filter(Boolean);
      const end = events.findIndex((event) => event.includes('"trip_created"'));
      if (end < 0) throw new Error("no trip_created in the stream");
      await route.fulfill({
        status: 200,
        headers: { "content-type": "text/event-stream" },
        body: events.slice(0, end + 1).join("\n\n") + "\n\n",
      });
    });
    await page.goto("/");
    await page.getByLabel("Message to Layover").fill(FULL_BRIEF);
    await page.getByRole("button", { name: "Send" }).click();
    await page.getByRole("button", { name: "Try again" }).click();
    await page.waitForURL(/\/trip\/[A-Za-z0-9_-]{22}$/);
    const tripId = new URL(page.url()).pathname.split("/").at(-1)!;
    const log = conversation(page);
    await expect(log.getByText("Waiting for your OK")).toBeVisible();
    // The retry went to the trip's own route: the new-trip route was posted to once.
    expect(posts).toBe(1);
    await page.goto(`/trip/${tripId}`);
    expect(new URL(page.url()).pathname).toBe(`/trip/${tripId}`);
    await expect(log.getByText(FULL_BRIEF)).toHaveCount(1);
    await expect(log.getByText("I read that as:")).toHaveCount(1);
  });

  test("a working trip with no chosen place offers no Add to trip", async ({ page }) => {
    // Owner, 15 Dec 2026: "Add to trip" shows only when the trip has a chosen place and the card is
    // about it. This trip has agreed to none, and the follow-up's stream is answered here with a
    // daylight card (the shared sample). e2e/place.spec.ts adds an answer to a trip with a place.
    const tripId = await newTrip(page);
    const daylight = JSON.parse(
      readFileSync(
        path.resolve(
          process.cwd(),
          "..",
          "schemas",
          "samples",
          "widgets",
          "daylight",
          "filled.json",
        ),
        "utf8",
      ),
    );
    const events = [
      { type: "RUN_STARTED", threadId: tripId, runId: "r1" },
      { type: "ACTIVITY_SNAPSHOT", messageId: "m1", activityType: "daylight", content: daylight },
      { type: "RUN_FINISHED", threadId: tripId, runId: "r1" },
    ];
    await page.route(`**/api/v1/trips/${tripId}/chat`, (route) =>
      route.fulfill({
        status: 200,
        headers: { "content-type": "text/event-stream" },
        body: events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
      }),
    );
    let pinCalls = 0;
    await page.route(`**/api/v1/trips/${tripId}/pinned`, (route) => {
      pinCalls += 1;
      return route.fulfill({ status: 409, json: { status: 409, title: "Conflict" } });
    });
    await page.getByLabel("Message to Layover").fill("When does it get dark in Lisbon?");
    await page.getByRole("button", { name: "Send" }).click();
    const log = conversation(page);
    await expect(log.getByRole("heading", { name: "Daylight" })).toBeVisible();
    await expect(log.getByRole("button", { name: "Add to trip" })).toHaveCount(0);
    await expect(log.getByText("Already in your trip")).toHaveCount(0);
    expect(pinCalls).toBe(0);
  });
});

// #469: Next keeps the home page hidden while the trip shows (cacheComponents, React's Activity),
// and runs its effects again when Back shows it: the home page must not open the trip a second time.
test("Back from a new trip shows the home page, and a second trip still opens", async ({
  page,
}) => {
  const tripId = await newTrip(page);
  const trip = new RegExp(`/trip/${tripId}$`);

  await page.goBack();
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
  // Long enough for a second push to have happened.
  await page.waitForTimeout(1000);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("group", { name: "Or try one of these" })).toBeVisible();
  await expect(page.getByRole("log", { name: "Conversation with Layover" })).toBeEmpty();

  await page.goForward();
  await expect(page).toHaveURL(trip);

  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  await page.getByRole("textbox", { name: "Message to Layover" }).fill(FULL_BRIEF);
  await page.getByRole("button", { name: "Send" }).click();
  await page.waitForURL(/\/trip\/[A-Za-z0-9_-]{22}$/);
  await expect(page).not.toHaveURL(trip);
});
