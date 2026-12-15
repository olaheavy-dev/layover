// @vitest-environment node
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  DEFAULT_RANGE_DAYS,
  FOLD,
  addToTripHref,
  defaultRange,
  exploreHref,
  fhrsDescriptor,
  isIsoDate,
  planHref,
  rangeProblem,
  slugStem,
} from "./explore";

// The backend's folding table, read from its own file, so the two can't drift apart.
const FOLDING = readFileSync(
  path.join(process.cwd(), "..", "backend", "src", "app", "tools", "folding.py"),
  "utf8",
);
// A Python string literal of plain characters or \uXXXX escapes is also a JSON string.
const PY_STRING = String.raw`"(?:[^"\\]|\\.)*"`;

describe("slugStem against the backend's folding.py", () => {
  it("has the same fold table as `_FOLD`", () => {
    const block = /_FOLD = str\.maketrans\(\s*\{([\s\S]*?)\}\s*\)/.exec(FOLDING)?.[1] ?? "";
    const pair = new RegExp(`^\\s*(${PY_STRING}):\\s*(${PY_STRING}),`, "gm");
    const backend: Record<string, string> = {};
    for (const [, from, to] of block.matchAll(pair)) {
      backend[JSON.parse(from as string) as string] = JSON.parse(to as string) as string;
    }
    expect(Object.keys(backend).length).toBeGreaterThan(10);
    expect(FOLD).toEqual(backend);
  });

  it("treats every character of `_APOSTROPHES` as a word break, as the backend does", () => {
    const literal =
      /_APOSTROPHES = str\.maketrans\(\s*dict\.fromkeys\(\s*(${PY_STRING})/.source.replace(
        "${PY_STRING}",
        PY_STRING,
      );
    const chars = JSON.parse(new RegExp(literal).exec(FOLDING)?.[1] ?? '""') as string;
    expect(chars.length).toBeGreaterThan(5);
    for (const c of chars) expect(slugStem(`N${c}Dali`)).toBe("n-dali");
  });
});

describe("slugStem", () => {
  it("breaks words at punctuation the way the backend's fold does", () => {
    // places.json (read 15 Dec 2026): N’Dali is "n-dali", Saint-Lin–Laurentides (en dash) is
    // "saint-lin-laurentides" and Bo’ao is "bo-ao".
    expect(slugStem("N’Dali")).toBe("n-dali");
    expect(slugStem("Saint-Lin–Laurentides")).toBe("saint-lin-laurentides");
    expect(slugStem("Bo’ao")).toBe("bo-ao");
    expect(slugStem("Sorel\u2010Tracy")).toBe("sorel-tracy");
  });
  it("is empty for a name with no ASCII letters or digits", () => {
    expect(slugStem("البرلس")).toBe("");
  });
  it("folds accents and punctuation to lower-case ASCII words joined by a dash", () => {
    expect(slugStem("Zürich")).toBe("zurich");
    expect(slugStem("Lisbon")).toBe("lisbon");
    expect(slugStem("  Stoke  on Trent ")).toBe("stoke-on-trent");
  });
  it("folds the letters NFKD does not split, as the backend's fold does (folding.py _FOLD)", () => {
    // Without the table "Tromsø" would be "troms", the slug of the region Troms.
    expect(slugStem("Tromsø")).toBe("tromso");
    expect(slugStem("Łódź")).toBe("lodz");
    expect(slugStem("Straße")).toBe("strasse");
    expect(slugStem("Ærøskøbing")).toBe("aeroskobing");
    expect(slugStem("Þórshöfn")).toBe("thorshofn");
  });
  it("gives an empty stem for a name with no ASCII letters", () => {
    expect(slugStem("東京")).toBe("");
  });
});

describe("exploreHref", () => {
  it("goes to the place's page when the name makes a slug, else to /explore", () => {
    expect(exploreHref("Lisbon")).toBe("/explore/lisbon");
    expect(exploreHref("東京")).toBe("/explore");
    expect(exploreHref("")).toBe("/explore");
  });
  it("carries a trip's dates when it has them", () => {
    expect(exploreHref("Lisbon", { from: "2027-05-10", to: "2027-05-14" })).toBe(
      "/explore/lisbon?from=2027-05-10&to=2027-05-14",
    );
  });
});

describe("dates", () => {
  it("defaults to today and today plus 30 days (owner's answer to Q5)", () => {
    // Working: 2026-12-15 + 30 days = 15 Dec + 16 days to 31 Dec, then 14 more = 2027-01-14.
    expect(DEFAULT_RANGE_DAYS).toBe(30);
    expect(defaultRange(new Date(2026, 11, 15, 12))).toEqual({
      from: "2026-12-15",
      to: "2027-01-14",
    });
  });
  it("recognises only real ISO dates", () => {
    expect(isIsoDate("2027-02-28")).toBe(true);
    expect(isIsoDate("2027-02-30")).toBe(false);
    expect(isIsoDate("tomorrow")).toBe(false);
    expect(isIsoDate(undefined)).toBe(false);
  });
  it("refuses a reversed range and says why", () => {
    expect(rangeProblem("2027-05-10", "2027-05-09")).toMatch(/before/);
    expect(rangeProblem("2027-05-10", "2027-05-10")).toBeNull();
    expect(rangeProblem("2027-05-10", "")).toMatch(/both/i);
  });
});

describe("links into the planner", () => {
  it("Plan a trip prefills the message and sends nothing", () => {
    expect(planHref("Lisbon")).toBe("/?q=" + encodeURIComponent("A trip to Lisbon"));
  });
  it("Add to a new trip names the place and the venue", () => {
    expect(addToTripHref("Lisbon", "Taberna da Rua")).toBe(
      "/?q=" + encodeURIComponent("A trip to Lisbon, with Taberna da Rua"),
    );
  });
});

describe("fhrsDescriptor", () => {
  it("quotes the FSA wording, for 0 as well as 5", () => {
    expect(fhrsDescriptor("5")).toBe("hygiene standards are very good");
    expect(fhrsDescriptor("0")).toBe("urgent improvement is necessary");
  });
  it("gives nothing for a value the FSA list does not have", () => {
    expect(fhrsDescriptor("7")).toBeNull();
    expect(fhrsDescriptor("Pass")).toBeNull();
  });
});
