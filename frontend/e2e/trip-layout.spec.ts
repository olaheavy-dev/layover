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

  test("the map falls back when the style is refused", async ({ page }) => {
    // Registered after the fixture's route, so it answers first.
    await page.route(LIBERTY_STYLE_URL, (route) => route.abort());
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(TRIP);
    await expect(page.getByText("The map could not load.")).toBeVisible();
    // The credit stays, the places are still listed, and the panel still works.
    await expect(page.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
    await expect(page.getByRole("list", { name: "Places from your trip" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Your trip", exact: true })).toBeVisible();
  });

  test("the map draws with the pins of the sample trip", async ({ page, isMobile }) => {
    test.skip(isMobile, "checked at desktop width; the phone map is checked by the layout tests");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(TRIP);
    await expect(page.locator(".maplibregl-canvas")).toBeVisible();
    await expect(page.locator("[data-pin]")).toHaveCount(2);
    await expect(page.locator("[data-pin][aria-hidden='true']")).toHaveCount(2);
  });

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
      const small = await page.evaluate(() =>
        [...document.querySelectorAll("a, button, textarea")]
          .filter((element) => {
            const box = element.getBoundingClientRect();
            const style = getComputedStyle(element);
            return box.width > 0 && box.height > 0 && style.visibility !== "hidden";
          })
          .map((element) => {
            const box = element.getBoundingClientRect();
            return {
              what: `${element.tagName.toLowerCase()} ${element.textContent?.trim().slice(0, 30)}`,
              width: Math.round(box.width),
              height: Math.round(box.height),
            };
          })
          // Links inside running text (the index and the widgets' links) are not controls of the frame.
          .filter(({ width: w, height: h }) => w < 44 || h < 44),
      );
      // Only the frame's own controls are held to 44 px here: links inside the panel's cards are
      // checked with the widgets (pages.spec.ts, axe target size).
      expect(
        small.filter(
          ({ what }) =>
            /^(button|a) (Share trip|New trip|How it works|Hide trip|Open your|Chat|Trip|Plan|Explore|Send|Stop|Show)/.test(
              what,
            ) || what.startsWith("textarea"),
        ),
      ).toEqual([]);
    });
  }
});
