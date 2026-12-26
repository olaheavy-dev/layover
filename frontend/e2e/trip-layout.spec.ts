import AxeBuilder from "@axe-core/playwright";

import { NOT_TRAVEL, newTrip } from "./chat";
import { expect, LIBERTY_STYLE_URL, test } from "./fixtures";

// The trip page's frame (Page 2 review, G2a): the chat column, the live map and the floating
// panel from 1280 px; the header, the Chat | Trip switcher and the map above the panel's content
// below it. Tiles are answered by the fixture style (e2e/fixtures.ts), never the real service.

const TRIP = "/trip/sample-lisbon";

test.describe("the trip layout", () => {
  test("the trip layout switches at 1280 px", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(TRIP);
    await expect(page.getByRole("tablist")).toBeHidden();
    await expect(page.getByRole("button", { name: "Hide trip details" })).toBeVisible();
    await expect(page.getByLabel("Message to Layover")).toBeVisible();
    await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeVisible();

    await page.setViewportSize({ width: 1279, height: 900 });
    await expect(page.getByRole("tablist")).toBeVisible();
    await expect(page.getByRole("button", { name: "Hide trip details" })).toBeHidden();
    // The Trip tab is open: the panel's content is below the map, and the chat is on the other tab.
    await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeVisible();
    await expect(page.getByLabel("Message to Layover")).toBeHidden();
  });

  test("close and reopen the trip panel with the keyboard", async ({ page, isMobile }) => {
    test.skip(isMobile, "the floating panel is for 1280 px and wider");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(TRIP);
    const close = page.getByRole("button", { name: "Hide trip details" });
    await close.focus();
    await page.keyboard.press("Enter");
    const open = page.getByRole("button", { name: "Open your trip" });
    await expect(open).toBeFocused();
    await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeHidden();
    await page.keyboard.press("Enter");
    await expect(close).toBeFocused();
    await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeVisible();
  });

  test("reduced motion snaps the sheet", async ({ page, isMobile }) => {
    test.skip(!isMobile, "the sheet is for phones and tablets");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto(TRIP);
    const sheet = page.locator("[data-panel-body]");
    // The sheet's duration token is 0ms under reduced motion, so its height does not animate.
    await expect(sheet).toHaveCSS("transition-duration", "0s");
    await page.getByRole("button", { name: "Show less" }).click();
    await expect(page.locator("[data-sheet-frame]")).toHaveAttribute("data-sheet", "peek");
    // 6.5 rem at 16 px is 104 px, at once.
    expect(Math.round((await sheet.boundingBox())?.height ?? 0)).toBe(104);
  });

  test("the sheet's heights change by buttons, and focus stays on a button that is still there", async ({
    page,
    isMobile,
  }) => {
    test.skip(!isMobile, "the sheet is for phones and tablets");
    await page.goto(TRIP);
    const frame = page.locator("[data-sheet-frame]");
    await expect(frame).toHaveAttribute("data-sheet", "half");
    await page.getByRole("button", { name: "Show less" }).click();
    await expect(frame).toHaveAttribute("data-sheet", "peek");
    await expect(page.getByText("8 facts ready · Tap to view details")).toBeVisible();
    await page.getByRole("button", { name: "Open your trip" }).last().click();
    await expect(frame).toHaveAttribute("data-sheet", "half");
    await expect(page.getByRole("button", { name: "Show less" })).toBeFocused();
  });

  test("the map falls back when the style is refused", async ({ page }) => {
    // Registered after the fixture's route, so it answers first.
    await page.route(LIBERTY_STYLE_URL, (route) => route.abort());
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(TRIP);
    await expect(page.getByText("The map could not load.")).toBeVisible();
    // The credit stays, the places are still listed, and the panel still works.
    await expect(page.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
    await expect(page.getByRole("list", { name: "Places in the sample trip" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeVisible();
  });

  test("the fallback credit and failure message stay above the phone sheet", async ({
    page,
    isMobile,
  }) => {
    test.skip(!isMobile, "the sheet is for phones and tablets");
    await page.route(LIBERTY_STYLE_URL, (route) => route.abort());
    await page.goto(TRIP);
    const message = page.getByText("The map could not load.");
    await expect(message).toBeVisible();
    for (const height of ["half", "peek"]) {
      if (height === "peek") await page.getByRole("button", { name: "Show less" }).click();
      await expect(page.locator("[data-sheet-frame]")).toHaveAttribute("data-sheet", height);
      // Both finish moving with the sheet (250 ms); then the topmost element at their centres
      // is theirs, never the sheet's.
      await expect
        .poll(async () =>
          page.evaluate(() => {
            const covered = (element: Element | null) => {
              if (!element) return true;
              const box = element.getBoundingClientRect();
              const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
              return !hit || hit.closest("[data-panel-body]") !== null || !element.contains(hit);
            };
            const failure = document.querySelector("[data-map-failure]");
            const credit = document.querySelector("[data-map-fallback] a");
            return { failure: covered(failure), credit: covered(credit) };
          }),
        )
        .toEqual({ failure: false, credit: false });
    }
  });

  test("the map draws with the pins of the sample trip", async ({ page, isMobile }) => {
    test.skip(isMobile, "checked at desktop width; the phone map is checked by the layout tests");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(TRIP);
    await expect(page.locator(".maplibregl-canvas")).toBeVisible();
    await expect(page.locator("[data-pin]")).toHaveCount(2);
    await expect(page.locator("[data-pin][aria-hidden='true']")).toHaveCount(2);
  });

  // The captions beside the credit follow it above the sheet, at every height (OpenFreeMap's terms,
  // owner's answer to Question 7). Both must sit whole inside the strip of map above the sheet: the
  // caption's two lines at 390 px need more than the strip's 5 rem, so the strip grows to fit
  // (`--map-overlay-h`), and neither is cut off by the header or the sheet.
  test("the map caption and credit are visible above the sheet", async ({ page, isMobile }) => {
    test.skip(!isMobile, "the sheet is for phones and tablets");
    await page.goto(TRIP);
    await expect(page.locator("[data-map-caption]")).toBeVisible();
    await expect(page.locator(".maplibregl-ctrl-attrib a").first()).toBeVisible();
    for (const height of ["half", "peek", "full"]) {
      if (height === "peek") await page.getByRole("button", { name: "Show less" }).click();
      if (height === "full") {
        await page.getByRole("button", { name: "Show more" }).click();
        await page.getByRole("button", { name: "Show more" }).click();
      }
      await expect(page.locator("[data-sheet-frame]")).toHaveAttribute("data-sheet", height);
      // The sheet finishes moving in 250 ms. Then the caption and the credit's pill are each
      // wholly inside the map's frame and wholly above the sheet's top edge, and the topmost
      // element at the middle of each is theirs, never the sheet's.
      await expect
        .poll(async () =>
          page.evaluate(() => {
            const frame = document.querySelector("[data-sheet-frame]")!.getBoundingClientRect();
            const sheet = document.querySelector("[data-panel-body]")!.getBoundingClientRect();
            const check = (element: Element | null) => {
              if (!element) return false;
              const box = element.getBoundingClientRect();
              const inside = box.top >= frame.top - 0.5 && box.bottom <= sheet.top + 0.5;
              const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
              return inside && !!hit && element.contains(hit);
            };
            return {
              caption: check(document.querySelector("[data-map-caption]")),
              credit: check(document.querySelector(".maplibregl-ctrl-attrib")),
            };
          }),
        )
        .toEqual({ caption: true, credit: true });
    }
  });

  // Dragging the handle past full never lifts the sheet over the caption: mid-drag, before release,
  // the caption and the credit stay whole inside the map's frame and above the sheet's top edge.
  test("a drag past full keeps the caption whole while the handle is held", async ({
    page,
    isMobile,
  }) => {
    test.skip(!isMobile, "the sheet is for phones and tablets");
    await page.goto(TRIP);
    await expect(page.locator("[data-map-caption]")).toBeVisible();
    const handle = await page.locator("[data-sheet-handle]").boundingBox();
    expect(handle).not.toBeNull();
    const x = handle!.x + handle!.width / 2;
    await page.mouse.move(x, handle!.y + handle!.height / 2);
    await page.mouse.down();
    await page.mouse.move(x, 0, { steps: 12 });
    const whole = await page.evaluate(() => {
      const frame = document.querySelector("[data-sheet-frame]")!.getBoundingClientRect();
      const sheet = document.querySelector("[data-panel-body]")!.getBoundingClientRect();
      return ["[data-map-caption]", ".maplibregl-ctrl-attrib"].map((selector) => {
        const box = document.querySelector(selector)!.getBoundingClientRect();
        return box.top >= frame.top - 0.5 && box.bottom <= sheet.top + 0.5;
      });
    });
    await page.mouse.up();
    expect(whole).toEqual([true, true]);
  });

  // The camera keeps the chosen place's pin, the plane and the compared pins clear of the caption
  // and the credit, after picking the place and then Days in the index.
  for (const { width, height } of [
    { width: 390, height: 844 },
    { width: 768, height: 1024 },
    { width: 1440, height: 900 },
  ]) {
    test(`the marks stay clear of the caption and credit at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      // Reduced motion: the plane rests at the end and the camera jumps, so the marks hold still.
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goto(TRIP);
      await expect(page.locator("[data-map-caption]")).toBeVisible();
      for (const section of ["Lisbon", "Days"]) {
        await page
          .getByRole("navigation", { name: /sections/i })
          .getByRole("link", { name: section })
          .click();
        // The camera glides; wait until the marks stop moving.
        let last = "";
        await expect
          .poll(
            async () => {
              const now = await page.evaluate(() =>
                [...document.querySelectorAll("[data-pin], [data-mark]")]
                  .map((element) => {
                    const box = element.getBoundingClientRect();
                    return `${Math.round(box.x)},${Math.round(box.y)}`;
                  })
                  .join(" "),
              );
              const settled = now === last;
              last = now;
              return settled;
            },
            { intervals: [400] },
          )
          .toBe(true);
        const overlaps = await page.evaluate(() => {
          const covers = [
            document.querySelector("[data-map-caption]"),
            document.querySelector(".maplibregl-ctrl-attrib"),
          ].map((element) => element!.getBoundingClientRect());
          const hit = (a: DOMRect, b: DOMRect) =>
            a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
          return [...document.querySelectorAll("[data-pin], [data-mark]")]
            .filter((element) => {
              const box = element.getBoundingClientRect();
              return covers.some((cover) => hit(box, cover));
            })
            .map(
              (element) =>
                (element as HTMLElement).dataset.pin ?? (element as HTMLElement).dataset.mark,
            );
        });
        expect(overlaps, `${section} at ${width}`).toEqual([]);
      }
    });
  }

  for (const { width, height, gutter } of [
    { width: 1440, height: 900, gutter: 20 },
    { width: 768, height: 1024, gutter: 24 },
    { width: 390, height: 844, gutter: 16 },
  ]) {
    test(`fits at ${width} with a ${gutter} px gutter`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto(TRIP);
      await page.waitForLoadState("networkidle");
      const { scroll, inner } = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        inner: window.innerWidth,
      }));
      expect(scroll).toBeLessThanOrEqual(inner);
      // The chat column's side padding is the gutter (it is on every width, whichever tab shows).
      // (A hidden tab panel is not found by role, so it is found by its label.)
      const padding = await page
        .locator('[aria-label="Chat messages"]')
        .evaluate((element) => getComputedStyle(element).paddingInlineStart);
      expect(padding).toBe(`${gutter}px`);
    });

    test(`every control is at least 44 × 44 px at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto(TRIP);
      await page.waitForLoadState("networkidle");
      await expect(page.locator(".maplibregl-ctrl-attrib a").first()).toBeVisible();
      // Every control of the frame, icon-only ones too (named by aria-label), is measured. Links
      // inside the widget cards and the conversation's replies are the widgets' own (#365); the
      // panel's own controls are measured here.
      const small = await page.evaluate(() =>
        [...document.querySelectorAll("a, button, textarea")]
          .filter((element) => {
            const box = element.getBoundingClientRect();
            const style = getComputedStyle(element);
            return (
              box.width > 0 &&
              box.height > 0 &&
              style.visibility !== "hidden" &&
              !element.closest("[data-widget], [role='log']")
            );
          })
          .map((element) => {
            const box = element.getBoundingClientRect();
            const name =
              element.getAttribute("aria-label") ??
              (element.textContent?.trim().slice(0, 30) || "");
            return {
              what: `${element.tagName.toLowerCase()} ${name}`,
              width: Math.round(box.width),
              height: Math.round(box.height),
            };
          })
          .filter(({ width: w, height: h }) => w < 44 || h < 44),
      );
      expect(small).toEqual([]);
    });
  }

  test("no content sits outside a landmark, at every width", async ({ page }) => {
    // axe's "region" rule is a best practice, not a WCAG level, so the page checks run no tag for
    // it; this one runs it on the trip page (the phone tabs sit in a navigation landmark).
    for (const width of [390, 768, 1024, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(TRIP);
      await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeVisible();
      const { violations } = await new AxeBuilder({ page })
        .options({ runOnly: ["region"] })
        .analyze();
      expect(
        violations.map(({ id, nodes }) => ({ id, targets: nodes.map((n) => n.target) })),
      ).toEqual([]);
    }
  });

  test("the sample label shows once at each width, and on the Chat tab", async ({ page }) => {
    const label = page.getByText("Sample trip", { exact: true });
    const visible = async () => {
      let n = 0;
      for (const one of await label.all()) if (await one.isVisible()) n += 1;
      return n;
    };
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(TRIP);
    expect(await visible()).toBe(1);
    await page.getByRole("tab", { name: /^Chat/ }).click();
    await expect(page.getByLabel("Message to Layover")).toBeVisible();
    await expect(label.first()).toBeVisible();
    expect(await visible()).toBe(1);
    await page.setViewportSize({ width: 1440, height: 900 });
    expect(await visible()).toBe(1);
  });
});

// The trip panel's fact rows: no two controls' boxes overlap (axe's target-size rule), a source
// label's box never covers the figure above it, and the figure sits at the row's right edge.
for (const { width, height } of [
  { width: 390, height: 844 },
  { width: 1440, height: 900 },
]) {
  test(`the fact rows' targets do not overlap and pass axe at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto(TRIP);
    await page.waitForLoadState("networkidle");
    const facts = page.getByRole("list", { name: "Key facts" });
    await facts.scrollIntoViewIfNeeded();
    await expect(facts).toBeVisible();
    // Axe measures what is on screen, so each row is scrolled to the middle of the panel or sheet
    // and checked on its own: a row half under the sheet's edge is not a fault of the row.
    const rows = page.locator("[data-fact-row]");
    const count = await rows.count();
    expect(count).toBeGreaterThan(0);
    for (let index = 0; index < count; index++) {
      const row = rows.nth(index);
      await row.evaluate((element) => element.scrollIntoView({ block: "center" }));
      const { violations } = await new AxeBuilder({ page })
        .withRules(["target-size"])
        .include(`[data-fact-row]:nth-of-type(${index + 1})`)
        .analyze();
      expect(
        violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((n) => n.html.slice(0, 80)) })),
      ).toEqual([]);
    }

    const result = await page.evaluate(() => {
      const list = document.querySelector('[aria-label="Key facts"]')!;
      const boxes = [...list.querySelectorAll("a, button")].map((element) => {
        const box = element.getBoundingClientRect();
        return {
          name: element.textContent?.trim().slice(0, 30) ?? "",
          left: box.left,
          right: box.right,
          top: box.top,
          bottom: box.bottom,
        };
      });
      const overlaps: string[] = [];
      for (let i = 0; i < boxes.length; i++) {
        for (let j = i + 1; j < boxes.length; j++) {
          const a = boxes[i]!;
          const b = boxes[j]!;
          const across = Math.min(a.right, b.right) - Math.max(a.left, b.left);
          const down = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
          if (across > 0.5 && down > 0.5) overlaps.push(`${a.name} / ${b.name}`);
        }
      }
      // No target's box covers a row's figure (a negative margin would pull it up over it).
      for (const row of list.querySelectorAll("[data-fact-row]")) {
        const figure = row.querySelector(".font-display.text-xl")?.getBoundingClientRect();
        if (!figure) continue;
        for (const target of row.querySelectorAll("a, button")) {
          const box = target.getBoundingClientRect();
          const across = Math.min(box.right, figure.right) - Math.max(box.left, figure.left);
          const down = Math.min(box.bottom, figure.bottom) - Math.max(box.top, figure.top);
          if (across > 0.5 && down > 0.5) overlaps.push(`${target.textContent?.trim()} / figure`);
        }
      }
      // Each row's figure column ends at the row's right edge.
      const gaps = [...list.querySelectorAll("[data-fact-row]")].map((row) => {
        const figure = row.querySelector(".font-display.text-xl");
        const column = figure?.parentElement;
        return column
          ? row.getBoundingClientRect().right - column.getBoundingClientRect().right
          : 0;
      });
      return { overlaps, gaps };
    });
    expect(result.overlaps).toEqual([]);
    for (const gap of result.gaps) expect(gap).toBeLessThanOrEqual(2);
  });
}

// #470 (owner, 26 Dec 2026: "Hide strip, one-line box"): a window under 34rem (544 px) tall, such
// as a phone on its side or a page at 200% zoom, gives the chat the trip strip's room and most of
// the message box's. The chat's floor is what is left of the window, measured on 26 Dec 2026:
// window - header - tabs - one-line box (44 px, 12 px padding, 2 px border: 58) - the 24 px around
// it. Before the change the chat had 16, 16, 16 and 46 px, and the page ran over the window.
const SHORT = [
  { width: 844, height: 390, chat: 136 }, // 390 - 106 - 66 - 58 - 24
  { width: 195, height: 422, chat: 96 }, // 422 - 178 - 66 - 58 - 24
  { width: 640, height: 400, chat: 146 }, // 400 - 106 - 66 - 58 - 24
  { width: 720, height: 450, chat: 196 }, // 450 - 106 - 66 - 58 - 24
];
// Ordinary phones keep the strip and the taller box.
const ORDINARY = [
  { width: 390, height: 844 },
  { width: 360, height: 640 },
];

test.describe("the chat in a short window", () => {
  const open = async (page: import("@playwright/test").Page, width: number, height: number) => {
    await page.setViewportSize({ width, height });
    await page.goto(TRIP);
    await page.getByRole("tab", { name: "Chat" }).click();
  };
  const box = async (locator: import("@playwright/test").Locator) => (await locator.boundingBox())!;

  for (const { width, height, chat } of SHORT) {
    test(`${width} by ${height}: no trip strip, a one-line box, and room for the chat`, async ({
      page,
    }) => {
      await open(page, width, height);
      const message = page.getByRole("textbox", { name: "Message to Layover" });
      const log = page.getByRole("region", { name: "Chat messages" });
      const send = page.getByRole("button", { name: "Send" });
      await expect(page.getByRole("group", { name: "Your trip so far" })).toBeHidden();
      await expect(page.getByRole("tab", { name: "Trip" })).toBeVisible();
      expect((await box(log)).height).toBeGreaterThanOrEqual(chat);
      const one = await box(message);
      expect(one.height).toBeGreaterThanOrEqual(44);
      expect(one.height).toBeLessThanOrEqual(48);
      // The placeholder is one line too, never cut through the middle of a second.
      expect(await message.evaluate((el) => el.scrollHeight - el.clientHeight)).toBe(0);
      const button = await box(send);
      expect(button.width).toBeGreaterThanOrEqual(44);
      expect(button.height).toBeGreaterThanOrEqual(44);
      // Side by side, both whole inside the window.
      expect(one.x + one.width).toBeLessThanOrEqual(button.x);
      expect(button.x + button.width).toBeLessThanOrEqual(width);
      expect(button.y + button.height).toBeLessThanOrEqual(height);

      // A long message still grows the box, to no more than a fifth of the window (to the pixel).
      await message.fill("A long message about four nights somewhere warm. ".repeat(20));
      const grown = await box(message);
      expect(grown.height).toBeGreaterThan(one.height);
      expect(grown.height).toBeLessThanOrEqual(height / 5 + 1);
      const after = await box(send);
      expect(after.y + after.height).toBeLessThanOrEqual(height);
      expect((await box(log)).y + (await box(log)).height).toBeLessThanOrEqual(grown.y);
      // The focused box shows its focus ring, on the card around it.
      await message.focus();
      await expect(page.locator("form", { has: message })).not.toHaveCSS("box-shadow", "none");
    });
  }

  for (const { width, height } of ORDINARY) {
    test(`${width} by ${height}: the trip strip and the two-line box stay`, async ({ page }) => {
      await open(page, width, height);
      await expect(page.getByRole("group", { name: "Your trip so far" })).toBeVisible();
      const message = page.getByRole("textbox", { name: "Message to Layover" });
      expect((await box(message)).height).toBeGreaterThanOrEqual(52);
      expect((await box(page.getByRole("button", { name: "Send" }))).y).toBeGreaterThan(
        (await box(message)).y + (await box(message)).height - 1,
      );
    });
  }

  test("turning the phone changes the box at once", async ({ page }) => {
    await open(page, 390, 844);
    const message = page.getByRole("textbox", { name: "Message to Layover" });
    await message.fill("Hello");
    const tall = (await box(message)).height;
    await page.setViewportSize({ width: 844, height: 390 });
    await expect.poll(async () => (await box(message)).height).toBeLessThanOrEqual(48);
    await page.setViewportSize({ width: 390, height: 844 });
    await expect.poll(async () => (await box(message)).height).toBe(tall);
  });
});

for (const { width, height } of SHORT) {
  test(`the home page's conversation has a one-line box (${width} by ${height})`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    const message = page.getByRole("textbox", { name: "Message to Layover" });
    const send = page.getByRole("button", { name: "Send" });
    // Before a first message there is no chat to make room for.
    expect((await message.boundingBox())!.height).toBeGreaterThanOrEqual(52);
    await message.fill(NOT_TRAVEL);
    await send.click();
    await expect(page.getByText("I can't help with that.")).toBeVisible();
    await expect(message).toBeEnabled();
    await expect.poll(async () => (await message.boundingBox())!.height).toBeLessThanOrEqual(48);
    expect(await message.evaluate((el) => el.scrollHeight - el.clientHeight)).toBe(0);
  });
}

// Chromium draws no "…" on a text area's own placeholder: it cuts the words through a letter. The
// one-line box draws the same words itself, over the box, where they end in "…".
for (const [name, path] of [
  ["the trip's chat", TRIP],
  ["the home page's conversation", "/"],
] as const) {
  test(`a placeholder that doesn't fit ends in "…" in ${name}`, async ({ page }) => {
    await page.setViewportSize({ width: 195, height: 422 });
    await page.goto(path);
    const message = page.getByRole("textbox", { name: "Message to Layover" });
    if (path === "/") {
      await message.fill(NOT_TRAVEL);
      await page.getByRole("button", { name: "Send" }).click();
      await expect(page.getByText("I can't help with that.")).toBeVisible();
      await expect(message).toBeEnabled();
    } else {
      await page.getByRole("tab", { name: "Chat" }).click();
    }
    const words = (await message.getAttribute("placeholder"))!;
    const drawn = page.locator("[data-placeholder]");
    await expect(drawn).toHaveText(words);
    await expect(drawn).toHaveCSS("text-overflow", "ellipsis");
    await expect(drawn).toHaveCSS("white-space", "nowrap");
    // It doesn't fit, and it stays inside the box; the box's own placeholder is not drawn too.
    expect(await drawn.evaluate((el) => el.scrollWidth > el.clientWidth)).toBe(true);
    const [inner, outer] = [(await drawn.boundingBox())!, (await message.boundingBox())!];
    expect(inner.x + inner.width).toBeLessThanOrEqual(outer.x + outer.width + 1);
    expect(await message.evaluate((el) => getComputedStyle(el, "::placeholder").opacity)).toBe("0");
    await message.fill("Hello");
    await expect(drawn).toHaveCount(0);
  });
}

// At 320 px, "Near me" and Send beside the box left it too narrow to read what is typed.
test("the home page's conversation gives the box its own row at 320 by 500", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 500 });
  await page.goto("/");
  const message = page.getByRole("textbox", { name: "Message to Layover" });
  await message.fill(NOT_TRAVEL);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("I can't help with that.")).toBeVisible();
  await expect(message).toBeEnabled();
  await expect.poll(async () => (await message.boundingBox())!.height).toBeLessThanOrEqual(48);
  const box = (await message.boundingBox())!;
  expect(box.width).toBeGreaterThanOrEqual(160);
  const near = (await page.getByRole("button", { name: "Near me" }).boundingBox())!;
  expect(near.y).toBeGreaterThanOrEqual(box.y + box.height);
  const past = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(past).toBe(0);
});

// Only a narrow window needs that: a wide, short one keeps its single row beside "Near me".
test("the home page's conversation keeps one row at 1440 by 500", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 500 });
  await page.goto("/");
  const message = page.getByRole("textbox", { name: "Message to Layover" });
  await message.fill(NOT_TRAVEL);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("I can't help with that.")).toBeVisible();
  await expect(message).toBeEnabled();
  await expect.poll(async () => (await message.boundingBox())!.height).toBeLessThanOrEqual(48);
  const box = (await message.boundingBox())!;
  const send = (await page.getByRole("button", { name: "Send" }).boundingBox())!;
  expect(send.y).toBeLessThan(box.y + box.height);
});

// A window so short that the sheet and the map's caption leave the map no free height. Framing the
// trip into that room gave MapLibre a camera of NaN, and the page crashed (the step 3 gate).
test.describe("a trip with no free map in a short window", () => {
  for (const path of [TRIP, "/s/sample-lisbon"]) {
    test(`${path} opens at 844x390`, async ({ page }) => {
      await page.setViewportSize({ width: 844, height: 390 });
      await page.goto(path);
      await expect(page.locator("[data-hidden-layers]").first()).toBeAttached();
      // The camera moves after the map has loaded and after the caption's height is measured.
      await page.waitForTimeout(1000);
      // A crash in the camera is caught by the route's error page, not thrown to the window.
      await expect(page.getByText("Something went wrong")).toHaveCount(0);
      await expect(page.getByRole("heading", { level: 1 }).first()).toBeAttached();
    });
  }

  for (const width of [780, 844, 1024, 1200]) {
    test(`turning a phone to ${width}x390 keeps the trip`, async ({ page }) => {
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto(TRIP);
      await expect(page.locator("[data-hidden-layers]").first()).toBeAttached();
      await page.setViewportSize({ width, height: 390 });
      await page.waitForTimeout(1000);
      await page.getByRole("tab", { name: "Chat" }).click();
      await page.getByRole("tab", { name: "Trip" }).click();
      await page.waitForTimeout(1000);
      await expect(page.getByText("Something went wrong")).toHaveCount(0);
      await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeAttached();
    });
  }
});

// The brief card's hidden "(edit)" labels are positioned absolutely. Outside a positioned scroller
// they stayed where the chat's overflow put them, and the whole page scrolled past the window.
test("a brief card in the chat never makes the page scroll past a short window", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 407 });
  await newTrip(page);
  await expect(page.getByRole("button", { name: /\(edit\)$/ }).first()).toBeAttached();
  const past = () =>
    page.evaluate(() => document.documentElement.scrollHeight - window.innerHeight);
  await expect.poll(past).toBe(0);
});
