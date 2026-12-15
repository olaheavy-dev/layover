import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ExploreWorkspace } from "@/components/explore/ExploreWorkspace";
import { isIsoDate } from "@/lib/explore";
import { getExplorePlace } from "@/lib/explorePlace";
import { isPlaceSlug } from "@/lib/links";

export const metadata: Metadata = { title: "Explore" };

// The page reads its place and dates from the address, so it renders on each request. It asks the
// backend only whether the place is on its list (GET /v1/places/{slug}: Layover's own list, no outside
// call). The proxy (src/proxy.ts) has already answered an unknown place with a real 404 before any
// streaming starts, so `notFound()` here is the second guard. The workspace reads the dining and
// sights in the browser, so "Try again" and a date change need no reload.
export const instant = false;

export default async function ExplorePlace({
  params,
  searchParams,
}: {
  params: Promise<{ place: string }>;
  searchParams: Promise<{ from?: string | string[]; to?: string | string[] }>;
}) {
  const { place } = await params;
  if (!isPlaceSlug(place)) notFound();
  const query = await searchParams;
  const one = (value: string | string[] | undefined) => (Array.isArray(value) ? value[0] : value);
  const from = one(query.from);
  const to = one(query.to);
  // Both dates, or neither: one alone is dropped, and the backend's default (30 days) applies.
  const dates = isIsoDate(from) && isIsoDate(to) ? { from, to } : {};
  const found = await getExplorePlace(place);
  if (found.kind === "missing") notFound();
  if (found.kind === "choices") {
    return (
      <ExploreWorkspace
        slug={place}
        choices={{ detail: found.detail, choices: found.choices }}
        {...dates}
      />
    );
  }
  // The slug the list gives the place: "parana" and "parana-argentina" are the same page.
  return <ExploreWorkspace slug={found.place.slug} place={found.place} {...dates} />;
}
