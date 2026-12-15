import { Plus } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { SiteHeader } from "@/components/layout/SiteHeader";
import {
  PRIMARY_PILL,
  RecoveryShell,
  RecoveryStage,
  SECONDARY_PILL,
} from "@/components/recovery/RecoveryStage";

export const metadata: Metadata = { title: "Link not found" };

// Shown at the requested address when a trip or share link does not work, and for any address that
// matches no page. It never says whether a trip ever existed (information architecture, "Limits and
// errors"). The words are the approved board's (docs/design/boards/screens/link-not-found.html);
// the look is Page 5 review v1 (docs/design/reviews/recovery/review.md).
export default function NotFound() {
  return (
    <RecoveryShell header={<SiteHeader current={null} />}>
      <RecoveryStage
        art="lost-link"
        kicker="Link not found"
        title="This link does not work"
        titleAs="h1"
        actions={
          <>
            <Link href="/" className={PRIMARY_PILL}>
              <Plus className="size-4" aria-hidden="true" />
              Plan a new trip
            </Link>
            <Link href="/how-it-works" className={SECONDARY_PILL}>
              How Layover works
            </Link>
          </>
        }
      >
        <p>
          The address may be wrong, or the link may no longer work. Check that you copied all of it.
        </p>
      </RecoveryStage>
    </RecoveryShell>
  );
}
