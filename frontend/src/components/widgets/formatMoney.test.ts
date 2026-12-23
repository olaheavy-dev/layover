import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { formatMoney, shownMoney } from "./format";

// Every test here states its "Working:" and its "Source:" inside the test; `make check-numeric`
// (tools/check-numeric-tests.mjs) fails when one is missing. Expected values are worked out by hand.
// Contract: MoneyValue is an integer number of minor units plus a currency code, with the decimal
// places of ISO 4217 (backend/src/app/data/currencies.json: Unicode CLDR's `_digits`).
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
    // the symbols are the en-GB data of the JavaScript Intl API.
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
  const read = (file: string) =>
    JSON.parse(
      readFileSync(path.resolve(path.dirname(fileURLToPath(import.meta.url)), file), "utf8"),
    ) as { version: string; licence_notice: string; minor_unit_exponents: Record<string, number> };
  const backend = () => read("../../../../backend/src/app/data/currencies.json");

  it("shows every currency in currencies.json with its CLDR decimal places", () => {
    // Working: 1 minor unit of a currency with exponent e is 10^-e of one major unit, so it is
    // written with exactly e decimal places: GBP (2) "£0.01", JPY (0) "1", KWD (3) "0.001".
    // Source: backend/src/app/data/currencies.json (Unicode CLDR, `_digits`).
    const { minor_unit_exponents: exponents } = backend();
    expect(Object.keys(exponents).length).toBeGreaterThan(0);
    for (const [currency, exponent] of Object.entries(exponents)) {
      const shown = formatMoney({ amount_minor: 1, currency }) ?? "";
      // The digits after the last point: a symbol may hold a point of its own ("Cg.").
      expect([currency, /\.(\d+)$/.exec(shown)?.[1]?.length ?? 0]).toEqual([currency, exponent]);
    }
  });

  it("holds the backend's list, from the same release, with the licence notice", () => {
    // Working: the website's file is the backend's entries, every one, so that it can tell a
    // code with 2 places from a code it does not know.
    // Source: the two files tools/refresh_currencies.py writes together.
    const all = backend();
    const web = read("./currencyExponents.json");
    expect(web.minor_unit_exponents).toEqual(all.minor_unit_exponents);
    expect([web.version, web.licence_notice]).toEqual([all.version, all.licence_notice]);
  });

  it("gives null for a code the list does not hold, never 2 places", () => {
    // Working: ZZZ has no decimal places in the list, so where its point goes is not known.
    // Source: decision 0011 rule 4; backend/src/app/data/currencies.json.
    expect(formatMoney({ amount_minor: 100, currency: "ZZZ" })).toBeNull();
  });

  it.each([
    ["none", "JPY", 19056, "JP¥19,056"],
    ["two", "MAD", 132462, "MAD 1,324.62"],
    ["three", "KWD", 41235, "KWD 41.235"],
  ])("writes a currency with %s decimal places", (_places, currency, amount_minor, shown) => {
    // Working: 19056 / 1; 132462 / 100 = 1324 remainder 62; 41235 / 1000 = 41 remainder 235.
    // Source: CLDR `_digits` (JPY 0, DEFAULT 2, KWD 3); the symbols are en-GB Intl data.
    expect(formatMoney({ amount_minor, currency })).toBe(shown);
  });

  it("keeps the decimal point where the list puts it when the browser's data differs", () => {
    // Working: 4000000 minor units at 2 places is 40,000 rupees; read with the 0 places Node's
    // Intl (CLDR 48) gives PKR it would say 4,000,000.
    // Source: CLDR 49 (PKR takes DEFAULT, 2), backend/src/app/data/currencies.json.
    expect(formatMoney({ amount_minor: 4000000, currency: "PKR" })).toBe("PKR 40,000");
  });
});
