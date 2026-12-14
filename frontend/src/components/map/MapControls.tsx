import { CircleHelp, Share2 } from "lucide-react";
import Link from "next/link";

import { SampleBanner } from "../layout/SampleBanner";
import { ActionButton } from "../widgets/WidgetParts";

// The frosted group at the top right of the trip map (Page 2 review): the sample label, Share trip
// and `?` (How it works). The sample label is here from 1280 px; below it the page's header holds it (Workspace). Share and `?` are here from
// 1280 px (`actions`); below that the header holds Share and How it works is left out (N5).
export function MapControls({
  sample,
  onShare,
  actions = true,
}: {
  sample: boolean;
  onShare?: () => void;
  actions?: boolean;
}) {
  return (
    <div className="bg-bg-secondary/80 border-border-primary trip:flex absolute top-3 right-3 z-10 hidden items-center gap-2 rounded-full border p-1 backdrop-blur-sm">
      {/* From 1280 px only: below it the phone header carries the label, which shows on both tabs. */}
      {sample ? (
        <span className="trip:contents hidden" data-sample-label>
          <SampleBanner />
        </span>
      ) : null}
      {actions ? (
        <>
          <ActionButton
            variant="secondary"
            onClick={onShare}
            icon={<Share2 className="size-4" aria-hidden="true" />}
          >
            Share trip
          </ActionButton>
          <Link
            href="/how-it-works"
            aria-label="How it works"
            className="border-border-primary text-text-primary hover:bg-bg-tertiary inline-flex size-11 items-center justify-center rounded-full border transition-colors duration-(--duration-fast) ease-(--easing-studio)"
          >
            <CircleHelp className="size-4" aria-hidden="true" />
          </Link>
        </>
      ) : null}
    </div>
  );
}
