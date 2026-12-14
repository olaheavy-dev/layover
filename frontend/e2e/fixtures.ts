import { test as base, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// The Playwright `test` and `expect` every spec imports, so no test reaches the real OpenFreeMap
// (live services stay out of the merge check, AGENTS.md). The Liberty style is answered with a
// style that has only Liberty's own background colour (#f8f4f0, from the style fetched on
// 13 Dec 2026); every other request to the map's host is aborted. A test of the real style is
// tagged @live and runs only with PW_LIVE=1 (map.live.spec.ts), and uses `base` from Playwright.
const STYLE_FIXTURE = readFileSync(
  fileURLToPath(new URL("./fixtures/map-style.json", import.meta.url)),
  "utf8",
);

export const LIBERTY_STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";

export const test = base.extend<{ openFreeMap: void }>({
  openFreeMap: [
    async ({ page }, use) => {
      await page.route("https://tiles.openfreemap.org/**", async (route) => {
        if (route.request().url() === LIBERTY_STYLE_URL) {
          await route.fulfill({
            status: 200,
            contentType: "application/json",
            headers: { "access-control-allow-origin": "*" },
            body: STYLE_FIXTURE,
          });
        } else {
          await route.abort();
        }
      });
      await use();
    },
    { auto: true },
  ],
});

export { expect };
