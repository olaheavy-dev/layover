// Which trip and share links work. Not server-only: the proxy reads it too.
//
// - The sample trip (`sample-lisbon`) is a trip and a share link.
// - A working trip is `/trip/{id}` with an ID the backend made (22 characters: letters, digits, "-" and "_"); only the
//   backend knows whether it exists, so the proxy asks it (`workingTripId`, then
//   `tripIsMissing` in src/lib/trips.ts).
// - `/explore/{slug}` is a link that does not work when the slug is not shaped like one; the proxy
//   asks the backend about the rest (`explorePlaceSlug`, then `placeIsMissing`).
// - Shared trips arrive later (build step 7), so any other `/s/{id}` is a link that does not work.
export const SAMPLE_TRIP_ID = "sample-lisbon";

const LINK = /^\/(trip|s)\/([^/]+)\/?$/;
const TRIP_ID = /^[A-Za-z0-9_-]{22}$/;
const EXPLORE = /^\/explore\/([^/]+)\/?$/;
// A place slug is lower-case ASCII words joined by "-" (backend places.py `slug_stem`).
const PLACE_SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const MAX_PLACE_SLUG = 100;

/** True when the text is shaped like a place slug. Anything else is no place. */
export function isPlaceSlug(text: string): boolean {
  return text.length <= MAX_PLACE_SLUG && PLACE_SLUG.test(text);
}

/** The place slug in an /explore/{slug} path, when it is shaped like one; otherwise null. The
 * proxy then asks the backend whether the list has it (`placeIsMissing`). */
export function explorePlaceSlug(pathname: string): string | null {
  const slug = EXPLORE.exec(pathname)?.[1] ?? "";
  return isPlaceSlug(slug) ? slug : null;
}

/** The working trip's page: /trip/{tripId}. */
export function tripPath(tripId: string): `/trip/${string}` {
  return `/trip/${encodeURIComponent(tripId)}`;
}

/** The working-trip ID in a /trip/{id} path, when it is shaped like one; otherwise null. */
export function workingTripId(pathname: string): string | null {
  const match = LINK.exec(pathname);
  if (!match || match[1] !== "trip") return null;
  const id = match[2] ?? "";
  return TRIP_ID.test(id) ? id : null;
}

// True for /trip/{id} and /s/{id} with an id that can't be a trip: not the sample, and (for
// /trip/) not shaped like a working trip's ID. The proxy answers these with 404 before the page
// streams, because a page that finds out later can only say 404 in its text: the status is
// already 200 (Next.js docs, "loading.js", "Status codes"). A working trip's ID is checked with
// the backend instead.
export function isDeadLink(pathname: string): boolean {
  const explore = EXPLORE.exec(pathname);
  if (explore) return !isPlaceSlug(explore[1] ?? "");
  const match = LINK.exec(pathname);
  if (!match) return false;
  const id = match[2];
  if (id === SAMPLE_TRIP_ID) return false;
  return workingTripId(pathname) === null;
}
