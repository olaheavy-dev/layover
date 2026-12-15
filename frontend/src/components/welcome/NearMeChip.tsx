"use client";

import { LocateFixed } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { useNearMe, type NearMeFailure } from "@/lib/nearMe/useNearMe";

// The "Near me" pill in the message box's footer. It asks the browser for the position only when
// tapped; the position becomes the nearest town's name on this device, and only that name goes into
// the box (as if typed). Nothing is sent until the traveller presses Send. The words are a draft for
// the owner's copy review.
const PRIVACY = "/privacy#near-me";

export const NEAR_ME_FAILURES: Record<NearMeFailure, string> = {
  denied: "Location is turned off for Layover. You can type a town instead.",
  unavailable: "Your device could not find where you are. You can type a town instead.",
  list: "Layover could not load its town list. Check your connection, or type a town.",
  timeout: "Finding where you are took too long. Try again, or type a town.",
  none: "There is no town on Layover's list near you. You can type a place instead.",
  abroad: "Near me works only in the UK for now. You can type a place instead.",
  unsupported: "This browser cannot share a location. You can type a town instead.",
};
const NO_ROOM = "There is no room in your message for a town. Remove some text and try again.";

export function NearMeChip({
  onTown,
  disabled,
}: {
  // Puts the town in the box; false means it did not fit.
  onTown: (name: string) => boolean | void;
  disabled: boolean;
}) {
  const { state, locate, reset } = useNearMe();
  const [noRoom, setNoRoom] = useState(false);
  const locating = state.status === "locating";

  // A message sent while the position is pending (Layover starts answering) makes the result stale:
  // it is dropped, with no town inserted and no "Added" line.
  const stale = useRef(false);
  useEffect(() => {
    if (disabled) stale.current = true;
  }, [disabled]);

  async function tap() {
    setNoRoom(false);
    stale.current = false;
    const town = await locate();
    if (stale.current) {
      reset();
      return;
    }
    if (town !== null && onTown(town) === false) setNoRoom(true);
  }

  let line: React.ReactNode = null;
  if (locating) line = "Finding the nearest town…";
  else if (noRoom) line = NO_ROOM;
  else if (state.status === "found")
    line = `Added ${state.town}, the nearest town on Layover's list.`;
  else if (state.status === "failed") {
    line = (
      <>
        {NEAR_ME_FAILURES[state.reason]}{" "}
        <Link href={PRIVACY} className="text-text-primary underline underline-offset-2">
          How Near me works
        </Link>
      </>
    );
  }

  return (
    <div className="flex min-w-0 flex-col gap-1">
      <div className="flex items-center gap-3">
        <button
          type="button"
          disabled={disabled}
          aria-disabled={locating || undefined}
          onClick={() => {
            if (!locating) void tap();
          }}
          className="bg-bg-tertiary text-text-primary hover:bg-border-primary motion-ok:active:scale-[0.97] inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-sm font-medium transition-[background-color,transform] duration-(--duration-fast) ease-(--easing-studio) disabled:opacity-60"
        >
          <LocateFixed className="size-4 shrink-0" aria-hidden="true" />
          Near me
        </button>
        <Link
          href={PRIVACY}
          className="text-text-secondary hover:text-text-primary hidden min-h-11 items-center text-sm underline underline-offset-2 md:inline-flex"
        >
          Nearest town only, on tap
        </Link>
      </div>
      {/* Empty, it is visually hidden but stays in the accessibility tree, so screen readers announce
          the first line put in it (a live region with `display: none` is often not announced). */}
      <p role="status" className="text-text-secondary text-sm empty:sr-only">
        {line}
      </p>
    </div>
  );
}
