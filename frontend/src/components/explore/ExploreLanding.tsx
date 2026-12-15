import Link from "next/link";

import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { QUICK_PLACES } from "@/lib/explore";

import { PlaceSearch } from "./PlaceSearch";

// `/explore` before a place is chosen (Page 6 review): a calm search, Near me with its privacy note,
// and four places to start from. "Plan" in the header's switcher is the way back to planning. The
// words are a draft for the owner's copy review.
export function ExploreLanding() {
  return (
    <div className="trip:px-7 flex min-h-dvh flex-col px-4 sm:px-6">
      <SiteHeader current="explore" />
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center gap-6 py-10">
        <div className="flex flex-col gap-3">
          <h1 className="font-display text-3xl font-semibold">Where would you like to explore?</h1>
          <p className="text-text-secondary text-base">
            See places to eat and things to see on the map before you plan a trip. Every place shows
            where it came from.
          </p>
        </div>
        <PlaceSearch />
        <nav aria-label="Places to start from">
          <ul className="flex flex-wrap gap-2">
            {QUICK_PLACES.map((place) => (
              <li key={place.slug}>
                <Link
                  href={`/explore/${place.slug}`}
                  className="bg-bg-tertiary text-text-primary hover:bg-border-primary inline-flex min-h-11 items-center rounded-full px-5 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio)"
                >
                  {place.name}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </main>
      <SiteFooter className="mx-auto w-full max-w-2xl justify-start" flush />
    </div>
  );
}
