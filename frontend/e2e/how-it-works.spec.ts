import { expect, test } from "./fixtures";

// The "How Layover works" page (Page 4 review v7): a centred 1200 px container with 16, 24 and 32 px
// gutters, no sideways scroll, a 44 px target for every control, calm motion that stops under
// reduced motion, and a banner map whose failure leaves the ledger, the photo and OpenFreeMap's
// credit in place. Tiles are answered by the fixture style (e2e/fixtures.ts), never the real service.

const PAGE = "/how-it-works";

// Source: docs/design/reviews/how-it-works/review.md, section 4: 16 px at 390, 24 px at 768, and at
// 1440 a 1200 px container with 32 px of padding, so the left edge is (1440 - 1200) / 2 + 32 = 152 px.
const WIDTHS = [
  { width: 390, edge: 16 },
  { width: 768, edge: 24 },
  { width: 1440, edge: 152 },
];

test.describe("how it works", () => {
  for (const { width, edge } of WIDTHS) {
    test(`fits at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(PAGE);
      const h1 = page.getByRole("heading", { level: 1 });
      await expect(h1).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
        width,
      );
      const left = await h1.evaluate((el) => el.getBoundingClientRect().left);
      expect(Math.round(left)).toBe(edge);
    });
  }

  test("every control is at least 44 × 44 px", async ({ page }) => {
    for (const width of [390, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(PAGE);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      // Closed, then open: the drawer's links are only on the page once it is open.
      for (const open of [false, true]) {
        if (open) await page.locator("[data-sources-drawer] > summary").click();
        const small = await page.evaluate(() => {
          const visible = (el: Element) => {
            const box = el.getBoundingClientRect();
            return box.width > 0 && box.height > 0 && getComputedStyle(el).visibility !== "hidden";
          };
          return (
            [...document.querySelectorAll("a[href], button, summary")]
              // The map's own credit links are MapLibre's text, inside the map's credit box.
              .filter((el) => visible(el) && !el.closest(".maplibregl-ctrl"))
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
        expect(small, `at ${width}, drawer open: ${open}`).toEqual([]);
      }
    }
  });

  test("reduced motion turns off transitions", async ({ page }) => {
    const durations = () =>
      page.evaluate(() =>
        [...document.querySelectorAll("main a[href], main summary, summary svg, header a[href]")]
          .map((el) => getComputedStyle(el).transitionDuration)
          .flatMap((value) => value.split(", "))
          .filter((value) => value !== "0s"),
      );
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await page.goto(PAGE);
    expect((await durations()).length).toBeGreaterThan(0);
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect(await durations()).toEqual([]);
  });

  test("the map credit can be clicked where the ledger floats over the map", async ({ page }) => {
    // At 1280 px and wider the ledger floats over the lower part of the map: nothing on top of the
    // credit may catch its clicks (OpenFreeMap's terms require the credit; the review keeps it unobstructed).
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(PAGE);
    const credit = page.locator("[data-map-card]").getByRole("link", { name: "OpenFreeMap" });
    await expect(credit).toBeVisible();
    const onTop = await credit.evaluate((link) => {
      const box = link.getBoundingClientRect();
      const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
      return hit !== null && (hit === link || link.contains(hit));
    });
    expect(onTop).toBe(true);
  });

  test("keeps the ledger and the credit when the map style is refused", async ({ page }) => {
    await page.route("https://tiles.openfreemap.org/**", (route) => route.abort());
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(PAGE);
    const map = page.locator("[data-credit-at]");
    await expect(map.locator("[data-map-failure]")).toBeVisible();
    // OpenFreeMap's credit stays readable in the failed map's frame (rule: the credit is always visible).
    await expect(map.getByRole("link", { name: "OpenFreeMap" })).toBeVisible();
    await expect(map.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
    const ledger = page.getByRole("region", { name: "A sample fare and weather" });
    await expect(ledger).toBeVisible();
    await expect(ledger.getByText("Sample trip")).toBeVisible();
    await expect(page.getByRole("img", { name: /Red roofs of Alfama/ })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "A sample comparison of three places" }),
    ).toBeVisible();
  });
});
