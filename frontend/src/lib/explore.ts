import descriptors from "@/data/fsa-descriptors.json";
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
const FOLD: Record<string, string> = {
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
  "ı": "i",
  "Ð": "D",
  "ð": "d",
  "Þ": "Th",
  "þ": "th",
};

/** The slug the backend gives a plain name: lower-case ASCII words joined by "-" (places.py `slug_stem`). */
export function slugStem(name: string): string {
  const folded = [...name].map((c) => FOLD[c] ?? c).join("");
  const ascii = folded.normalize("NFKD").replace(/[^\x00-\x7f]/g, "");
  return ascii
    .toLowerCase()
    .split(/[^a-z0-9]+/)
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

export const FSA_SOURCE = { url: descriptors.source_url, checked: descriptors.checked };

export type FetchOutcome =
  | { kind: "ok"; result: ExploreResult }
  | { kind: "not_found" }
  | { kind: "choices"; detail: string; choices: ExplorePlace[] }
  | { kind: "bad_dates" }
  | { kind: "failed" };

/** One answer from the backend, through the site's own /api proxy. Never throws. */
export async function fetchExplore(
  slug: string,
  range: Partial<Range>,
  signal?: AbortSignal,
): Promise<FetchOutcome> {
  const query = new URLSearchParams();
  if (range.from) query.set("from", range.from);
  if (range.to) query.set("to", range.to);
  const text = query.toString();
  try {
    const response = await fetch(
      `/api/v1/explore/${encodeURIComponent(slug)}${text ? `?${text}` : ""}`,
      { signal, headers: { accept: "application/json" } },
    );
    if (response.ok) return { kind: "ok", result: (await response.json()) as ExploreResult };
    if (response.status === 404) return { kind: "not_found" };
    if (response.status === 422) return { kind: "bad_dates" };
    if (response.status === 409) {
      const body = (await response.json()) as { detail?: string; choices?: ExplorePlace[] };
      return {
        kind: "choices",
        detail: body.detail ?? "Which place do you mean?",
        choices: body.choices ?? [],
      };
    }
    return { kind: "failed" };
  } catch {
    return { kind: "failed" };
  }
}

/** Places whose name starts with the text (GET /v1/places); an empty list when the call fails. */
export async function searchPlaces(text: string, signal?: AbortSignal): Promise<ExplorePlace[]> {
  try {
    const response = await fetch(`/api/v1/places?q=${encodeURIComponent(text)}`, {
      signal,
      headers: { accept: "application/json" },
    });
    return response.ok ? ((await response.json()) as ExplorePlace[]) : [];
  } catch {
    return [];
  }
}
