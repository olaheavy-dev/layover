import { CircleHelp, Plus } from "lucide-react";
import Link from "next/link";

import { Logo } from "./Logo";

// The bar on the plain pages: How it works and the page-not-found screen. The trip pages have their
// own headers (the working trip's `TripHeader`, the shared trip's `SharedHeader`), so this bar holds
// no trip name, Share trip or New trip. It has no heading: the page owns the one h1.
export function TopBar({
  action = "plan-a-trip",
  hideHowItWorks = false,
}: {
  // The link at the end: one that starts a trip (How it works), or nothing (the not-found page).
  action?: "plan-a-trip" | "none";
  // The How it works page itself leaves its own link out.
  hideHowItWorks?: boolean;
}) {
  return (
    <header className="bg-bg-secondary border-border-primary flex flex-wrap items-center gap-x-4 gap-y-2 border-b px-4 py-2">
      <Link
        href="/"
        aria-label="Layover, home"
        className="inline-flex min-h-11 min-w-11 items-center"
      >
        <Logo />
      </Link>
      <span className="flex-1" />
      <nav aria-label="Layover" className="flex items-center gap-2">
        {hideHowItWorks ? null : (
          <Link
            href="/how-it-works"
            className="text-text-link inline-flex min-h-11 min-w-11 items-center justify-center gap-1.5 px-1 text-sm underline"
          >
            <CircleHelp className="size-4" aria-hidden="true" />
            <span className="sr-only whitespace-nowrap sm:not-sr-only">How it works</span>
          </Link>
        )}
        {action === "plan-a-trip" ? (
          <Link
            href="/"
            className="border-border-control text-text-primary inline-flex min-h-11 items-center justify-center gap-1.5 rounded-md border px-4 text-sm font-medium whitespace-nowrap"
          >
            <Plus className="size-4" aria-hidden="true" />
            Plan a trip
          </Link>
        ) : null}
      </nav>
    </header>
  );
}
