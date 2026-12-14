import { expect, test } from "@playwright/test";

// Calls the real OpenFreeMap, so it is tagged @live: playwright.config.ts leaves it out of
// `make check` and CI. Run it by hand: PW_LIVE=1 pnpm --dir frontend exec playwright test map.live
// It uses Playwright's own `test`, not ./fixtures, so the style is not replaced.
test("@live the real Liberty style loads with the four layers hidden and its credit", async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, "one viewport is enough for the real style");
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const canvas = page.locator(".maplibregl-canvas");
  await expect(canvas).toBeVisible({ timeout: 30_000 });
  const credit = page.locator(".maplibregl-ctrl-attrib");
  await expect(credit).toContainText("OpenMapTiles");
  await expect(credit).toContainText("OpenStreetMap");
  // The page records the layers the map really hides, read back from it after it loads.
  await expect(page.locator("[data-hidden-layers]")).toHaveAttribute(
    "data-hidden-layers",
    "poi_r1 poi_r7 poi_r20 building-3d",
  );
});
