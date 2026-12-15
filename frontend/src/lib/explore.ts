import descriptors from "@/data/fsa-descriptors.json";
import { api } from "@/lib/api/browser";
import type { components } from "@/lib/api/schema";

export type ExploreResult = components["schemas"]["ExploreResult"];
export type ExplorePlace = components["schemas"]["ExplorePlace"];
export type DiningVenue = components["schemas"]["DiningVenue"];
export type Sight = components["schemas"]["Sight"];
export type SourceLabelData = components["schemas"]["SourceLabel"];

// Owner's answer to Q5 (14 Dec 2026, "Next 30 days"): with no dates, Explore uses today to today
// plus this many days. The backend's own default is the same (GET /v1/explore/{slug}).
export const DEFAULT_RANGE_DAYS = 30;

// Letters NFKD does not split into a base letter and an accent, folded as the backend's `fold`
// does (backend/src/app/tools/folding.py, `_FOLD`). Keep the two tables the same.
export const FOLD: Record<string, string> = {
  ł: "l",
  Ł: "L",
  ø: "o",
  Ø: "O",
  đ: "d",
  Đ: "D",
  ß: "ss",
  æ: "ae",
  Æ: "AE",
  œ: "oe",
  Œ: "OE",
  ı: "i",
  Ð: "D",
  ð: "d",
  Þ: "Th",
  þ: "th",
};

// Typographic apostrophes the backend's `fold` writes as "'" before it splits words (`_APOSTROPHES`).
const APOSTROPHES = /[\u2019\u2018\u201b\u02bc\u02bb\u2032\u00b4\u0060\uff07]/gu;

/**
 * The slug the backend gives a plain name: lower-case ASCII words joined by "-" (places.py
 * `slug_stem`, which folds with `fold` in folding.py). Same steps: drop invisible format
 * characters, fold the letters NFKD does not split, split into accent and letter and drop the
 * accent, make every character that is not a letter or digit a word break, then keep only the
 * ASCII of each word.
 */
export function slugStem(name: string): string {
  const folded = [...name.replace(/\p{Cf}/gu, "").replace(APOSTROPHES, "'")]
    .map((c) => FOLD[c] ?? c)
    .join("");
  const letters = folded.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
  return letters
    .split(/[^\p{L}\p{N}]+/u)
    .map((word) => word.replace(/[^\x00-\x7f]/g, ""))
    .filter(Boolean)
    .join("-");
}

// The four places the landing offers. Slugs as the backend gives them (backend/src/app/data/places.json,
// read 15 Dec 2026): Valencia is shared by several countries, so its slug names Spain. The review
// draws Valletta as the fourth, but the place list has no Valletta (Explore opens only for places on
// it), so York, the other recorded place, stands in until the owner chooses.
export const QUICK_PLACES = [
  { name: "Lisbon", slug: "lisbon" },
  { name: "Edinburgh", slug: "edinburgh" },
  { name: "Valencia", slug: "valencia-spain" },
  { name: "York", slug: "york-united-kingdom" },
] as const;

export type Range = { from: string; to: string };

/** The link to a place's Explore page. A name with no slug goes to the landing. */
export function exploreHref(place: string, range?: Partial<Range>): string {
  const stem = slugStem(place);
  if (!stem) return "/explore";
  const query = new URLSearchParams();
  if (range?.from) query.set("from", range.from);
  if (range?.to) query.set("to", range.to);
  const text = query.toString();
  return `/explore/${stem}${text ? `?${text}` : ""}`;
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function isoOf(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Today and today plus 30 days, on the device's calendar. */
export function defaultRange(now: Date = new Date()): Range {
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate() + DEFAULT_RANGE_DAYS);
  return { from: isoOf(now), to: isoOf(end) };
}

export function isIsoDate(value: string | null | undefined): value is string {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [y, m, d] = value.split("-").map(Number) as [number, number, number];
  const date = new Date(Date.UTC(y, m - 1, d));
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d;
}

/** Why a range can't be sent, or null when it can. ISO dates compare as text. */
export function rangeProblem(from: string, to: string): string | null {
  if (!isIsoDate(from) || !isIsoDate(to)) return "Choose both dates.";
  if (to < from) return "The end date is before the start date.";
  return null;
}

/** "Plan a trip": the welcome page with a message filled in and not sent (`?q=`). */
export function planHref(place: string): string {
  return `/?q=${encodeURIComponent(`A trip to ${place}`)}`;
}

/** "Add to a new trip" (owner's answer to Q6, "Prefill the message"): the place and the venue. */
export function addToTripHref(place: string, venue: string): string {
  return `/?q=${encodeURIComponent(`A trip to ${place}, with ${venue}`)}`;
}

const FHRS = descriptors.fhrs as Record<string, string>;

/** The Food Standards Agency's own words for an FHRS value (src/data/fsa-descriptors.json). */
export function fhrsDescriptor(value: string): string | null {
  return Object.hasOwn(FHRS, value) ? (FHRS[value] ?? null) : null;
}

export type FetchOutcome =
  | { kind: "ok"; result: ExploreResult }
  | { kind: "not_found" }
  | { kind: "choices"; detail: string; choices: ExplorePlace[] }
  | { kind: "bad_dates" }
  | { kind: "failed" };

// The typed client of `@/lib/api/browser`, which calls the site's own /api proxy. Two details: the
// base address is given whole (the page's origin plus /api), which also works where a request
// cannot take a relative address (the unit tests), and `fetch` is read when the call is made, so a
// test or Playwright's route sees it.
const send = (request: Request) => globalThis.fetch(request);
const base = () => `${window.location.origin}/api`;

/** One answer from the backend, through the site's own /api proxy. Never throws. */
export async function fetchExplore(
  slug: string,
  range: Partial<Range>,
  signal?: AbortSignal,
): Promise<FetchOutcome> {
  try {
    const { data, error, response } = await api.GET("/v1/explore/{slug}", {
      params: { path: { slug }, query: { from: range.from, to: range.to } },
      baseUrl: base(),
      fetch: send,
      signal,
    });
    if (data) return { kind: "ok", result: data };
    if (response.status === 404) return { kind: "not_found" };
    if (response.status === 422) return { kind: "bad_dates" };
    if (response.status === 409) {
      const body = error as { detail?: string | null; choices?: ExplorePlace[] } | undefined;
      return {
        kind: "choices",
        detail: body?.detail ?? "Which place do you mean?",
        choices: body?.choices ?? [],
      };
    }
    return { kind: "failed" };
  } catch {
    return { kind: "failed" };
  }
}

export type SearchOutcome = { ok: true; places: ExplorePlace[] } | { ok: false };

/**
 * Places whose name starts with the text (GET /v1/places). A search that could not be answered is
 * `{ ok: false }`, not an empty list: "nothing matches" is a claim about Layover's list, and a
 * failed call can't make it.
 */
export async function searchPlaces(text: string, signal?: AbortSignal): Promise<SearchOutcome> {
  try {
    const { data } = await api.GET("/v1/places", {
      params: { query: { q: text } },
      baseUrl: base(),
      fetch: send,
      signal,
    });
    return data ? { ok: true, places: data } : { ok: false };
  } catch {
    return { ok: false };
  }
}
