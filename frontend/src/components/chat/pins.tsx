"use client";

import { createContext, useCallback, useContext, useMemo, useState } from "react";

import type { ChatWidget } from "@/lib/chat/client";
import { aboutOf, type FactKind, type TripPlace } from "@/lib/facts";
import { pinWidget, type PinnedCard } from "@/lib/trips";

// Which side answers are pinned to the working trip, and the way to pin one. Only a working trip
// has a provider: the sample trip, a shared trip and the widget gallery have none, so no card there
// offers "Add to trip".
export type PinsValue = {
  // The trip's chosen place. Without one, no card offers "Add to trip" (owner, 15 Dec 2026).
  place: TripPlace | undefined;
  // The fact cards the panel holds, so an answer that repeats one says it is already in the trip.
  facts: ChatWidget[];
  cards: PinnedCard[];
  // Brings the pinned card at (seq, index), or the panel's card of a kind, into view.
  view: (seq: number, index: number) => void;
  viewFact: (kind: FactKind) => void;
  // Pinned under the trip's place, or before it had one.
  isPinned: (seq: number, index: number) => boolean;
  // The other place it was saved with, when it is only pinned under one the trip has left.
  savedWith: (seq: number, index: number) => string | null;
  // Pins the stored widget at (seq, index). True once it is in the trip, false when it could not
  // be added.
  pin: (seq: number, index: number, widget: ChatWidget) => Promise<boolean>;
};

const Context = createContext<PinsValue | null>(null);

const NO_FACTS: ChatWidget[] = [];

/** Whether the panel shows this pin: it has no place, or it is the trip's place's. A card that
 * says its country must say the place's too: one ID can be listed under two (Jerusalem). */
export function shownWith(card: PinnedCard, place: TripPlace | undefined): boolean {
  if (!card.place_id) return true;
  if (card.place_id !== place?.id) return false;
  const about = aboutOf(card.widget);
  return !about || about.country === place.country;
}

const sameCard = (
  card: Pick<PinnedCard, "message_seq" | "widget_index">,
  seq: number,
  index: number,
) => card.message_seq === seq && card.widget_index === index;

export function PinsProvider({
  tripId,
  initial,
  saved,
  place,
  facts = NO_FACTS,
  onView,
  onViewFact,
  send,
  children,
}: {
  tripId: string;
  initial: PinnedCard[];
  // The pins of the newest read of the trip: ones added elsewhere join. Pins are never removed.
  saved?: PinnedCard[];
  place?: TripPlace;
  facts?: ChatWidget[];
  onView?: (seq: number, index: number) => void;
  onViewFact?: (kind: FactKind) => void;
  // Tests pass their own fetch; the website uses the browser's.
  send?: Parameters<typeof pinWidget>[2];
  children: React.ReactNode;
}) {
  const [cards, setCards] = useState<PinnedCard[]>(initial);
  const [merged, setMerged] = useState(saved);
  if (saved !== merged) {
    setMerged(saved);
    const fresh = (saved ?? []).filter(
      (card) =>
        !cards.some(
          (held) =>
            sameCard(held, card.message_seq, card.widget_index) &&
            (held.place_id ?? null) === (card.place_id ?? null),
        ),
    );
    if (fresh.length > 0) setCards([...cards, ...fresh]);
  }
  const placeId = place?.id;
  const isPinned = useCallback(
    (seq: number, index: number) =>
      cards.some((card) => sameCard(card, seq, index) && shownWith(card, place)),
    [cards, place],
  );
  const savedWith = useCallback(
    (seq: number, index: number) =>
      cards.find((card) => sameCard(card, seq, index) && !shownWith(card, place))?.place_name ??
      null,
    [cards, place],
  );
  const pin = useCallback(
    async (seq: number, index: number, widget: ChatWidget) => {
      const pins = await pinWidget(tripId, { message_seq: seq, widget_index: index }, send);
      if (!pins) return false;
      // Pins are never removed, so merge: keep every card already held, add this press's card if
      // missing, and order by the trip's list. An answer that arrives late (or lists fewer pins
      // than another press already showed) never drops a card. A card can be pinned once under
      // each place, so this press's pin is the one for the trip's place.
      // If the trip's place has changed under the page (another tab), the server saved it under
      // that one, and the page says so.
      const saved = pins.filter((p) => sameCard(p, seq, index));
      const mine = saved.find((p) => p.place_id === placeId) ?? saved.at(-1);
      const added: PinnedCard = {
        message_seq: seq,
        widget_index: index,
        widget,
        place_id: mine?.place_id ?? null,
        place_name: mine?.place_name ?? null,
      };
      setCards((current) => {
        const held = current.some(
          (c) => sameCard(c, seq, index) && (c.place_id ?? null) === added.place_id,
        )
          ? current
          : [...current, added];
        const rank = (card: PinnedCard) =>
          pins.findIndex((p) => sameCard(card, p.message_seq, p.widget_index));
        // Cards the answer does not list yet keep their place at the end, in the order held.
        const order = (card: PinnedCard) => (rank(card) === -1 ? pins.length : rank(card));
        return [...held].sort((a, b) => order(a) - order(b));
      });
      return true;
    },
    [tripId, send, placeId],
  );
  const view = useCallback((seq: number, index: number) => onView?.(seq, index), [onView]);
  const viewFact = useCallback((kind: FactKind) => onViewFact?.(kind), [onViewFact]);
  const value = useMemo(
    () => ({ place, facts, cards, isPinned, savedWith, pin, view, viewFact }),
    [place, facts, cards, isPinned, savedWith, pin, view, viewFact],
  );
  return <Context value={value}>{children}</Context>;
}

export function usePins(): PinsValue | null {
  return useContext(Context);
}
