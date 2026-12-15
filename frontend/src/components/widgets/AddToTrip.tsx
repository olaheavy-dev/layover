"use client";

import { Check, Plus } from "lucide-react";
import { useState } from "react";

import { usePins } from "@/components/chat/pins";
import type { ChatWidget } from "@/lib/chat/client";

import { PLACE_ORDER } from "@/components/trip/sections";

import { ActionButton } from "./WidgetParts";

// The side answers that can go to the trip's place: the place's fact cards (the kinds the place
// section lists), once filled. Web results never (decision 0017), nor choices, a brief or a booking
// (they are the chat's own questions and the trip's own sections).
export function canAddToTrip(widget: ChatWidget): boolean {
  return widget.state === "filled" && PLACE_ORDER.includes(widget.kind);
}

// "Add to trip" under a side answer in the chat. It shows only on a working trip (a provider),
// for a card with a saved position (`seq`) that can be pinned. Once pinned, or after a reload, it is
// "Already in your trip" with nothing to press. A failed pin keeps the button and says so.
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
  if (!pins || seq === undefined || !canAddToTrip(widget)) return null;
  if (pins.isPinned(seq, index)) {
    return (
      <p className="text-text-secondary inline-flex min-h-11 items-center gap-1.5 text-sm font-medium">
        <Check className="size-4" aria-hidden="true" />
        Already in your trip
      </p>
    );
  }
  async function add() {
    if (!pins || seq === undefined) return;
    setBusy(true);
    setFailed(false);
    const ok = await pins.pin(seq, index, widget);
    setBusy(false);
    setFailed(!ok);
  }
  return (
    <div className="flex flex-col items-start gap-1">
      <ActionButton
        variant="secondary"
        icon={<Plus className="size-4" aria-hidden="true" />}
        onClick={() => void add()}
        disabled={busy}
      >
        Add to trip
      </ActionButton>
      {failed ? (
        <p role="alert" className="text-status-warning text-sm">
          Couldn&apos;t add this to your trip. Try again.
        </p>
      ) : null}
    </div>
  );
}
