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
