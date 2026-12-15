import { readFileSync } from "node:fs";
import path from "node:path";

import { LIBERTY_STYLE_URL, expect, test } from "./fixtures";
import { mockExplore } from "./explore";

// Explore in a real browser. The answer is the recorded Lisbon sample (e2e/explore.ts). The two
// positions are rows of the town list Near me itself uses, so they cannot drift from it.
const FILE = JSON.parse(
  readFileSync(path.join(__dirname, "..", "src", "lib", "nearMe", "towns.json"), "utf8"),
) as { towns: [string, number, number, number][] };
const row = (name: string) => {
  const found = FILE.towns.find((town) => town[0] === name);
  if (!found) throw new Error(`${name} is not in towns.json`);
  return { name: found[0], latitude: found[1], longitude: found[2] };
};
const EDINBURGH = row("Edinburgh");
const CALAIS = row("Calais");

test.describe("Near me on Explore, in Edinburgh", () => {
  test.use({
    permissions: ["geolocation"],
    geolocation: { latitude: EDINBURGH.latitude, longitude: EDINBURGH.longitude },
  });

  test("Near me on Explore sends no position", async ({ page }) => {
    await mockExplore(page);
    const seen: string[] = [];
    page.on("request", (request) => {
      seen.push(
        `${request.url()} ${request.postData() ?? ""} ${JSON.stringify(request.headers())}`,
      );
    });
    await page.goto("/explore");
    await page.waitForLoadState("networkidle");
    seen.length = 0; // only what the tap causes
    await page.getByRole("button", { name: "Near me" }).click();
    await expect(page.getByRole("combobox")).toHaveValue("Edinburgh");
    await page.waitForLoadState("networkidle");
    // The latitude and the longitude, as the browser would write them, whole and cut to 2 places.
    for (const value of [EDINBURGH.latitude, EDINBURGH.longitude]) {
      const whole = String(value);
      const cut = value.toFixed(2);
      for (const request of seen) {
        expect(request).not.toContain(whole);
        expect(request).not.toContain(cut);
      }
    }
    expect(page.url()).not.toMatch(/55\.9|-3\.1/);
  });
});

test.describe("Near me on Explore, in France", () => {
  test.use({
    permissions: ["geolocation"],
    geolocation: { latitude: CALAIS.latitude, longitude: CALAIS.longitude },
  });

  test("a position in France says UK only", async ({ page }) => {
    await mockExplore(page);
    await page.goto("/explore");
    await page.getByRole("button", { name: "Near me" }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "works only in the UK" }),
    ).toBeVisible();
    await expect(page.getByRole("combobox")).toHaveValue("");
  });
});

test("selecting a card marks its pin", async ({ page }) => {
  await mockExplore(page);
  await page.goto("/explore/lisbon");
  await page.getByRole("button", { name: /Sample Castle/ }).click();
  const pin = page.locator('[data-pin="sight"][data-selected="true"]');
  await expect(pin).toHaveCount(1);
  // The ring never stands alone: the card's name is bold and it is the current one.
  await expect(page.locator('li[aria-current="true"]')).toContainText("Sample Castle");
  await expect(page.getByRole("region", { name: "Selected: Sample Castle" })).toBeVisible();
});

test("a failed section shows its banner and keeps the others", async ({ page }) => {
  await mockExplore(page, { dining: "error" });
  await page.goto("/explore/lisbon");
  await expect(page.getByRole("region", { name: "Dining" }).getByRole("alert")).toContainText(
    "Dining unavailable right now",
  );
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeVisible();
});

test("the map falls back when the style is refused", async ({ page }) => {
  await mockExplore(page);
  // Registered after the shared fixture's route, so it answers first.
  await page.route(LIBERTY_STYLE_URL, (route) => route.abort());
  await page.goto("/explore/lisbon");
  await expect(page.locator("[data-map-failure]")).toBeVisible();
  // The list and the credit stay.
  await expect(page.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeVisible();
  await expect(page.getByRole("link", { name: "OpenStreetMap" }).first()).toBeVisible();
});

test("a failed map does not make the full sheet shrink", async ({ page }) => {
  await mockExplore(page);
  await page.route(LIBERTY_STYLE_URL, (route) => route.abort());
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/explore/lisbon");
  await expect(page.locator("[data-map-failure]")).toBeVisible();
  await page.getByRole("button", { name: "Show more" }).click(); // half to full
  const sheet = page.locator("[data-sheet]:not([data-sheet-frame])");
  await expect(sheet).toHaveAttribute("data-sheet", "full");
  await page.waitForTimeout(600); // the move takes 250 ms
  // The sheet's height on each of 20 animation frames: a feedback loop would keep it changing.
  const heights = await page.evaluate(async () => {
    const el = document.querySelector("[data-sheet]:not([data-sheet-frame])") as HTMLElement;
    const out: number[] = [];
    for (let i = 0; i < 20; i++) {
      await new Promise((resolve) => requestAnimationFrame(resolve));
      out.push(Math.round(el.getBoundingClientRect().height));
    }
    return out;
  });
  expect(new Set(heights).size).toBe(1);
  expect(heights[0]).toBeGreaterThan(300);
  // The failure message and the credit both stay whole above the sheet, and the list still works.
  const message = await page.locator("[data-map-failure]").boundingBox();
  const sheetBox = await sheet.boundingBox();
  expect(message!.y + message!.height).toBeLessThanOrEqual(sheetBox!.y + 1);
  await expect(page.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeVisible();
  await page.getByRole("button", { name: /Sample Castle/ }).click();
});

test("the sheet keeps the credit visible at 390 px", async ({ page }) => {
  await mockExplore(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/explore/lisbon");
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  await page.getByRole("button", { name: "Show more" }).click(); // half to full
  await expect(page.locator("[data-sheet]:not([data-sheet-frame])")).toHaveAttribute(
    "data-sheet",
    "full",
  );
  // The sheet moves over 250 ms: wait until it has stopped.
  await page.waitForTimeout(600);
  const credit = page.locator(".maplibregl-ctrl-attrib");
  await expect(credit).toBeVisible();
  const creditBox = await credit.boundingBox();
  const sheetBox = await page.locator("[data-sheet]:not([data-sheet-frame])").boundingBox();
  expect(creditBox).not.toBeNull();
  expect(sheetBox).not.toBeNull();
  expect(creditBox!.y + creditBox!.height).toBeLessThanOrEqual(sheetBox!.y + 1);
  expect(creditBox!.y).toBeGreaterThanOrEqual(0);
  // The zoom buttons never cover the credit: at full height they are left out, and any that are
  // shown sit apart from it.
  await expect(page.getByRole("button", { name: "Zoom in" })).toHaveCount(0);
  for (const name of ["Zoom in", "Zoom out"]) {
    for (const box of await Promise.all(
      (await page.getByRole("button", { name }).all()).map((button) => button.boundingBox()),
    )) {
      const apart =
        box!.x + box!.width <= creditBox!.x ||
        creditBox!.x + creditBox!.width <= box!.x ||
        box!.y + box!.height <= creditBox!.y ||
        creditBox!.y + creditBox!.height <= box!.y;
      expect(apart).toBe(true);
    }
  }
  // Back at half height they return.
  await page.getByRole("button", { name: "Show less" }).click();
  await expect(page.getByRole("button", { name: "Zoom in" })).toBeVisible();
});

test("the source labels share a row and stay 44 px targets", async ({ page }) => {
  await mockExplore(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/explore/lisbon");
  const card = page.locator("[data-item-id^='sight']").first();
  await expect(card).toBeVisible();
  const links = card.getByRole("link", { name: /^(OpenStreetMap|Wikivoyage)$/ });
  await expect(links).toHaveCount(2); // Wikivoyage once, though the section and the summary name it
  const boxes = await Promise.all((await links.all()).map((link) => link.boundingBox()));
  for (const box of boxes) expect(box!.height).toBeGreaterThanOrEqual(44);
  expect(Math.abs(boxes[0]!.y - boxes[1]!.y)).toBeLessThan(4); // one row
});

test("the cards sit in two columns from 640 px to the rail, and one in the rail", async ({
  page,
}) => {
  await mockExplore(page);
  await page.setViewportSize({ width: 768, height: 1024 });
  await page.goto("/explore/lisbon");
  await page.getByRole("button", { name: "Show more" }).click();
  const heading = page.getByRole("heading", { level: 2, name: "Sights" });
  await expect(heading).toBeVisible();
  const columns = async () => {
    const xs = await page
      .locator("[data-item-id^='sight']")
      .evaluateAll((items) => items.map((item) => Math.round(item.getBoundingClientRect().x)));
    return new Set(xs).size;
  };
  await page.waitForTimeout(600);
  expect(await columns()).toBe(2);
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect.poll(columns).toBe(1);
});

for (const width of [390, 768, 1440]) {
  test(`fits at ${width}`, async ({ page }) => {
    await mockExplore(page);
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/explore/lisbon");
    await expect(page.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeVisible();
    const { scroll, inner } = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      inner: window.innerWidth,
    }));
    expect(scroll).toBeLessThanOrEqual(inner);
    // The page itself never scrolls up and down: the list scrolls inside the rail or the sheet.
    const tall = await page.evaluate(() => ({
      scroll: document.documentElement.scrollHeight,
      inner: window.innerHeight,
    }));
    expect(tall.scroll).toBeLessThanOrEqual(tall.inner);
    // The layout switches at 1280 px: the rail is a column from there, a sheet below it.
    const sheet = await page.locator("[data-sheet]:not([data-sheet-frame])").boundingBox();
    expect(sheet).not.toBeNull();
    if (width >= 1280) expect(sheet!.width).toBeLessThan(width / 2);
    else expect(sheet!.width).toBe(width);
  });
}

test("every control is at least 44 × 44 px", async ({ page }) => {
  await mockExplore(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/explore/lisbon");
  await expect(page.getByRole("heading", { level: 3, name: "Sample Castle" })).toBeVisible();
  // Links inside a sentence are exempt (WCAG 2.5.8); every other button, link and field is measured.
  const small = await page.evaluate(() =>
    [
      ...document.querySelectorAll<HTMLElement>(
        "main button, main input, main a, header a, footer a",
      ),
    ]
      .filter((element) => !element.closest("p"))
      .map((element) => ({ element, box: element.getBoundingClientRect() }))
      .filter(({ box }) => box.width > 0 && box.height > 0 && (box.width < 44 || box.height < 44))
      .map(
        ({ element, box }) =>
          `${element.tagName.toLowerCase()} "${(element.textContent || element.getAttribute("aria-label") || "").slice(0, 30)}" ${Math.round(box.width)}x${Math.round(box.height)}`,
      ),
  );
  expect(small).toEqual([]);
});
