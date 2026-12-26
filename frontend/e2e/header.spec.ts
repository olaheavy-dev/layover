import { expect, test } from "./fixtures";

import { mockExplore } from "./explore";

// The shared header (batch I, wave 1, PR 1: #388 and #389).
test.beforeEach(async ({ page }) => {
  await mockExplore(page);
});

// Pages whose SiteHeader draws the Plan | Explore switcher. The rest of the product's pages have no
// switcher at any width: the shared trip drops it (`nav={false}`), the trip workspace shows its
// studio header only from 1280 px, and the widget gallery has no header.
const WITH_SWITCHER = [
  "/",
  "/how-it-works",
  "/explore",
  "/explore/lisbon",
  "/privacy",
  "/trip/abc",
];
const WITHOUT_SWITCHER = ["/s/sample-lisbon", "/dev/widgets"];
// The trip page shows its studio header, switcher included, only from 1280 px.
const TRIP = "/trip/sample-lisbon";

// WCAG 1.4.11: a focus indicator needs 3:1 against what it sits on.
type Rgb = [number, number, number];
function luminance([r, g, b]: Rgb) {
  const channel = (value: number) => {
    const s = value / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}
function ratio(a: Rgb, b: Rgb) {
  const [x, y] = [luminance(a), luminance(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

test("the Plan a trip pill's focus outline is visible in both themes", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "the light and dark projects cover both themes");
  await page.goto("/how-it-works");
  await page.waitForLoadState("networkidle");
  const pill = page.getByRole("link", { name: "Plan a trip", exact: true });
  await page.keyboard.press("Tab");
  // Tab until the pill has focus (the logo, the switcher and the pill come first).
  for (let i = 0; i < 8 && !(await pill.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press("Tab");
  }
  await expect(pill).toBeFocused();
  const seen = await pill.evaluate((el) => {
    // Resolve a CSS colour to rgb numbers through a canvas-free probe.
    const rgb = (value: string) => {
      const probe = document.createElement("i");
      probe.style.color = value;
      document.body.append(probe);
      const resolved = getComputedStyle(probe).color;
      probe.remove();
      const [r, g, b] = resolved.match(/[\d.]+/g)!.map(Number);
      return [r, g, b] as [number, number, number];
    };
    const style = getComputedStyle(el);
    return {
      outlineColor: rgb(style.outlineColor),
      outlineOffset: style.outlineOffset,
      outlineWidth: style.outlineWidth,
      token: rgb(
        getComputedStyle(document.documentElement).getPropertyValue("--color-border-focus"),
      ),
      page: rgb(getComputedStyle(document.body).backgroundColor),
    };
  });
  // Source: src/styles/tokens.css, --color-border-focus (#141416 light, #F5F5F7 dark).
  expect(seen.outlineColor).toEqual(seen.token);
  expect(seen.outlineOffset).toBe("2px");
  expect(seen.outlineWidth).toBe("2px");
  expect(ratio(seen.outlineColor, seen.page)).toBeGreaterThanOrEqual(3);
});

test("the Plan | Explore switcher is hidden below 640 px on every page", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "this test sets its own widths");
  // It loads 17 pages in turn, which has taken up to 23 s of the 30 s limit.
  test.slow();
  for (const path of [...WITH_SWITCHER, ...WITHOUT_SWITCHER]) {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("navigation", { name: "Main" }), `${path} at 390`).toBeHidden();
  }
  for (const width of [390, 640]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto(TRIP);
    await page.waitForLoadState("networkidle");
    await expect(
      page.getByRole("navigation", { name: "Main" }),
      `${TRIP} at ${width}`,
    ).toBeHidden();
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(TRIP);
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("navigation", { name: "Main" }), `${TRIP} at 1280`).toBeVisible();
  for (const path of WITH_SWITCHER) {
    await page.setViewportSize({ width: 640, height: 844 });
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("navigation", { name: "Main" }), `${path} at 640`).toBeVisible();
  }
});

// With the switcher hidden, a phone visitor still reaches Explore from the page.
for (const path of ["/", "/privacy", "/how-it-works"]) {
  test(`${path} links to Explore on a phone`, async ({ page, isMobile }) => {
    test.skip(!isMobile, "a phone's width");
    await page.goto(path);
    await page.getByRole("link", { name: "Explore places" }).first().click();
    await expect(page).toHaveURL(/\/explore$/);
  });
}
