import { readFileSync } from "node:fs";
import path from "node:path";

import type { Page } from "@playwright/test";

// A recorded answer for Explore: the backend's own Lisbon sample (schemas/samples/explore/lisbon.json,
// every name in it made up), served in place of the backend so no test reaches Overpass, the FSA or
// Wikivoyage (live services stay out of the merge check). The page asks for it from the browser, so
// Playwright's route mocking sees the request. The place search answers with no places.
const LISBON = readFileSync(
  path.join(__dirname, "..", "..", "schemas", "samples", "explore", "lisbon.json"),
  "utf8",
);

export async function mockExplore(
  page: Page,
  options: { dining?: "error" } = {},
): Promise<{ explore: string[]; places: string[] }> {
  const seen = { explore: [] as string[], places: [] as string[] };
  await page.route("**/api/v1/explore/**", async (route) => {
    const url = new URL(route.request().url());
    seen.explore.push(url.pathname + url.search);
    if (!url.pathname.endsWith("/lisbon")) {
      await route.fulfill({ status: 404, contentType: "application/problem+json", body: "{}" });
      return;
    }
    const body = JSON.parse(LISBON);
    if (options.dining === "error") {
      body.dining = {
        ...body.dining,
        state: "error",
        venues: [],
        sources: [{ status: "unavailable", source: "OpenStreetMap", date_kind: "released" }],
      };
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(body),
    });
  });
  await page.route("**/api/v1/places**", async (route) => {
    seen.places.push(new URL(route.request().url()).search);
    await route.fulfill({ status: 200, contentType: "application/json", body: "[]" });
  });
  return seen;
}
