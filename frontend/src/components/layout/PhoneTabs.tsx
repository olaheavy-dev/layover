"use client";

import { useState, type KeyboardEvent } from "react";

export type PhoneView = "chat" | "trip";

// How many of the trip's new cards the traveller has not seen: opening the Trip tab clears them. The
// page uses it too, to open the trip at what is new.
export function useUnseen(view: PhoneView, newCount?: number, placeId?: string): number {
  // Adjusted while rendering, as React describes for state that follows a prop.
  const [seen, setSeen] = useState({ placeId, count: 0 });
  const total = newCount ?? 0;
  const before = seen.placeId === placeId ? seen.count : 0;
  const count = view === "trip" ? total : Math.min(before, total);
  if (seen.placeId !== placeId || seen.count !== count) setSeen({ placeId, count });
  return total - count;
}

const TABS: { view: PhoneView; label: string }[] = [
  { view: "chat", label: "Chat" },
  { view: "trip", label: "Trip" },
];

// The Chat and Trip tabs for phone and tablet (below 1280 px, the layout's `trip` breakpoint), drawn
// as the segmented switcher of the Page 2 review. A proper tab pattern: only the
// selected tab is in the tab order and the arrow keys move between tabs. The page owns the two
// panels and gives them `id="panel-chat"` and `id="panel-trip"` with `aria-labelledby` set to the
// tab ids below. The badge ("3 new") is inside the tab, so it is read out with the tab's name.
// Docs: https://www.w3.org/WAI/ARIA/apg/patterns/tabs/
export function PhoneTabs({
  view,
  onViewChange,
  newCount,
  placeId,
  readyCount,
}: {
  view: PhoneView;
  onViewChange: (view: PhoneView) => void;
  // How many filled cards the trip has gained. The badge shows those not yet seen: opening the
  // Trip tab clears it. A smaller number means cards are loading again (a new month): those seen
  // and still there stay seen.
  newCount?: number;
  // The trip's place: a new one starts the count again.
  placeId?: string;
  // How many facts of the trip are ready: "8 ready". Not shown at 0 or when unknown.
  readyCount?: number;
}) {
  const unseen = useUnseen(view, newCount, placeId);

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const next = view === "chat" ? "trip" : "chat";
    onViewChange(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  return (
    <nav aria-label="Chat and trip views" className="trip:hidden px-4 pb-3 sm:px-6">
      <div
        role="tablist"
        aria-label="Chat or trip"
        className="bg-bg-tertiary border-border-primary flex gap-1 rounded-full border p-1"
      >
        {TABS.map(({ view: tab, label }) => {
          const selected = tab === view;
          return (
            <button
              key={tab}
              type="button"
              role="tab"
              id={`tab-${tab}`}
              aria-selected={selected}
              aria-controls={`panel-${tab}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => onViewChange(tab)}
              onKeyDown={onKeyDown}
              className={`inline-flex min-h-11 flex-1 items-center justify-center gap-2 rounded-full text-sm transition-colors duration-(--duration-fast) ease-(--easing-studio) ${
                selected
                  ? "bg-bg-secondary text-text-primary font-bold shadow-(--shadow-sm)"
                  : "text-text-secondary"
              }`}
            >
              {label}{" "}
              {tab === "trip" && unseen > 0 ? (
                <span className="bg-accent-primary text-text-on-accent rounded-full px-2 py-0.5 text-xs font-medium">
                  {unseen} new
                </span>
              ) : null}
              {tab === "trip" && readyCount ? (
                <span className="bg-bg-tertiary text-text-primary rounded-full px-2 py-0.5 text-xs font-medium">
                  {readyCount} ready
                </span>
              ) : null}
            </button>
          );
        })}
      </div>
    </nav>
  );
}
