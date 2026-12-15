import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ExploreWorkspace } from "@/components/explore/ExploreWorkspace";
import { isIsoDate } from "@/lib/explore";

export const metadata: Metadata = { title: "Explore" };

// The page reads its place and dates from the address, so it renders on each request. It makes no
// API call itself: the workspace asks for the answer in the browser, so "Try again" and the date
// change need no reload, and an unknown place shows the not-found page from there.
export const instant = false;

// A slug is lower-case ASCII words joined by "-" (backend places.py). Anything else is no place,
// and is never passed on to the API.
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const MAX_SLUG = 100;

export default async function ExplorePlace({
  params,
  searchParams,
}: {
  params: Promise<{ place: string }>;
  searchParams: Promise<{ from?: string | string[]; to?: string | string[] }>;
}) {
  const { place } = await params;
  if (place.length > MAX_SLUG || !SLUG.test(place)) notFound();
  const query = await searchParams;
  const one = (value: string | string[] | undefined) => (Array.isArray(value) ? value[0] : value);
  const from = one(query.from);
  const to = one(query.to);
  // Both dates, or neither: one alone is dropped, and the backend's default (30 days) applies.
  const dates = isIsoDate(from) && isIsoDate(to) ? { from, to } : {};
  return <ExploreWorkspace slug={place} {...dates} />;
}
