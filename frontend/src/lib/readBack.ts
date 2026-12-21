import type { components } from "@/lib/api/schema";

type Label = components["schemas"]["SourceLabel"];

// A value that was Live when a trip was saved is a stored copy when the trip is read back later,
// so it reads "Cached" with its real capture time (decision 0025, amending 0011 rule 2). Every
// other status is returned as it is: Cached stays Cached, and Fallback, Unavailable and Web search
// keep their own words.
export function asReadBack(label: Label): Label {
  return label.status === "live" ? { ...label, status: "cached" } : label;
}

const STATUSES = new Set(["live", "cached", "fallback", "unavailable", "web_search"]);

// A source label is an object with one of the five statuses and a source name. A saved widget holds
// its labels at different depths (`sources`, a fare's own `source`, a cost line's labels), so the
// saved widgets are walked whole instead of each field being listed here, where a new one would be
// forgotten and would still say Live. The input is never changed.
function isLabel(value: unknown): value is Label {
  if (typeof value !== "object" || value === null) return false;
  const { status, source } = value as Record<string, unknown>;
  return typeof status === "string" && STATUSES.has(status) && typeof source === "string";
}

export function readBackAll<T>(value: T): T {
  if (Array.isArray(value)) return value.map((item) => readBackAll(item)) as T;
  if (typeof value !== "object" || value === null) return value;
  if (isLabel(value)) return asReadBack(value) as T;
  return Object.fromEntries(
    Object.entries(value).map(([key, item]) => [key, readBackAll(item)]),
  ) as T;
}
