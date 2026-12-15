"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";

import type { ChatWidget } from "@/lib/chat/client";
import { pinWidget, type PinnedCard } from "@/lib/trips";

// Which side answers are pinned to the working trip, and the way to pin one. Only a working trip
// has a provider: the sample trip, a shared trip and the widget gallery have none, so no card there
// offers "Add to trip".
export type PinsValue = {
  // The trip's chosen place, by name. Without one, no card offers "Add to trip" (owner, 15 Dec 2026).
  place: string | undefined;
  cards: PinnedCard[];
  // Brings the pinned card at (seq, index) into view in the trip panel.
  view: (seq: number, index: number) => void;
  isPinned: (seq: number, index: number) => boolean;
  // Pins the stored widget at (seq, index). True once it is in the trip, false when it could not
  // be added.
  pin: (seq: number, index: number, widget: ChatWidget) => Promise<boolean>;
};

const Context = createContext<PinsValue | null>(null);

export function PinsProvider({
  tripId,
  initial,
  place,
  onView,
  send,
  children,
}: {
  tripId: string;
  initial: PinnedCard[];
  place?: string;
  onView?: (seq: number, index: number) => void;
  // Tests pass their own fetch; the website uses the browser's.
  send?: Parameters<typeof pinWidget>[2];
  children: React.ReactNode;
}) {
  const [cards, setCards] = useState<PinnedCard[]>(initial);
  const isPinned = useCallback(
    (seq: number, index: number) =>
      cards.some((card) => card.message_seq === seq && card.widget_index === index),
    [cards],
  );
  const pin = useCallback(
    async (seq: number, index: number, widget: ChatWidget) => {
      const pins = await pinWidget(tripId, { message_seq: seq, widget_index: index }, send);
      if (!pins) return false;
      // The trip's own list decides what is pinned: keep each card it names, with the widget the
      // page already holds for it.
      setCards((current) =>
        pins.flatMap((p) => {
          const known = current.find(
            (card) => card.message_seq === p.message_seq && card.widget_index === p.widget_index,
          );
          if (known) return [known];
          const added = p.message_seq === seq && p.widget_index === index;
          return added ? [{ message_seq: seq, widget_index: index, widget }] : [];
        }),
      );
      return true;
    },
    [tripId, send],
  );
  const view = useCallback((seq: number, index: number) => onView?.(seq, index), [onView]);
  const value = useMemo(
    () => ({ place, cards, isPinned, pin, view }),
    [place, cards, isPinned, pin, view],
  );
  return <Context value={value}>{children}</Context>;
}

export function usePins(): PinsValue | null {
  return useContext(Context);
}
