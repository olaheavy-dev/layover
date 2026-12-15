import { describe, expect, it } from "vitest";

import { FAINT_ARC_OPACITY, MARK_INK } from "../mapConfig";

// Working (WCAG 2.2 relative luminance and contrast ratio): Liberty's land is #F8F4F0 (the style's
// background, e2e/fixtures.ts). The faint arc is the ink blended over it at FAINT_ARC_OPACITY, per
// channel. Source: https://www.w3.org/TR/WCAG22/#dfn-relative-luminance and 1.4.11 (3:1 for marks).
const LAND = [0xf8, 0xf4, 0xf0];
const hex = (value: string) => [1, 3, 5].map((at) => parseInt(value.slice(at, at + 2), 16));
const linear = (channel: number) => {
  const c = channel / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};
const luminance = ([r, g, b]: number[]) =>
  0.2126 * linear(r!) + 0.7152 * linear(g!) + 0.0722 * linear(b!);
const ratio = (a: number[], b: number[]) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
};

describe("the map marks' contrast", () => {
  it("the faint arcs keep 3:1 on the land, and stay lighter than the solid arc", () => {
    const ink = hex(MARK_INK);
    const blended = ink.map((c, i) => FAINT_ARC_OPACITY * c + (1 - FAINT_ARC_OPACITY) * LAND[i]!);
    // 0.5 × #141416 + 0.5 × #F8F4F0 = (134, 132, 131): 3.4:1 against 16.8:1 for the solid ink.
    expect(ratio(blended, LAND)).toBeGreaterThanOrEqual(3);
    expect(ratio(blended, LAND)).toBeLessThan(ratio(ink, LAND));
  });
});
