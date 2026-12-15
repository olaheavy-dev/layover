import AxeBuilder from "@axe-core/playwright";

import { expect, LIBERTY_STYLE_URL, test } from "./fixtures";

// The shared trip's dossier (Page 3 review): a centred 1200 px container with 16, 24 and 32 px of
// padding, no sideways scroll, and a 44 px target for every control. Tiles are answered by the
// fixture style (e2e/fixtures.ts), never the real service.

const SHARED = "/s/sample-lisbon";

// Source: docs/design/reviews/shared-trip/review.md, section 4 (Verification and guardrails):
// 16 px at 390, 24 px at 768, and at 1440 a 1200 px container with 32 px of padding, so the left
// edge is (1440 - 1200) / 2 + 32 = 152 px.
const WIDTHS = [
  { width: 390, edge: 16 },
  { width: 768, edge: 24 },
  { width: 1440, edge: 152 },
];

test.describe("the shared trip", () => {
  for (const { width, edge } of WIDTHS) {
    test(`fits at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(SHARED);
      await expect(page.getByRole("heading", { level: 1, name: "Lisbon, May" })).toBeVisible();
      const canvas = page.getByRole("region", { name: "Your trip", exact: true });
      const sizes = await canvas.evaluate((el) => ({
        scroll: el.scrollWidth,
        client: el.clientWidth,
        // The masthead's left edge, where the container's padding ends.
        left: (el.querySelector("h1") as HTMLElement).getBoundingClientRect().left,
      }));
      // The canvas never scrolls sideways, and neither does the page.
      expect(sizes.scroll).toBeLessThanOrEqual(sizes.client);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
        width,
      );
      // The h1 sits inside the photo card with 20 px of its own padding.
      const rect = await page
        .locator("[data-photo-scrim]")
        .first()
        .evaluate((el) => el.parentElement!.getBoundingClientRect().left);
      expect(Math.round(rect)).toBe(
        width === 1440 ? Math.round((sizes.client - 1200) / 2 + 32) : edge,
      );
      expect(Math.round(sizes.left)).toBeGreaterThanOrEqual(edge);
    });
  }

  test("every control is at least 44 × 44 px", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 900 });
    await page.goto(SHARED);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const small = await page.evaluate(() => {
      const visible = (el: Element) => {
        const box = el.getBoundingClientRect();
        const style = getComputedStyle(el);
        return box.width > 0 && box.height > 0 && style.visibility !== "hidden";
      };
      return (
        [...document.querySelectorAll("a[href], button")]
          // The map's own credit links are MapLibre's text, inside the map's credit box.
          .filter((el) => visible(el) && !el.closest(".maplibregl-ctrl, [data-map-fallback]"))
          .map((el) => {
            const box = el.getBoundingClientRect();
            return {
              name: (el.textContent ?? "").trim().slice(0, 40),
              w: box.width,
              h: box.height,
            };
          })
          .filter(({ w, h }) => w < 43.5 || h < 43.5)
      );
    });
    expect(small).toEqual([]);
  });

  test("the banner map keeps the credit and the route caption", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(SHARED);
    // Inside the banner map: a source label elsewhere also names OpenStreetMap.
    const map = page.locator("[data-credit-at]");
    await expect(map.getByRole("link", { name: "OpenStreetMap" }).first()).toBeVisible();
    await expect(map.locator("[data-map-caption]")).toHaveText(
      "Arc is a symbol, not the flight path · Order of stops, not a walking route",
    );
    await expect(page.getByRole("link", { name: "Explore Lisbon" })).toHaveAttribute(
      "href",
      "/explore/lisbon",
    );
  });

  test("the banner map has a real height and holds its caption and credit", async ({ page }) => {
    // toBeVisible misses a box clipped by an ancestor's overflow, so the boxes are measured.
    for (const width of [390, 768, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(SHARED);
      const map = page.locator("[data-credit-at]");
      await expect(map.locator("[data-map-caption]")).toBeVisible();
      const boxes = await page.evaluate(() => {
        const map = document.querySelector("[data-credit-at]") as HTMLElement;
        const card = map.closest("[data-map-card]") as HTMLElement;
        const box = (el: Element | null) => el?.getBoundingClientRect().toJSON();
        return {
          map: box(map),
          card: box(card),
          caption: box(map.querySelector("[data-map-caption]")),
          credit: box(map.querySelector(".maplibregl-ctrl-attrib")),
        };
      });
      expect(boxes.map!.height, `map height at ${width}`).toBeGreaterThanOrEqual(200);
      for (const part of [boxes.caption!, boxes.credit!]) {
        expect(part.top).toBeGreaterThanOrEqual(boxes.card!.top);
        expect(part.bottom).toBeLessThanOrEqual(boxes.card!.bottom);
        expect(part.left).toBeGreaterThanOrEqual(boxes.card!.left);
        expect(part.right).toBeLessThanOrEqual(boxes.card!.right);
      }
    }
  });

  test.describe("the index in two columns", () => {
    const current = (page: import("@playwright/test").Page) =>
      page
        .getByRole("navigation", { name: "Sections of the trip" })
        .locator('a[aria-current="true"]');
    // Scrolls, then waits two frames so the scroll event and the observers have run.
    const nudge = (page: import("@playwright/test").Page, by: number) =>
      page.evaluate(
        (delta) =>
          new Promise<void>((done) => {
            (document.querySelector('section[aria-label="Your trip"]') as HTMLElement).scrollBy(
              0,
              delta,
            );
            requestAnimationFrame(() => requestAnimationFrame(() => done()));
          }),
        by,
      );

    test.beforeEach(async ({ isMobile }) => {
      test.skip(isMobile, "two columns need 1024 px or more");
    });

    test("opening #days marks Days", async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.goto(`${SHARED}#days`);
      await expect(current(page)).toHaveText("Days");
    });

    test("a click on Stay stays current after a small scroll, and goes at the end to Compare", async ({
      page,
    }) => {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.goto(SHARED);
      await expect(current(page)).toHaveText("Lisbon");
      await page
        .getByRole("navigation", { name: "Sections of the trip" })
        .getByRole("link", { name: "Stay" })
        .click();
      await expect(current(page)).toHaveText("Stay");
      await nudge(page, 60);
      await expect(current(page)).toHaveText("Stay");
      await page.evaluate(() => {
        const canvas = document.querySelector('section[aria-label="Your trip"]') as HTMLElement;
        canvas.scrollTop = canvas.scrollHeight;
      });
      await expect(current(page)).toHaveText("Compare");
    });

    test("reading the place column marks the place", async ({ page }) => {
      await page.setViewportSize({ width: 1280, height: 720 });
      await page.goto(SHARED);
      await nudge(page, 500);
      await expect(current(page)).toHaveText("Lisbon");
    });
  });

  test("a failed map keeps the lists and the credit, and its message does not cover the credit", async ({
    page,
  }) => {
    // Registered after the fixture's route, so it answers first.
    await page.route(LIBERTY_STYLE_URL, (route) => route.abort());
    for (const width of [390, 768, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(SHARED);
      await expect(page.getByText("The map could not load.")).toBeVisible();
      const map = page.locator("[data-credit-at]");
      await expect(map.getByRole("link", { name: "OpenStreetMap" }).first()).toBeVisible();
      await expect(page.getByText("Castelo de São Jorge")).toBeVisible();
      const boxes = await page.evaluate(() => {
        const map = document.querySelector("[data-credit-at]") as HTMLElement;
        const box = (el: Element | null) => el?.getBoundingClientRect().toJSON();
        return {
          card: box(map.closest("[data-map-card]")),
          message: box(map.querySelector("[data-map-failure]")),
          credit: box(map.querySelector("[data-map-fallback] p:not([data-map-failure])")),
        };
      });
      const { card, message, credit } = boxes;
      const apart = message!.bottom <= credit!.top + 0.5 || credit!.bottom <= message!.top + 0.5;
      expect(apart, `message and credit overlap at ${width}`).toBe(true);
      for (const part of [message!, credit!]) {
        expect(part.top).toBeGreaterThanOrEqual(card!.top - 0.5);
        expect(part.bottom).toBeLessThanOrEqual(card!.bottom + 0.5);
        expect(part.left).toBeGreaterThanOrEqual(card!.left - 0.5);
        expect(part.right).toBeLessThanOrEqual(card!.right + 0.5);
      }
    }
  });

  test("the key facts are readable at 1440 and stack at 390", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(SHARED);
    const place = page.locator("#place");
    const stay = page.locator("#stay");
    const [a, b] = [await place.boundingBox(), await stay.boundingBox()];
    // Two columns from 1024 px: the stay sits to the right of the place.
    expect(b!.x).toBeGreaterThan(a!.x + a!.width - 1);
    await page.setViewportSize({ width: 390, height: 900 });
    const [c, d] = [await place.boundingBox(), await stay.boundingBox()];
    expect(d!.y).toBeGreaterThan(c!.y);
    expect(Math.abs(d!.x - c!.x)).toBeLessThan(1);
  });

  test("has no accessibility violations beside the page check", async ({ page }) => {
    await page.goto(SHARED);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(results.violations).toEqual([]);
  });
});
