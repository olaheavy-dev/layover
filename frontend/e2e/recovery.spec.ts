import { expect, test } from "./fixtures";

// The recovery pages (Page 5 review v1): the link-not-found page (any unknown address, here the
// trip link /trip/abc) and the error page's specimen in the widget gallery. A 44 px target for every
// control, no sideways scroll, and the shared gutters. Tiles are answered by the fixture style.

const NOT_FOUND = "/trip/abc";
const GALLERY = "/dev/widgets#recovery";

// Source: docs/design/reviews/recovery/review.md, section 4: 16 px at 390, 24 px at 768, and at
// 1440 a 1200 px container with 32 px of padding, so the left edge is (1440 - 1200) / 2 + 32 = 152 px.
const WIDTHS = [
  { width: 390, edge: 16 },
  { width: 768, edge: 24 },
  { width: 1440, edge: 152 },
];

test.describe("recovery pages", () => {
  for (const { width, edge } of WIDTHS) {
    test(`fits at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(NOT_FOUND);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
        width,
      );
      const left = await page
        .getByRole("link", { name: "Layover, home" })
        .evaluate((el) => el.getBoundingClientRect().left);
      expect(Math.round(left)).toBe(edge);
    });
  }

  test("every control is at least 44 × 44 px", async ({ page }) => {
    for (const width of [390, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      for (const [path, scope] of [
        [NOT_FOUND, "body"],
        [GALLERY, "section#recovery"],
      ] as const) {
        await page.goto(path);
        await expect(page.locator(scope)).toBeVisible();
        const small = await page.evaluate((selector) => {
          const visible = (el: Element) => {
            const box = el.getBoundingClientRect();
            return box.width > 0 && box.height > 0 && getComputedStyle(el).visibility !== "hidden";
          };
          return [...document.querySelectorAll(`${selector} a[href], ${selector} button`)]
            .filter(visible)
            .map((el) => {
              const box = el.getBoundingClientRect();
              return {
                name: (el.textContent ?? "").trim().slice(0, 40),
                w: box.width,
                h: box.height,
              };
            })
            .filter(({ w, h }) => w < 43.5 || h < 43.5);
        }, scope);
        expect(small, `${path} at ${width}`).toEqual([]);
      }
    }
  });

  test("the picture has a fixed size, so nothing shifts when it loads", async ({ page }) => {
    await page.goto(NOT_FOUND);
    const art = page.getByRole("img", { name: /brass compass/ });
    await expect(art).toHaveAttribute("width", /^\d+$/);
    await expect(art).toHaveAttribute("height", /^\d+$/);
  });

  test("reduced motion turns off transitions", async ({ page }) => {
    const durations = () =>
      page.evaluate(() =>
        [...document.querySelectorAll("main a[href], header a[href]")]
          .map((el) => getComputedStyle(el).transitionDuration)
          .flatMap((value) => value.split(", "))
          .filter((value) => value !== "0s"),
      );
    await page.emulateMedia({ reducedMotion: "no-preference" });
    await page.goto(NOT_FOUND);
    expect((await durations()).length).toBeGreaterThan(0);
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect(await durations()).toEqual([]);
  });
});
