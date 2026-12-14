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
  // Any CSP violation (a blocked tile, image, worker or sprite) fails the test, as in pages.spec.ts.
  const violations: string[] = [];
  const consoleErrors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error" && /Content Security Policy/i.test(message.text())) {
      consoleErrors.push(message.text());
    }
  });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (event) => {
      (window as unknown as { cspViolations: string[] }).cspViolations ??= [];
      (window as unknown as { cspViolations: string[] }).cspViolations.push(
        `${event.violatedDirective} ${event.blockedURI}`,
      );
    });
  });
  // Which kinds of resource the map really loads from OpenFreeMap (to check the CSP's img-src).
  const kinds = new Set<string>();
  page.on("response", (response) => {
    if (response.url().startsWith("https://tiles.openfreemap.org/")) {
      kinds.add(response.request().resourceType());
    }
  });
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
  await page.waitForLoadState("networkidle");
  violations.push(
    ...((await page.evaluate(
      () => (window as unknown as { cspViolations?: string[] }).cspViolations,
    )) ?? []),
  );
  expect(violations).toEqual([]);
  expect(consoleErrors).toEqual([]);
  console.log(`OpenFreeMap resource types: ${[...kinds].sort().join(", ")}`);
});
