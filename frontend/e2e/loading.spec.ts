import type { Page } from "@playwright/test";

import { expect, test } from "./fixtures";

// Loading placeholders (Page 5 review v1, issue #324): a placeholder is exactly as tall as what
// replaces it, so nothing on the page moves when the content arrives (no layout shift), and the
// shimmer stands still when the visitor has asked for less motion. The specimens are the loading
// and the filled version of the same thing, side by side, in the widget gallery (#loading).

const GALLERY = "/dev/widgets#loading";

const WIDTHS = [390, 1024];

// The rows of the trip panel that have a loading state of their own, each measured from the
// gallery's real sample data (the loading sample against the filled one).
const ROW_KINDS = [
  "cost_estimate",
  "money",
  "daylight",
  "sea_conditions",
  "advice_card",
  "climate_chart",
] as const;

// The widgets that load as a whole card (#393), each measured loading against filled.
const CARD_KINDS = [
  "cost_estimate",
  "fare_list",
  "climate_chart",
  "hotel_list",
  "transport_route",
  "itinerary_day",
  "web_results",
  "choices",
  "booking_approval",
  "public_holidays",
  "time_difference",
] as const;

// "Same height" for a card: within 1 px. The placeholder is built from invisible text in the same
// fonts and the same boxes as the filled card, so the two should match to the pixel; the 1 px
// allows for the browser rounding a line of text up or down to a whole pixel (a fractional line
// height such as 20.4 px) when the text is laid out, and nothing more. A card with no placeholder
// is about 114 px against 340 to 710 px filled, so it fails by a wide margin.
const CARD_TOLERANCE_PX = 1;
const CARD_WIDTHS = [390, 1440];

// The heights of every element matching `selector` inside a specimen, in order.
async function heights(page: Page, specimen: string, selector: string) {
  const targets = page.locator(`[data-specimen="${specimen}"] ${selector}`);
  await expect(targets.first()).toBeVisible();
  const boxes = await targets.evaluateAll((els) =>
    els.map((el) => el.getBoundingClientRect().height),
  );
  expect(boxes.length).toBeGreaterThan(0);
  return boxes;
}

// The placeholders drawn for the trip panel also hold at the narrowest and widest common phones:
// a text near the wrapping edge can be the same height at one width and not at the next (#369).
const PHONE_SPECIMENS = [
  "row-cost_estimate",
  "row-climate_chart",
  "row-money",
  "row-daylight",
  "row-sea_conditions",
  "card-public_holidays",
  "card-time_difference",
  "intro",
  "map-places",
];
for (const width of [360, 430]) {
  test(`the trip panel's placeholders keep their filled height (${width})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(GALLERY);
    await page.evaluate(() => document.fonts.ready);
    for (const name of PHONE_SPECIMENS) {
      const height = async (state: string) =>
        (await page.locator(`[data-specimen="${name}-${state}"]`).boundingBox())!.height;
      expect
        .soft(Math.abs((await height("loading")) - (await height("filled"))), name)
        .toBeLessThanOrEqual(CARD_TOLERANCE_PX);
    }
  });
}

for (const width of WIDTHS) {
  const open = async (page: Page) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(GALLERY);
  };

  for (const kind of ["fact-row", ...ROW_KINDS.map((k) => `row-${k}`)]) {
    test(`${kind} keeps its height from loading to filled (${width})`, async ({ page }) => {
      await open(page);
      const before = await heights(page, `${kind}-loading`, "li");
      const after = await heights(page, `${kind}-filled`, "li");
      expect(before).toEqual(after);
    });
  }

  // The trip panel's list of the map's places (#369).
  test(`map places keep their height from loading to filled (${width})`, async ({ page }) => {
    await open(page);
    const before = await heights(page, "map-places-loading", "> div");
    const after = await heights(page, "map-places-filled", "> div");
    expect(Math.abs(before[0]! - after[0]!)).toBeLessThanOrEqual(CARD_TOLERANCE_PX);
  });

  // The introduction's length varies: the placeholder holds the usual one (#369).
  test(`the place introduction keeps its height at the usual length (${width})`, async ({
    page,
  }) => {
    await open(page);
    const before = await heights(page, "intro-loading", "> div");
    const after = await heights(page, "intro-filled", "> div");
    expect(Math.abs(before[0]! - after[0]!)).toBeLessThanOrEqual(CARD_TOLERANCE_PX);
  });

  test(`compared-place card keeps its height from loading to filled (${width})`, async ({
    page,
  }) => {
    await open(page);
    const before = await heights(page, "card-loading", "li:has(h4)");
    const after = await heights(page, "card-filled", "li:has(h4)");
    // The places in a row stretch to the tallest, so the partial card (missing costs) has the
    // height of the others, and all of them keep it when they fill.
    expect(new Set(after).size).toBe(1);
    expect(before).toEqual(after);
    // The whole card (title, cards and sources) keeps its height too.
    const whole = async (name: string) => heights(page, name, "section[data-widget]");
    expect(await whole("card-loading")).toEqual(await whole("card-filled"));
  });

  test(`trace row keeps its height from loading to filled (${width})`, async ({ page }) => {
    await open(page);
    expect(await heights(page, "trace-row-loading", "div:not([aria-hidden])")).toEqual(
      await heights(page, "trace-row-filled", "div:not([aria-hidden])"),
    );
  });
}

for (const width of CARD_WIDTHS) {
  test(`each widget keeps its filled height while loading (${width})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(GALLERY);
    const gaps: string[] = [];
    for (const kind of CARD_KINDS) {
      const [before = 0] = await heights(page, `card-${kind}-loading`, "section[data-widget]");
      const [after = 0] = await heights(page, `card-${kind}-filled`, "section[data-widget]");
      if (Math.abs(before - after) > CARD_TOLERANCE_PX) {
        gaps.push(`${kind}: loading ${before} px, filled ${after} px`);
      }
    }
    // Every widget is checked, then all the gaps are listed at once.
    expect(gaps).toEqual([]);
  });
}

// #416: a source with no months for the place fills the row with "Unavailable" in the room the
// loading row held.
for (const width of [360, 390, 430, 1024]) {
  test(`a weather row with no months keeps its loading height (${width})`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(GALLERY);
    await page.evaluate(() => document.fonts.ready);
    const [before = 0] = await heights(page, "row-climate_chart-loading", "li");
    const [after = 0] = await heights(page, "row-climate_chart-no-months", "li");
    expect(Math.abs(before - after)).toBeLessThanOrEqual(CARD_TOLERANCE_PX);
    // The room kept for a longer label and sentence is left under the reason, never between the
    // heading and it.
    const row = page.locator('[data-specimen="row-climate_chart-no-months"] li');
    const heading = (await row.getByRole("heading").boundingBox())!;
    const reason = (await row
      .getByText("Not enough years of weather data for this place")
      .boundingBox())!;
    expect(heading.height).toBeLessThanOrEqual(28);
    expect(reason.y - (heading.y + heading.height)).toBeLessThanOrEqual(4);
  });
}

test("reduced motion shows no animation", async ({ page }) => {
  const names = () =>
    page.evaluate(() =>
      [
        ...document.querySelectorAll(
          '[data-specimen="fact-row-loading"] [aria-hidden="true"], [data-specimen^="card-"][data-specimen$="-loading"] [aria-hidden="true"], [data-specimen="trace-row-loading"] [aria-hidden="true"]',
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
