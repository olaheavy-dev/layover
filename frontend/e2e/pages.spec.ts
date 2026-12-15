import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "./fixtures";

import { LONDON_BRIEF, newTrip } from "./chat";
import { mockExplore } from "./explore";

// Every page of the product, so each is checked for accessibility, CSP violations and errors in
// light, dark and mobile, and compared with its screenshot. Add each new page here (with real ids
// for dynamic routes), then make its screenshots with `make screenshots-frontend`.
const PAGES = [
  "/",
  "/trip/sample-lisbon",
  "/s/sample-lisbon",
  "/how-it-works",
  "/explore",
  "/explore/lisbon",
  "/privacy",
  "/trip/abc",
  "/dev/widgets",
];

// WCAG 2.2 A and AA, as axe tags them.
const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

declare global {
  interface Window {
    cspViolations: string[];
  }
}

test.beforeEach(async ({ page }) => {
  // Explore asks the backend from the browser: a recorded answer stands in (e2e/explore.ts).
  await mockExplore(page);
  // Injected by the browser's debugger, so the page's own policy doesn't block it.
  await page.addInitScript(() => {
    window.cspViolations = [];
    document.addEventListener("securitypolicyviolation", (event) => {
      window.cspViolations.push(`${event.violatedDirective} ${event.blockedURI}`);
    });
  });
});

function screenshotName(path: string) {
  return path === "/" ? "home" : path.slice(1).replaceAll("/", "-");
}

// The marks the map draws from the contract's own positions (G2d): MapLibre's layers are read back
// from the map (`data-mark-layers`), the markers are in the page, and all are hidden from assistive
// technology (the panel gives the same facts as text, and its own axe check is the test above).
test("the sample trip draws its arc and day routes", async ({ page }) => {
  await page.goto("/trip/sample-lisbon");
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  await expect(page.locator("[data-mark-layers]")).toHaveAttribute(
    "data-mark-layers",
    /layover-arcs-solid layover-arcs-faint layover-arcs-dashed layover-routes-line/,
  );
  // Source: schemas/samples/trip/sample-lisbon.json: Valencia and Valletta are the compared places
  // that are not chosen, and the map draws one day (Day 1, two positioned stops: the walk has none).
  await expect(page.locator("[data-mark='plane']")).toHaveCount(1);
  await expect(page.locator("[data-mark='compare']")).toHaveCount(2);
  await expect(page.locator("[data-mark='stop']")).toHaveCount(2);
  await expect(page.locator("[data-map-caption]")).toHaveText(
    "Arc is a symbol, not the flight path · Order of stops, not a walking route",
  );
  const shown = await page.locator("[data-mark]:not([aria-hidden='true'])").count();
  expect(shown).toBe(0);
});

for (const path of PAGES) {
  test(`${path} is accessible and runs within its CSP`, async ({ page }) => {
    // The gallery renders every widget state, so axe takes close to the 30 s limit even alone
    // (29.8 s) and passes it when the shared sandbox is busy (#180): triple its limit.
    test.slow(path === "/dev/widgets", "the gallery renders every widget state (#180)");
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));

    await page.goto(path);
    await page.waitForLoadState("networkidle");

    const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
    expect(violations.map(({ id, help, nodes }) => ({ id, help, nodes: nodes.length }))).toEqual(
      [],
    );
    expect(await page.evaluate(() => window.cspViolations)).toEqual([]);
    expect(errors).toEqual([]);
    await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
    // The development gallery is a very tall page of every widget state: one image of it would pass
    // the repository's 1 MB file limit, so it is shot one section at a time (below).
    if (path === "/dev/widgets") return;
    // Compared only in Playwright's Linux image (see playwright.config.ts).
    // The map's drawing differs between runs (tiles load at their own pace), so only its canvas is hidden
    // (screenshot.css); the card, the scrim and the credit stay in the picture.
    await expect(page).toHaveScreenshot(`${screenshotName(path)}.png`, {
      fullPage: true,
      stylePath: join(__dirname, "screenshot.css"),
    });
  });
}

// The gallery, one image for each kind of widget and one for the limit-reached notice, in light,
// dark and phone width (issue #54). Each image stays well under 1 MB.
test("/dev/widgets: each section matches its screenshot", async ({ page }) => {
  // One screenshot per widget kind: this took 33 s against the 30 s limit in two runs on a busy
  // sandbox (6 Dec 2026, #180), so its limit is tripled.
  test.slow(true, "one screenshot per widget kind (#180)");
  // Reduced motion freezes the loading placeholders' shimmer, so the images are the same each run (#324).
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/dev/widgets");
  await page.waitForLoadState("networkidle");
  const sections = page.locator('section[aria-labelledby^="kind-"]');
  const count = await sections.count();
  expect(count).toBeGreaterThan(10);
  for (let index = 0; index < count; index++) {
    const section = sections.nth(index);
    const kind = (await section.getAttribute("aria-labelledby"))!.replace("kind-", "");
    // In the agent sandbox's run of Playwright's Linux image, the web_results globe icon differed
    // by 2 pixels on 3 runs out of 3 (#269), while CI matched exactly: the machines rasterise it
    // slightly differently. A changed letter, a missing icon or a moved line changes far more
    // than 4 pixels, so this allowance hides no real change.
    await expect(section).toHaveScreenshot(`dev-widgets-${kind}.png`, { maxDiffPixels: 4 });
  }
});

// Every page fits the screen: the page never scrolls sideways, and no text or box inside the page
// is cut off or sticks out of its container, unless it is meant to scroll or to end in "...".
for (const path of PAGES) {
  test(`${path} fits the screen width`, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const { scroll, inner } = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      inner: window.innerWidth,
    }));
    expect(scroll).toBeLessThanOrEqual(inner);
    const wide = await page.evaluate(() =>
      [...document.querySelectorAll("main *:not(svg *)")]
        .filter((element) => {
          const style = getComputedStyle(element);
          const scrolls = style.overflowX === "auto" || style.overflowX === "scroll";
          return (
            element.clientWidth > 1 &&
            element.scrollWidth > element.clientWidth &&
            !scrolls &&
            style.textOverflow !== "ellipsis"
          );
        })
        .map(
          (element) =>
            `${element.tagName.toLowerCase()} (${element.scrollWidth} > ${element.clientWidth}): ${element.textContent?.slice(0, 60)}`,
        ),
    );
    expect(wide).toEqual([]);
  });
}

// Each page says what it is in its tab (WCAG 2.4.2), with Layover's name last, as the boards do.
const TITLES: Record<string, string> = {
  "/": "Where to next? A new trip · Layover",
  "/trip/sample-lisbon": "Lisbon, May · Layover",
  "/s/sample-lisbon": "Shared trip: Lisbon, May · Layover",
  "/how-it-works": "How Layover works · Layover",
  "/explore": "Explore · Layover",
  "/explore/lisbon": "Explore · Layover",
  "/privacy": "Privacy · Layover",
  "/trip/abc": "Link not found · Layover",
  "/dev/widgets": "Widget gallery · Layover",
};
for (const [path, title] of Object.entries(TITLES)) {
  test(`${path} is titled "${title}"`, async ({ page }) => {
    await page.goto(path);
    await expect(page).toHaveTitle(title);
  });
}

// The two typefaces are served from this repository. A family name that is not valid CSS makes the
// browser drop the @font-face rule without an error, so check that each face really loads.
test("the Source Serif 4 and Source Sans 3 fonts load", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  const loaded = async () =>
    page.evaluate(async () => {
      await document.fonts.ready;
      return [...document.fonts]
        .filter((face) => face.status === "loaded")
        .map((face) => face.family.replaceAll('"', ""));
    });
  await expect.poll(loaded).toEqual(expect.arrayContaining(["Source Serif 4", "Source Sans 3"]));
});

// A working trip's page has an ID made when the trip is, so it is checked here rather than in
// PAGES: made through the welcome page, then checked like every other page.
test("/trip/{id}, a working trip, is accessible, runs within its CSP and fits the screen", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await newTrip(page);
  await page.reload();
  await page.waitForLoadState("networkidle");
  const { violations } = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  expect(violations.map(({ id, help, nodes }) => ({ id, help, nodes: nodes.length }))).toEqual([]);
  expect(await page.evaluate(() => window.cspViolations)).toEqual([]);
  expect(errors).toEqual([]);
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  await expect(page).toHaveTitle("A new trip · Layover");
  const scroll = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(scroll).toBeLessThanOrEqual(await page.evaluate(() => window.innerWidth));
  await expect(page).toHaveScreenshot("trip-working.png", { fullPage: true });
});

test("the London choices card passes axe's target-size rule with two source links", async ({
  page,
}) => {
  // Two stacked source labels (OurAirports and Wikidata) once overlapped their 24 px targets.
  await newTrip(page, LONDON_BRIEF);
  const choices = page.getByRole("group", { name: "Which airport would you fly from?" });
  await expect(choices.getByRole("button")).toHaveCount(7);
  await choices.scrollIntoViewIfNeeded();
  const { violations } = await new AxeBuilder({ page })
    .withRules(["target-size"])
    .include("[data-widget]")
    .analyze();
  expect(
    violations.map(({ id, nodes }) => ({ id, nodes: nodes.map((n) => n.html.slice(0, 80)) })),
  ).toEqual([]);
});
