import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test } from "./fixtures";

// "Near me" in a real browser: the location is asked for only on a tap, only the town's name reaches
// the message box, and nothing carries the position. The positions are rows of the town list the
// button itself uses (frontend/src/lib/nearMe/towns.json), so they cannot drift from it.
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

const box = (page: import("@playwright/test").Page) => page.getByLabel("Message to Layover");
const chip = (page: import("@playwright/test").Page) =>
  page.getByRole("button", { name: "Near me" });

test.describe("Near me, with location allowed in Edinburgh", () => {
  test.use({
    permissions: ["geolocation"],
    geolocation: { latitude: EDINBURGH.latitude, longitude: EDINBURGH.longitude },
  });

  test("a tap puts the nearest town in the composer", async ({ page }) => {
    await page.goto("/");
    await chip(page).click();
    await expect(box(page)).toHaveValue("Edinburgh");
    await expect(page.getByRole("status").filter({ hasText: "Added Edinburgh" })).toBeVisible();
  });

  test("no request carries the position", async ({ page }) => {
    const seen: string[] = [];
    page.on("request", (request) => {
      seen.push(
        `${request.url()} ${request.postData() ?? ""} ${JSON.stringify(request.headers())}`,
      );
    });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    seen.length = 0; // only what the tap causes
    await chip(page).click();
    await expect(box(page)).toHaveValue("Edinburgh");
    await page.waitForLoadState("networkidle");
    // The latitude and the longitude, as the browser would write them, whole and cut to 2 places.
    const needles = [EDINBURGH.latitude, EDINBURGH.longitude].flatMap((n) => [
      String(n),
      String(Math.abs(n)),
      Math.abs(n).toFixed(2),
    ]);
    for (const request of seen) {
      for (const needle of needles) expect(request).not.toContain(needle);
    }
  });
});

test.describe("Near me, with location allowed in France", () => {
  test.use({
    permissions: ["geolocation"],
    geolocation: { latitude: CALAIS.latitude, longitude: CALAIS.longitude },
  });

  test("a position in France says it works only in the UK", async ({ page }) => {
    await page.goto("/");
    await chip(page).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Near me works only in the UK for now." }),
    ).toBeVisible();
    await expect(box(page)).toHaveValue("");
  });
});

test.describe("Near me, with no permission", () => {
  test("loading the page asks for no location", async ({ page }) => {
    await page.addInitScript(() => {
      const calls: string[] = [];
      Object.assign(window, { geolocationCalls: calls });
      const geolocation = navigator.geolocation;
      for (const method of ["getCurrentPosition", "watchPosition"] as const) {
        const original = geolocation[method].bind(geolocation);
        (geolocation as unknown as Record<string, unknown>)[method] = (...args: never[]) => {
          calls.push(method);
          return (original as (...a: never[]) => unknown)(...args);
        };
      }
    });
    await page.goto("/");
    await page.waitForLoadState("networkidle");
    const { calls, state } = await page.evaluate(async () => ({
      calls: (window as unknown as { geolocationCalls: string[] }).geolocationCalls,
      state: (await navigator.permissions.query({ name: "geolocation" })).state,
    }));
    expect(calls).toEqual([]);
    expect(state).toBe("prompt");
  });

  test("a denied location shows its line", async ({ page }) => {
    // A headless browser with no permission granted refuses without a prompt (error code 1).
    await page.goto("/");
    await chip(page).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Location is turned off for Layover." }),
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "How Near me works" })).toHaveAttribute(
      "href",
      "/privacy#near-me",
    );
    await expect(box(page)).toHaveValue("");
  });
});

// The city, not an urban or metropolitan area on the same point (those rows are left out of the list).
for (const [where, latitude, longitude, town] of [
  ["Trafalgar Square", 51.508, -0.128, "London"],
  ["Cardiff's own position", 51.4817, -3.1792, "Cardiff"],
  ["Belfast's own position", 54.5973, -5.9301, "Belfast"],
] as const) {
  test.describe(`Near me at ${where}`, () => {
    test.use({ permissions: ["geolocation"], geolocation: { latitude, longitude } });

    test(`gives ${town}`, async ({ page }) => {
      await page.goto("/");
      await chip(page).click();
      await expect(box(page)).toHaveValue(town);
    });
  });
}
