import { describe, expect, it } from "vitest";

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

  it("the plane is a hidden picture", () => {
    const element = planeElement();
    expect(element.dataset.mark).toBe("plane");
    expect(element.getAttribute("aria-hidden")).toBe("true");
    expect(element.querySelector("svg path")).not.toBeNull();
  });
});
