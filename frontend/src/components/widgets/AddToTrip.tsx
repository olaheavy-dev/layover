"use client";

import { Check, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { usePins } from "@/components/chat/pins";
import { PLACE_ORDER } from "@/components/trip/sections";
import type { ChatWidget } from "@/lib/chat/client";
import { aboutOf, isAbout, isFact, listingOf, type TripPlace } from "@/lib/facts";

import { ActionButton } from "./WidgetParts";

// The side answers that can go to the trip: the place's fact cards and quoted passages. Web
// results never (decision 0017), nor choices, a brief or a booking.
const ADDABLE = new Set<string>([...PLACE_ORDER, "place_intro", "map", "passages"]);

const ADVICE = "https://www.gov.uk/foreign-travel-advice/";

// The one GOV.UK travel advice page a card links to or quotes from, or null.
function advicePage(widget: ChatWidget): string | null {
  const urls =
    widget.kind === "advice_card"
      ? [widget.fcdo_url]
      : widget.kind === "passages"
        ? (widget.passages ?? []).map((passage) => passage.url)
        : [];
  const pages = new Set(
    urls.map((url) => (url.startsWith(ADVICE) ? url.slice(ADVICE.length).split(/[/#]/)[0]! : "")),
  );
  const [page] = pages;
  return pages.size === 1 && page ? page : null;
}

// A filled card about the trip's place. It is compared by the place's ID, never by a name: two
// places can share one. Travel advice is about a GOV.UK page, which several places can share, so it
// counts when the trip's own advice card, in the panel, links to the same page (the server's rule,
// `_is_about`). Before the panel has one, an advice card counts for the trip's country and the
// server has the last word. A card that says nothing about its place is not offered, and nothing is
// without a chosen place.
export function canAddToTrip(
  widget: ChatWidget,
  place: TripPlace | undefined,
  facts: ChatWidget[] = [],
): boolean {
  if (!place || widget.state !== "filled" || !ADDABLE.has(widget.kind)) return false;
  const about = aboutOf(widget);
  if (!about) return false;
  const page = advicePage(widget);
  const own = facts.find((fact) => fact.kind === "advice_card" && isAbout(fact, place));
  const ownPage = own ? advicePage(own) : null;
  if (page && ownPage) return page === ownPage;
  return widget.kind === "advice_card" ? about.country === place.country : isAbout(widget, place);
}

// The month a dated card is for, as far as the card says; null for a card with no date.
function monthOf(widget: ChatWidget): string | null {
  switch (widget.kind) {
    case "climate_chart":
      return String(widget.highlight_month);
    case "sea_conditions":
      return String(widget.month);
    case "daylight":
      return widget.day?.slice(0, 7) ?? null;
    case "time_difference":
      return widget.on_date?.slice(0, 7) ?? null;
    case "public_holidays":
      return `${widget.year}-${widget.month}`;
    default:
      return null;
  }
}

// Whether two money cards convert different sums. A card with no sum is not told apart by one.
function otherSum(card: ChatWidget, held: ChatWidget): boolean {
  if (card.kind !== "money" || held.kind !== "money") return false;
  if (!card.conversion || !held.conversion) return false;
  return card.conversion.amount.amount_minor !== held.conversion.amount.amount_minor;
}

// Whether the panel already holds a card of the same kind, about the same place and month, and,
// for money, the same sum.
function inPanel(widget: ChatWidget, facts: ChatWidget[]): boolean {
  const key = (card: ChatWidget) => {
    const about = aboutOf(card);
    const listing = about && listingOf(about);
    const where = card.kind === "advice_card" ? (advicePage(card) ?? listing) : listing;
    return JSON.stringify([card.kind, where, monthOf(card)]);
  };
  return facts.some(
    (fact) => fact.state === "filled" && key(fact) === key(widget) && !otherSum(widget, fact),
  );
}

// "Add to trip" inside a side answer's card, above its source footer, with a line saying where it
// goes. It shows only on a working trip with a chosen place (a provider), for a card about that
// place with a saved position (`seq`). A card that is pinned, or that the panel already holds, is
// "Already in your trip · View": View brings it into view in the panel. A card pinned under a place
// the trip has left says "Saved with" that place. A failed pin keeps the button, with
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
  const savedLine = useRef<HTMLParagraphElement>(null);
  // The trip's place when a press here saved the card. It counts only while the trip has it.
  const [sentFor, setSentFor] = useState<string | null>(null);
  const pinned = pins !== null && seq !== undefined && pins.isPinned(seq, index);
  const offered =
    pins !== null && seq !== undefined && canAddToTrip(widget, pins.place, pins.facts);
  const elsewhere = pins !== null && seq !== undefined ? pins.savedWith(seq, index) : null;
  // The server may save a press under a place this page does not show yet (changed in another tab).
  const savedAway =
    !pinned &&
    elsewhere !== null &&
    (!offered || sentFor === (pins?.place ? listingOf(pins.place) : null));
  useEffect(() => {
    if (moveFocus.current && (pinned || savedAway)) {
      moveFocus.current = false;
      (pinned ? viewButton : savedLine).current?.focus();
    }
  }, [pinned, savedAway]);
  // Without a chosen place, nothing is said here (owner, 15 Dec 2026).
  if (!pins?.place || seq === undefined) return null;
  const held = offered && inPanel(widget, pins.facts);
  if (savedAway) {
    return (
      <p
        ref={savedLine}
        tabIndex={-1}
        className="text-text-secondary inline-flex min-h-11 items-center gap-1.5 text-sm font-medium"
      >
        <Check className="size-4" aria-hidden="true" />
        Saved with {elsewhere}
      </p>
    );
  }
  if (!pinned && !offered) return null;
  if (pinned || held) {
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
          onClick={() =>
            // A pin of the trip's place shows once: as itself, unless the panel holds the card.
            held && isFact(widget) ? pins.viewFact(widget.kind) : pins.view(seq, index)
          }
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
    const at = pins!.place ? listingOf(pins!.place) : null;
    const ok = await pins!.pin(seq, index, widget);
    if (!ok) moveFocus.current = false;
    setSentFor(ok ? at : null);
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
        Adds this card to {pins.place?.name}, under &apos;Added from the chat&apos;.
      </p>
      {failed ? (
        <p className="text-status-warning text-sm">
          Couldn&apos;t add this to your trip. Try again.
        </p>
      ) : null}
    </div>
  );
}
