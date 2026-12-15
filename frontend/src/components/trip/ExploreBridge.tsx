import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { exploreHref } from "@/lib/explore";

// The "Dining & events" card at the end of the place section (Page 2 review): one link to the place's Explore page (/explore when its name makes no slug),
// where places to eat and events live. It names no venue or event and shows no count, because this
// card knows none (owner's answer to N2, 14 Dec 2026).
export function ExploreBridge({ place }: { place: string }) {
  return (
    <Link
      href={exploreHref(place)}
      className="border-border-primary bg-bg-secondary hover:bg-bg-tertiary flex min-h-11 items-center justify-between gap-3 rounded-2xl border px-4 py-3 transition-colors duration-(--duration-fast) ease-(--easing-studio)"
    >
      <span className="font-display text-lg font-semibold">Dining &amp; events</span>
      <span className="text-text-link inline-flex items-center gap-1 text-sm font-medium">
        Explore {place}
        <ArrowRight className="size-4" aria-hidden="true" />
      </span>
    </Link>
  );
}
