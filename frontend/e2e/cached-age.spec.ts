import { expect, test } from "./fixtures";

// A Cached label shows the word, and its age is in a tooltip (decision 0025, WCAG 1.4.13): a tap
// opens it, a second tap or Escape closes it, a keyboard user reaches it with Tab, and it never
// covers the source link of its own label. The shared sample trip's labels were all saved as Live
// and are read back as Cached, so every label on it is a Cached one.
test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });

const PAGE = "/s/sample-lisbon";
// A Cached word that has its own source link (a label with no link has nothing to cover).
const WORD = "span[aria-describedby]";
const WITH_LINK = `span:has(> span > span > ${WORD}):has(> a)`;

test.describe("Cached label tooltip", () => {
  test("a tap opens the age, a second tap closes it, and it never covers the source link", async ({
    page,
  }) => {
    await page.goto(PAGE);
    const label = page.locator(WITH_LINK).locator("visible=true").first();
    const word = label.locator(WORD);
    await expect(word).toHaveText("Cached");
    // Nothing is printed beside the word: no age in the visible text.
    await expect(label).not.toContainText("days old");
    const tooltip = label.getByRole("tooltip");
    await expect(tooltip).toBeHidden();

    await word.tap();
    await expect(tooltip).toBeVisible();
    await expect(tooltip).toHaveText(/(\d+ days? old|less than a day old).*as of 18 Nov 2026/);
    const tip = await tooltip.boundingBox();
    const link = await label.locator("a").boundingBox();
    expect(tip).not.toBeNull();
    expect(link).not.toBeNull();
    // The two boxes do not overlap: the tooltip is above the label, the link is on its line.
    const overlap =
      tip!.x < link!.x + link!.width &&
      link!.x < tip!.x + tip!.width &&
      tip!.y < link!.y + link!.height &&
      link!.y < tip!.y + tip!.height;
    expect(overlap, JSON.stringify({ tip, link })).toBe(false);
    // Inside the phone's width.
    expect(tip!.x).toBeGreaterThanOrEqual(0);
    expect(tip!.x + tip!.width).toBeLessThanOrEqual(390);

    await word.tap();
    await expect(tooltip).toBeHidden();
  });

  test("a Cached word at the right edge of a key-facts row keeps its tooltip inside the screen", async ({
    page,
  }) => {
    await page.goto(PAGE);
    // Key-facts rows right-align their labels, so the rightmost Cached word on the page is the one
    // whose tooltip would run past the edge if it always grew to the right.
    const words = await page.locator(WORD).locator("visible=true").all();
    let rightmost = words[0]!;
    let best = -1;
    for (const candidate of words) {
      const box = (await candidate.boundingBox())!;
      if (box.x > best) {
        best = box.x;
        rightmost = candidate;
      }
    }
    // Close to the right edge of the 390 px phone, so the test would catch a tooltip that spills.
    expect(best).toBeGreaterThan(390 / 2);
    await rightmost.scrollIntoViewIfNeeded();
    await rightmost.tap();
    const tooltip = page.getByRole("tooltip").locator("visible=true");
    await expect(tooltip).toBeVisible();
    const tip = (await tooltip.boundingBox())!;
    expect(tip.x, JSON.stringify(tip)).toBeGreaterThanOrEqual(8);
    expect(tip.x + tip.width, JSON.stringify(tip)).toBeLessThanOrEqual(390 - 8);
  });

  test("Escape closes it, and a keyboard user reaches it with Tab", async ({ page }) => {
    await page.goto(PAGE);
    let reached = false;
    for (let step = 0; step < 300 && !reached; step++) {
      await page.keyboard.press("Tab");
      reached = await page.evaluate(
        () =>
          document.activeElement?.matches("span[aria-describedby]") === true &&
          document.activeElement.textContent === "Cached",
      );
    }
    expect(reached).toBe(true);
    const word = page.locator(`${WORD}:focus`);
    const tooltip = page.locator(`#${await word.getAttribute("aria-describedby")}`);
    await expect(tooltip).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(tooltip).toBeHidden();
  });
});

// WCAG 1.4.13, hoverable: the pointer can travel from the word to the tooltip, across the gap
// between them, without the tooltip closing; it closes when the pointer leaves both.
test.describe("Cached label tooltip with a mouse", () => {
  test.use({ hasTouch: false, isMobile: false, viewport: { width: 1440, height: 900 } });

  test("stays open while the mouse moves from the word onto it, and closes when it leaves", async ({
    page,
  }) => {
    // The page's clock is held, so how long the real mouse takes on a busy machine cannot matter
    // (#440): only `runFor` lets the 300 ms close delay pass.
    await page.clock.install();
    await page.goto(PAGE);
    const label = page.locator(WITH_LINK).locator("visible=true").first();
    const word = label.locator(WORD);
    const tooltip = label.getByRole("tooltip");
    await word.scrollIntoViewIfNeeded();
    const from = (await word.boundingBox())!;
    const x = from.x + from.width / 2;
    await page.mouse.move(x, from.y + from.height / 2);
    await expect(tooltip).toBeVisible();
    await page.clock.pauseAt((await page.evaluate(() => Date.now())) + 1000);
    const to = (await tooltip.boundingBox())!;
    const gap = from.y - (to.y + to.height);
    expect(gap).toBeGreaterThan(0);
    // Into the gap, for less than the close delay.
    await page.mouse.move(x, from.y - gap / 2);
    await page.clock.runFor(200);
    await expect(tooltip).toBeVisible();
    // Onto the tooltip, for longer than it: reaching the tooltip stopped the close.
    await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2);
    await page.clock.runFor(600);
    await expect(tooltip).toBeVisible();
    // Away from both: it closes.
    await page.mouse.move(to.x + to.width / 2, Math.max(0, to.y - 150));
    await page.clock.runFor(400);
    await expect(tooltip).toBeHidden();
  });
});

// #422: a label near the top of what scrolls has no room for the age above it, where it would be
// cut off. The age then opens below the label, clear of its source link (decision 0025).
for (const [where, path] of [
  ["the shared trip's page", PAGE],
  ["the trip panel's sheet", "/trip/sample-lisbon"],
] as const) {
  for (const how of ["tap", "hover", "keyboard"] as const) {
    test.describe(`with no room above, on ${where}, by ${how}`, () => {
      if (how === "hover") test.use({ hasTouch: false, isMobile: false });

      test("the age opens below the label, whole, and never over its source link", async ({
        page,
      }) => {
        await page.goto(path);
        const label = page.locator(WITH_LINK).locator("visible=true").first();
        const word = label.locator(WORD);
        const tooltip = label.getByRole("tooltip");
        // The label to the very top of what scrolls it (the sheet, or else the page). The section
        // index that sticks there is unstuck for the test, so that nothing lies over the label, as
        // nothing does at the top of the chat. Returns where the top is on the screen.
        const toTheTop = () =>
          word.evaluate((el) => {
            const source = el.closest("[data-source-label]")!;
            let box = el.parentElement!;
            while (!/auto|scroll/.test(getComputedStyle(box).overflowY)) box = box.parentElement!;
            for (const nav of box.querySelectorAll("nav")) nav.style.position = "static";
            const target = box.getBoundingClientRect().top;
            box.scrollBy({ top: source.getBoundingClientRect().top - target, behavior: "instant" });
            return target;
          });
        let top = 0;
        if (how === "keyboard") {
          // Away from the word and back with Tab, which does not scroll to a word in view.
          await word.focus();
          await page.keyboard.press("Shift+Tab");
          top = await toTheTop();
          await page.keyboard.press("Tab");
          await expect(word).toBeFocused();
        } else {
          top = await toTheTop();
          if (how === "tap") await word.tap();
          else await word.hover();
        }
        await expect(tooltip).toBeVisible();
        const tip = (await tooltip.boundingBox())!;
        const link = (await label.locator("a").boundingBox())!;
        // The label is where it was put: at the top, not somewhere with room above.
        expect(Math.abs((await label.boundingBox())!.y - top)).toBeLessThanOrEqual(2);
        expect(tip.y, "below the word").toBeGreaterThan((await word.boundingBox())!.y);
        const overlap =
          tip.x < link.x + link.width &&
          link.x < tip.x + tip.width &&
          tip.y < link.y + link.height &&
          link.y < tip.y + tip.height;
        expect(overlap, JSON.stringify({ tip, link })).toBe(false);
        // Nothing cuts it off or lies over it: its corners are its own.
        const whole = await tooltip.evaluate((el) => {
          const r = el.getBoundingClientRect();
          return [
            [r.left + 4, r.top + 4],
            [r.right - 4, r.bottom - 4],
          ].every(([x, y]) => el.contains(document.elementFromPoint(x!, y!)));
        });
        expect(whole).toBe(true);
      });
    });
  }
}

// Scrolling with the age open moves its label: the age is placed again, not left where it was cut.
for (const [where, path] of [
  ["the shared trip's page", PAGE],
  ["the trip panel's sheet", "/trip/sample-lisbon"],
] as const) {
  test(`an open age moves below its label when a scroll takes the room above, on ${where}`, async ({
    page,
  }) => {
    await page.goto(path);
    const label = page.locator(WITH_LINK).locator("visible=true").first();
    const word = label.locator(WORD);
    const tooltip = label.getByRole("tooltip");
    // Puts the label this far under the top of what scrolls it, with the sticky index unstuck.
    const scrollTo = (under: number) =>
      word.evaluate((el, gap) => {
        const source = el.closest("[data-source-label]")!;
        let box = el.parentElement!;
        while (!/auto|scroll/.test(getComputedStyle(box).overflowY)) box = box.parentElement!;
        for (const nav of box.querySelectorAll("nav")) nav.style.position = "static";
        const by = source.getBoundingClientRect().top - box.getBoundingClientRect().top - gap;
        box.scrollBy({ top: by, behavior: "instant" });
      }, under);
    const above = async () =>
      (await tooltip.boundingBox())!.y < (await word.boundingBox())!.y ? "above" : "below";
    await scrollTo(100);
    await word.tap();
    await expect.poll(above).toBe("above");
    await scrollTo(0);
    await expect.poll(above).toBe("below");
    await scrollTo(100);
    await expect.poll(above).toBe("above");
  });
}
