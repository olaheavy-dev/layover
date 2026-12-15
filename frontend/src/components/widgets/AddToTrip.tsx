"use client";

import { Check, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { usePins } from "@/components/chat/pins";
import { PLACE_ORDER } from "@/components/trip/sections";
import type { ChatWidget } from "@/lib/chat/client";

import { ActionButton } from "./WidgetParts";

// The place a card says it is about, from its own `place` field. A card with no such field (money
// and a flight card carry only a country or an airport code) says nothing a name can be compared
// with, so it is never guessed: it is not offered.
function cardPlace(widget: ChatWidget): string | null {
  const place = (widget as { place?: unknown }).place;
  return typeof place === "string" && place.trim() !== "" ? place : null;
}

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

// The side answers that can go to the trip's place: the place's fact cards (the kinds the place
// section lists), once filled, that name the trip's chosen place. Web results never (decision
// 0017), nor choices, a brief or a booking. With no chosen place, nothing is offered.
export function canAddToTrip(widget: ChatWidget, place: string | undefined): boolean {
  // Travel advice is about a country (its `place` is "Portugal"), not the place: left out until
  // #369 records a place and the owner says whether a country-level card counts.
  if (widget.kind === "advice_card") return false;
  if (!place || widget.state !== "filled" || !PLACE_ORDER.includes(widget.kind)) return false;
  const about = cardPlace(widget);
  return about !== null && same(about, place);
}

// "Add to trip" inside a side answer's card, above its source footer, with a line saying where it
// goes. It shows only on a working trip with a chosen place (a provider), for a card about that
// place with a saved position (`seq`). Once pinned, or after a reload, it is "Already in your
// trip · View": View brings the card into view in the panel. A failed pin keeps the button, with
// focus on it, and says so. The message is a plain line, not an alert: it sits inside the chat
// log, a polite live region, which reads it once when it appears (#317).
export function AddToTrip({
  seq,
  index,
  widget,
}: {
  seq: number | undefined;
  index: number;
  widget: ChatWidget;
}) {
  const pins = usePins();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const viewButton = useRef<HTMLButtonElement>(null);
  // Set when this press added the card: focus then moves to View, as the button is gone.
  const moveFocus = useRef(false);
  const pinned = pins !== null && seq !== undefined && pins.isPinned(seq, index);
  useEffect(() => {
    if (pinned && moveFocus.current) {
      moveFocus.current = false;
      viewButton.current?.focus();
    }
  }, [pinned]);
  if (!pins || seq === undefined || !canAddToTrip(widget, pins.place)) return null;
  const place = pins.place as string;
  if (pinned) {
    return (
      <div className="flex flex-wrap items-center gap-x-2">
        <p className="text-text-secondary inline-flex min-h-11 items-center gap-1.5 text-sm font-medium">
          <Check className="size-4" aria-hidden="true" />
          Already in your trip
        </p>
        <span aria-hidden="true" className="text-text-secondary">
          ·
        </span>
        <button
          ref={viewButton}
          type="button"
          onClick={() => pins.view(seq, index)}
          className="text-text-link inline-flex min-h-11 min-w-11 items-center px-1 text-sm font-medium underline focus-visible:outline-2"
        >
          View
        </button>
      </div>
    );
  }
  async function add() {
    if (busy || seq === undefined) return;
    setBusy(true);
    setFailed(false);
    moveFocus.current = true;
    const ok = await pins!.pin(seq, index, widget);
    if (!ok) moveFocus.current = false;
    setBusy(false);
    setFailed(!ok);
  }
  return (
    <div className="flex flex-col items-start gap-2">
      <ActionButton
        variant="secondary"
        icon={<Plus className="size-4" aria-hidden="true" />}
        onClick={() => void add()}
        busy={busy}
      >
        Add to trip
      </ActionButton>
      <p className="text-text-secondary text-sm">
        Adds this card to {place}, under &apos;Added from the chat&apos;.
      </p>
      {failed ? (
        <p className="text-status-warning text-sm">
          Couldn&apos;t add this to your trip. Try again.
        </p>
      ) : null}
    </div>
  );
}
