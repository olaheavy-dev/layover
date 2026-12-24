"use client";

import { createContext, useContext } from "react";

import { ActionButton } from "./WidgetParts";

// What the trip panel puts round a fact card (step 3, spec 6f): a way to fetch a failed fact
// again, and the id that "View" in the chat brings into view. Outside the panel there is neither,
// so the chat, the sample trip and the gallery are unchanged.
export const RetryContext = createContext<(() => void) | null>(null);
export const AnchorContext = createContext<string | undefined>(undefined);

// "Try again" on a failed card. The button goes as soon as the card loads again, so focus moves to
// the card's heading first (the heading stays while the card changes state). `describedBy` is that
// heading's id: several cards can offer the same words.
export function RetryButton({ describedBy }: { describedBy?: string }) {
  const retry = useContext(RetryContext);
  if (!retry) return null;
  return (
    <div>
      <ActionButton
        variant="secondary"
        describedBy={describedBy}
        onClick={(event) => {
          const heading = event?.currentTarget
            .closest("[data-fact-row], [data-widget], [data-place-hero], [data-map-places]")
            ?.querySelector<HTMLElement>("h2, h3");
          heading?.focus();
          // Its scroll margin keeps it, and its focus outline, clear of the panel's sticky index.
          // `focus()` alone leaves a heading that is under the index where it is.
          heading?.scrollIntoView?.({ block: "nearest" });
          retry();
        }}
      >
        Try again
      </ActionButton>
    </div>
  );
}
