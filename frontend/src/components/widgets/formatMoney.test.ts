import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { formatMoney, shownMoney } from "./format";

// Every test here states its "Working:" and its "Source:" inside the test; `make check-numeric`
// (tools/check-numeric-tests.mjs) fails when one is missing. Expected values are worked out by hand.
// Contract: MoneyValue is an integer number of minor units plus a currency code, with the decimal
// places of ISO 4217 (backend/src/app/data/currencies.json: two for GBP and EUR).
describe("formatMoney", () => {
  it("shows whole pounds without pence", () => {
    // Working: 80000 pence / 100 = 800 remainder 0, so "£800".
    // Source: the contract's MoneyValue (integer minor units); currencies.json (GBP has 2 decimals).
    expect(formatMoney({ amount_minor: 80000, currency: "GBP" })).toBe("£800");
  });

  it("shows pence when there are some, padded to two digits", () => {
    // Working: 1250 / 100 = 12 remainder 50 -> "£12.50"; 5 / 100 = 0 remainder 5 -> "£0.05".
    // Source: the contract's MoneyValue (integer minor units); currencies.json (GBP has 2 decimals).
    expect(formatMoney({ amount_minor: 1250, currency: "GBP" })).toBe("£12.50");
    expect(formatMoney({ amount_minor: 5, currency: "GBP" })).toBe("£0.05");
  });

  it("never rounds: the exact figure is shown as given", () => {
    // Working: 78200 / 100 = 782 remainder 0. 78249 / 100 = 782 remainder 49, kept, not rounded.
    // Source: the contract's MoneyValue (integer minor units); the frontend never rounds money (the header note in format.ts).
    expect(formatMoney({ amount_minor: 78200, currency: "GBP" })).toBe("£782");
    expect(formatMoney({ amount_minor: 78249, currency: "GBP" })).toBe("£782.49");
  });

  it("groups thousands and stays exact above the float comfort zone", () => {
    // Working: 123456789 / 100 = 1234567 remainder 89.
    // Source: the contract's MoneyValue (integer minor units); currencies.json (GBP has 2 decimals).
    expect(formatMoney({ amount_minor: 123456789, currency: "GBP" })).toBe("£1,234,567.89");
  });

  it("puts the sign before the symbol", () => {
    // Working: -1800 -> sign, then 1800 / 100 = 18 remainder 0.
    // Source: the contract's MoneyValue (integer minor units); currencies.json (GBP has 2 decimals).
    expect(formatMoney({ amount_minor: -1800, currency: "GBP" })).toBe("-£18");
  });

  it("uses the currency's own symbol, or its code with a space", () => {
    // Working: 2100 / 100 = 21 remainder 0. CHF has no one-character symbol in en-GB.
    // Source: the contract's MoneyValue (integer minor units); currencies.json (EUR has 2 decimals);
    // the symbols, and CHF's two decimal places (CHF is not in currencies.json), are the en-GB data of
    // the JavaScript Intl API.
    expect(formatMoney({ amount_minor: 2100, currency: "EUR" })).toBe("€21");
    expect(formatMoney({ amount_minor: 1000, currency: "CHF" })).toBe("CHF 10");
  });
});

describe("formatMoney with a bad amount or currency", () => {
  it.each([
    ["a fraction", { amount_minor: 1.5, currency: "GBP" }],
    ["not a number", { amount_minor: Number.NaN, currency: "GBP" }],
    ["infinity", { amount_minor: Number.POSITIVE_INFINITY, currency: "GBP" }],
    ["beyond a safe integer", { amount_minor: 2 ** 53, currency: "GBP" }],
    ["a lower-case currency", { amount_minor: 100, currency: "gbp" }],
    ["a currency of two letters", { amount_minor: 100, currency: "GB" }],
    ["a currency of four letters", { amount_minor: 100, currency: "GBPX" }],
    ["an empty currency", { amount_minor: 100, currency: "" }],
  ])("gives null for %s, never a crash or a made-up figure", (_name, money) => {
    // Working: each case is not a whole number of minor units that JavaScript holds exactly, or its
    // currency is not three capital letters, so the answer is null, never a figure.
    // Source: the contract's MoneyValue (integer minor units; currency a three-letter ISO 4217 code).
    expect(formatMoney(money)).toBeNull();
  });

  it("still shows the largest safe integer exactly", () => {
    // Working: 9007199254740991 minor units = 90,071,992,547,409.91 pounds (2^53 - 1, the largest safe integer).
    // Source: the contract's MoneyValue (integer minor units); ECMAScript Number.MAX_SAFE_INTEGER.
    expect(formatMoney({ amount_minor: Number.MAX_SAFE_INTEGER, currency: "GBP" })).toBe(
      "£90,071,992,547,409.91",
    );
  });
});

describe("shownMoney", () => {
  it("gives null when the shown value is bad", () => {
    // Working: 1.5 minor units is not a whole number, so the shown value is bad and the answer is null.
    // Source: the contract's MoneyValue (integer minor units).
    const bad = { is_estimate: true, shown: { amount_minor: 1.5, currency: "GBP" } };
    expect(shownMoney(bad as never)).toBeNull();
  });

  it("adds 'about' only for an estimate and uses the shown value, never the exact one", () => {
    // Working: shown 78000 / 100 = 780 remainder 0, with "about" because it is an estimate, so
    // "about £780" (not the exact 78200). Flights: 19200 / 100 = 192 remainder 0, no "about".
    // Source: cost_estimate/filled.json total: exact 78200, shown 78000, estimate.
    const total = {
      exact: { amount_minor: 78200, currency: "GBP" },
      shown: { amount_minor: 78000, currency: "GBP" },
      is_estimate: true,
    };
    expect(shownMoney(total)).toBe("about £780");
    // Source: cost_estimate/filled.json flights: not an estimate.
    const flights = {
      exact: { amount_minor: 19200, currency: "GBP" },
      shown: { amount_minor: 19200, currency: "GBP" },
      is_estimate: false,
    };
    expect(shownMoney(flights)).toBe("£192");
  });
});

describe("the website and the backend agree on decimal places", () => {
  it("uses the same decimal places as currencies.json", () => {
    // Working: for each currency in minor_unit_exponents, the number of decimal places that Intl
    // gives for en-GB (maximumFractionDigits of a currency format) must equal its ISO 4217 exponent.
    // GBP and EUR: 2 = 2.
    // Source: backend/src/app/data/currencies.json (ISO 4217 List One, SIX Group). The Intl data is
    // Node's, which is close to but not always the same as a visitor's browser.
    const file = path.resolve(
      path.dirname(fileURLToPath(import.meta.url)),
      "../../../../backend/src/app/data/currencies.json",
    );
    const { minor_unit_exponents: exponents } = JSON.parse(readFileSync(file, "utf8")) as {
      minor_unit_exponents: Record<string, number>;
    };
    expect(Object.keys(exponents).length).toBeGreaterThan(0);
    for (const [currency, exponent] of Object.entries(exponents)) {
      const places = new Intl.NumberFormat("en-GB", {
        style: "currency",
        currency,
      }).resolvedOptions().maximumFractionDigits;
      expect([currency, places]).toEqual([currency, exponent]);
    }
  });
});
