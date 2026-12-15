import { Plus } from "lucide-react";
import Link from "next/link";

import { HowItWorksLink, SiteHeader } from "@/components/layout/SiteHeader";
import { CONTAINER } from "@/components/layout/SectionIndex";
import { SampleBanner } from "@/components/layout/SampleBanner";

// The shared trip's frameless header (Page 3 review): the logo and the "Shared trip, as of {date}"
// badge, How it works, and the page's one primary action, "Plan your own trip". It drops the
// Plan | Explore switcher, and the body has no second "Plan your own trip". The badge says no date
// when it has none: Layover never invents one. `asOf` is the share date already written for
// readers ("18 Nov 2026"), or null. A phone puts the badge on its own row, so nothing is cut.
// A Server Component: it holds no state.
export function SharedHeader({ asOf, sample }: { asOf: string | null; sample: boolean }) {
  return (
    <SiteHeader
      current={null}
      nav={false}
      className={`mx-auto w-full flex-wrap ${CONTAINER}`}
      after={
        <div className="order-last flex basis-full flex-wrap items-center gap-2 sm:order-none sm:mr-auto sm:basis-auto">
          <p className="bg-bg-tertiary text-text-secondary border-border-primary inline-flex items-center rounded-full border px-3 py-1 text-xs font-medium">
            {asOf ? `Shared trip, as of ${asOf}` : "Shared trip"}
          </p>
          {sample ? <SampleBanner /> : null}
        </div>
      }
      end={
        <div className="flex items-center gap-2">
          <HowItWorksLink />
          <Link
            href="/"
            className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active inline-flex min-h-11 items-center gap-1.5 rounded-full px-4 text-sm font-medium whitespace-nowrap transition-colors duration-(--duration-fast) ease-(--easing-studio)"
          >
            <Plus className="size-4 shrink-0" aria-hidden="true" />
            Plan your own trip
          </Link>
        </div>
      }
    />
  );
}
