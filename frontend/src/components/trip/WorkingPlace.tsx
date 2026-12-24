"use client";

import { InChatLog } from "@/components/widgets/InChatLog";
import { AnchorContext, RetryContext } from "@/components/widgets/FactContext";
import { monthYear } from "@/components/widgets/format";
import { ActionButton } from "@/components/widgets/WidgetParts";
import type { Variant } from "@/components/widgets/Widget";
import { isFactKind, type FactKind, type FactWidget, type TripPlace } from "@/lib/facts";
import type { PinnedCard } from "@/lib/trips";

import { PinnedCards } from "./PinnedCards";
import { PlaceSection } from "./PlaceSection";
import { PINNED_TITLE, workingPlace } from "./sections";

/** The id of the panel's card of a kind: "View" in the chat brings it into view. */
export const factCardId = (kind: FactKind) => `fact-${kind}`;

const ASK_WHEN = "Tell Layover when you would go to see the weather, daylight and holidays.";

// What the panel says when there is no travel month to fetch the dated facts for (spec 6b.5).
function monthNote(
  monthKey: string | null,
  when: string | null,
  passedKey: string | null,
): string | null {
  if (monthKey !== null) return null;
  if (passedKey) {
    // A whole date is a day already past in a month that is not over, so only "2026-12" is said
    // to have passed.
    const passed = monthYear(passedKey);
    return passed
      ? `${passed} has passed. Name a new month to see the weather, daylight and holidays.`
      : ASK_WHEN;
  }
  return when?.trim()
    ? `Layover can't tell which month “${when.trim()}” is. Name a month to see the weather, daylight and holidays.`
    : ASK_WHEN;
}

// A working trip's place section: its facts as they arrive, then the cards added from the chat.
export function WorkingPlace({
  place,
  facts,
  loading,
  dropped,
  retry,
  monthKey,
  passedKey,
  when,
  pinned,
}: {
  place: TripPlace;
  facts: FactWidget[] | Parameters<typeof workingPlace>[0];
  loading: ReadonlySet<FactKind>;
  dropped: boolean;
  retry: (kind?: FactKind) => void;
  monthKey: string | null;
  // The backend's: "2026-12" when the trip's month is over, "2026-12-12" when only its day is.
  passedKey: string | null;
  // The brief's words for when the trip is, if it has any.
  when: string | null;
  pinned: PinnedCard[];
}) {
  const parts = workingPlace(facts, loading, place, pinned);
  const month = monthNote(monthKey, when, passedKey);
  const wrap = (
    widget: { kind: string; state: string },
    variant: Variant,
    node: React.ReactNode,
  ) => {
    const { kind } = widget;
    if (!isFactKind(kind)) return node;
    return (
      <RetryContext key={kind} value={widget.state === "error" ? () => retry(kind) : null}>
        {variant === "row" ? (
          <AnchorContext value={factCardId(kind)}>{node}</AnchorContext>
        ) : (
          // Focusable by script only, as a pinned card is.
          <div id={factCardId(kind)} tabIndex={-1} className="scroll-mt-16 focus-visible:outline-2">
            {node}
          </div>
        )}
      </RetryContext>
    );
  };
  const notes = (
    <>
      {month ? <p className="text-sm">{month}</p> : null}
      {place.position ? null : <p className="text-sm">{place.name} is not on the map.</p>}
      {dropped ? (
        <div className="flex flex-col items-start gap-2 text-sm">
          <p role="status">Layover could not finish getting this place&apos;s facts.</p>
          <ActionButton
            variant="secondary"
            // A card's button says "Try again" too.
            label="Try again to get all the facts"
            onClick={() => {
              // The button goes once pressed: focus moves to the section's heading first.
              document.getElementById("place-title")?.focus();
              retry();
            }}
          >
            Try again
          </ActionButton>
        </div>
      ) : null}
    </>
  );
  return (
    // Loading cards are not announced one by one: the page says how many cards arrived, once.
    <InChatLog.Provider value>
      <PlaceSection
        name={place.name}
        parts={parts}
        sample={false}
        notes={notes}
        wrap={wrap}
        added={
          parts.pinned.length > 0 ? (
            <div className="flex flex-col gap-3">
              <h3 className="font-display text-xl font-semibold">{PINNED_TITLE}</h3>
              <PinnedCards cards={parts.pinned} />
            </div>
          ) : null
        }
      />
    </InChatLog.Provider>
  );
}
