import { NOT_TRAVEL } from "./chat";
import { expect, test } from "./fixtures";

// The welcome page (Page 1 review v2): layout, targets, the map and its credit, motion. The
// accessibility, CSP and screenshot checks are in pages.spec.ts; the journeys in journeys.spec.ts.

const WIDTHS = [
  { width: 1440, height: 900, gutter: 28 },
  { width: 768, height: 1024, gutter: 24 },
  { width: 390, height: 844, gutter: 16 },
];

test.describe("the welcome page", () => {
  for (const { width, height, gutter } of WIDTHS) {
    test(`fits at ${width} with a ${gutter} px gutter`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      await page.waitForLoadState("networkidle");
      const { scroll, inner } = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        inner: window.innerWidth,
      }));
      expect(scroll).toBeLessThanOrEqual(inner);
      const padding = await page
        .locator("[data-studio]")
        .evaluate((element) => getComputedStyle(element).paddingInlineStart);
      expect(padding).toBe(`${gutter}px`);
    });

    test(`every link and button is at least 44 × 44 px at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      await page.waitForLoadState("networkidle");
      // Includes MapLibre's own credit links.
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
          .filter(({ width: w, height: h }) => w < 44 || h < 44),
      );
      expect(small).toEqual([]);
    });
  }

  test("shows no Chat or Trip tab on the welcome page", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("tab")).toHaveCount(0);
    await expect(page.getByRole("tablist")).toHaveCount(0);
  });

  test("the map draws and its credit is visible and uncovered", async ({ page }) => {
    await page.goto("/");
    const canvas = page.locator(".maplibregl-canvas");
    await expect(canvas).toBeVisible();
    const size = await canvas.boundingBox();
    expect(size?.width).toBeGreaterThan(0);
    expect(size?.height).toBeGreaterThan(0);
    const credit = page.locator(".maplibregl-ctrl-attrib");
    await expect(credit).toBeVisible();
    // On a phone the map is below the prompts: scroll to it first.
    await credit.scrollIntoViewIfNeeded();
    await expect(credit).toContainText("OpenMapTiles");
    await expect(credit).toContainText("OpenStreetMap");
    // Not covered: the element on top at the credit's centre is the credit (or inside it), and the
    // box is on screen.
    const covered = await credit.evaluate((element) => {
      const box = element.getBoundingClientRect();
      const onScreen =
        box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight;
      const top = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
      return { onScreen, inside: top !== null && element.contains(top) };
    });
    expect(covered).toEqual({ onScreen: true, inside: true });
  });

  test("the credit shows in full and nothing covers it, with the map card on screen", async ({
    page,
    isMobile,
  }) => {
    test.skip(isMobile, "the wide layout has the card over the map's bottom edge");
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.goto("/");
    const card = page.getByText("Your trip builds on the map");
    await expect(card).toBeVisible();
    const credit = page.locator(".maplibregl-ctrl-attrib");
    await expect(credit).toBeVisible();
    const [cardBox, creditBox] = await Promise.all([
      page.locator("[data-map-card]").boundingBox(),
      credit.boundingBox(),
    ]);
    expect(cardBox).not.toBeNull();
    expect(creditBox).not.toBeNull();
    const overlap =
      cardBox!.x < creditBox!.x + creditBox!.width &&
      cardBox!.x + cardBox!.width > creditBox!.x &&
      cardBox!.y < creditBox!.y + creditBox!.height &&
      cardBox!.y + cardBox!.height > creditBox!.y;
    expect(overlap).toBe(false);
    // And at each corner of the credit, the element on top belongs to the credit.
    const corners = await credit.evaluate((element) => {
      const box = element.getBoundingClientRect();
      // The credit is a pill, so the points sit inside its rounded ends.
      const insetX = 16;
      const insetY = 4;
      return [
        [box.left + insetX, box.top + insetY],
        [box.right - insetX, box.top + insetY],
        [box.left + insetX, box.bottom - insetY],
        [box.right - insetX, box.bottom - insetY],
      ].map(([x, y]) => {
        const top = document.elementFromPoint(x!, y!);
        return top !== null && element.contains(top);
      });
    });
    expect(corners).toEqual([true, true, true, true]);
  });

  test("a map that fails to load shows its message on top of the fallback", async ({ page }) => {
    // Registered after the fixture's own route, so it answers first: the style cannot be fetched.
    await page.route("https://tiles.openfreemap.org/styles/liberty", (route) => route.abort());
    await page.goto("/");
    const message = page.getByText("The map could not load.");
    await expect(message).toBeVisible();
    await message.scrollIntoViewIfNeeded();
    const onTop = await message.evaluate((element) => {
      const box = element.getBoundingClientRect();
      const top = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
      return top !== null && element.contains(top);
    });
    expect(onTop).toBe(true);
    // The credit is still readable too.
    await expect(page.getByRole("link", { name: "OpenStreetMap" })).toBeVisible();
  });

  test("reduced motion turns off every transition and the card's rise", async ({
    page,
    isMobile,
  }) => {
    test.skip(isMobile, "the animated card is on the wide layout");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    const box = page.getByLabel("Message to Layover");
    const durations = await box.evaluate((element) => {
      const form = element.closest("form")!;
      return getComputedStyle(form).transitionDuration;
    });
    expect(durations).toBe("0s");
    const animation = await page
      .getByText("Your trip builds on the map")
      .evaluate((element) => getComputedStyle(element.parentElement!).animationName);
    expect(animation).toBe("none");
  });

  for (const { width, height } of WIDTHS) {
    test(`a declined message keeps the composer on screen at ${width}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      await page.getByLabel("Message to Layover").fill(NOT_TRAVEL);
      await page.getByRole("button", { name: "Send" }).click();
      await expect(page.getByText(/I can't help with that\./)).toBeVisible();
      const composer = page.getByLabel("Message to Layover");
      await expect(composer).toBeEnabled();
      const box = await composer.boundingBox();
      expect(box).not.toBeNull();
      expect(box!.y).toBeGreaterThanOrEqual(0);
      expect(box!.y + box!.height).toBeLessThanOrEqual(height);
      // It does not overlap the map frame.
      const map = page.getByRole("region", { name: "Trip map" });
      if (await map.isVisible()) {
        const mapBox = await map.boundingBox();
        const overlaps =
          box!.x < mapBox!.x + mapBox!.width &&
          box!.x + box!.width > mapBox!.x &&
          box!.y < mapBox!.y + mapBox!.height &&
          box!.y + box!.height > mapBox!.y;
        expect(overlaps).toBe(false);
      }
    });
  }
});
