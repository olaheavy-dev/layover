import { expect, test } from "./fixtures";

// Loading placeholders (Page 5 review v1, issue #324): a placeholder is exactly as tall as what
// replaces it, so nothing on the page moves when the content arrives (no layout shift), and the
// shimmer stands still when the visitor has asked for less motion. The specimens are the loading
// and the filled version of the same thing, side by side, in the widget gallery (#loading).

const GALLERY = "/dev/widgets#loading";

const SHAPES = [
  { shape: "fact row", loading: "fact-row-loading", filled: "fact-row-filled", inner: "li" },
  { shape: "compared-place card", loading: "card-loading", filled: "card-filled", inner: "li" },
  { shape: "trace row", loading: "trace-row-loading", filled: "trace-row-filled", inner: "div" },
] as const;

for (const width of [390, 1024]) {
  for (const { shape, loading, filled, inner } of SHAPES) {
    test(`${shape} keeps its height from loading to filled (${width})`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(GALLERY);
      const box = async (name: string) => {
        const target = page.locator(`[data-specimen="${name}"] ${inner}`).first();
        await expect(target).toBeVisible();
        return (await target.boundingBox())!;
      };
      const before = await box(loading);
      const after = await box(filled);
      expect(before.height).toBeGreaterThan(0);
      expect(before.height).toBe(after.height);
    });
  }
}

test("reduced motion shows no animation", async ({ page }) => {
  const names = () =>
    page.evaluate(() =>
      [
        ...document.querySelectorAll(
          '[data-specimen="fact-row-loading"] [aria-hidden="true"], [data-specimen="card-loading"] [aria-hidden="true"], [data-specimen="trace-row-loading"] [aria-hidden="true"]',
        ),
      ].map((el) => getComputedStyle(el).animationName),
    );
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto(GALLERY);
  const moving = await names();
  expect(moving.length).toBeGreaterThan(0);
  expect(moving).toContain("skeleton-shimmer");
  expect(moving).toContain("pending-pulse");
  await page.emulateMedia({ reducedMotion: "reduce" });
  const still = await names();
  expect(still.length).toBe(moving.length);
  expect(new Set(still)).toEqual(new Set(["none"]));
});
