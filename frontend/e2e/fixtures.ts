import { test as base, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";

// The Playwright `test` and `expect` every spec imports, so no test reaches the real OpenFreeMap
// (live services stay out of the merge check, AGENTS.md). The Liberty style is answered with a
// small test style: Liberty's own background colour (#f8f4f0, from the style fetched on 13 Dec 2026)
// and an empty source that carries OpenFreeMap's credit text, so the credit is drawn without the
// network (register, 14 Dec 2026, "Page 1 PR 1, agent's calls"). Every other request to the map's host is aborted. A test of the real style is
// tagged @live and runs only with PW_LIVE=1 (map.live.spec.ts), and uses `base` from Playwright.
const STYLE_FIXTURE = readFileSync(path.join(__dirname, "fixtures", "map-style.json"), "utf8");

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
