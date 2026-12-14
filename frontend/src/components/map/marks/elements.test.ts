import { describe, expect, it } from "vitest";

import { MARK_INK } from "../mapConfig";
import { comparePinElement, planeElement, stopPinElement } from "./elements";

describe("the marks' elements", () => {
  it("compared places get round pins, hidden from assistive technology", () => {
    const element = comparePinElement({ name: "Valencia", chosen: false });
    expect(element.dataset.mark).toBe("compare");
    expect(element.classList.contains("rounded-full")).toBe(true);
    expect(element.getAttribute("aria-hidden")).toBe("true");
  });

  it("a day's stop pin shows its number, hidden from assistive technology", () => {
    const element = stopPinElement(3);
    expect(element.dataset.mark).toBe("stop");
    expect(element.textContent).toBe("3");
    expect(element.getAttribute("aria-hidden")).toBe("true");
  });

  // The map is Liberty in both themes, so a pin's ink is the map's own and no theme class is used.
  it("the marks use the map's ink in both themes, not the theme's colours", () => {
    const ink = "rgb(20, 20, 22)"; // #141416
    expect(stopPinElement(1).style.background).toBe(ink);
    expect(comparePinElement({ name: "X", chosen: false }).style.borderColor).toBe(ink);
    expect(planeElement().style.color).toBe(ink);
    for (const element of [
      comparePinElement({ name: "X", chosen: false }),
      stopPinElement(1),
      planeElement(),
    ]) {
      expect(element.className).not.toMatch(
        /bg-accent|bg-bg-|text-accent|border-accent|text-on-accent/,
      );
    }
    expect(MARK_INK).toBe("#141416");
  });

  it("the plane is a hidden picture", () => {
    const element = planeElement();
    expect(element.dataset.mark).toBe("plane");
    expect(element.getAttribute("aria-hidden")).toBe("true");
    expect(element.querySelector("svg path")).not.toBeNull();
  });
});
