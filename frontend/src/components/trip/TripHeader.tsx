"use client";

import { Plus, Share2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { SampleBanner } from "../layout/SampleBanner";
import { Logo } from "../layout/Logo";
import { ActionButton } from "../widgets/WidgetParts";

// New trip: a round `+` that starts again at the welcome page. A link, so it works without a
// script and opens in a new tab on request.
export function NewTripLink() {
  return (
    <Link
      href="/"
      aria-label="New trip"
      className="border-border-primary text-text-primary hover:bg-bg-tertiary inline-flex size-11 shrink-0 items-center justify-center rounded-full border transition-colors duration-(--duration-fast) ease-(--easing-studio)"
    >
      <Plus className="size-5" aria-hidden="true" />
    </Link>
  );
}

// The two-item header for a trip below 1280 px (`trip:hidden`: it is display:none from there) (Page 2 review): the logo and the trip name on the
// left, Share and New trip on the right. No How it works link here (owner, 14 Dec 2026, N5: follow
// the render); it is in the map controls from 1280 px. The name wraps to two lines and then clips
// with an ellipsis, so a long name never pushes the buttons out of the row. The page picks which
// element holds the one h1.
export function TripHeader({
  tripName,
  nameAs: Name = "p",
  onShare,
  sample = false,
}: {
  tripName: string;
  nameAs?: "p" | "h1";
  onShare?: () => void;
  // The sample trip: its label sits under the row.
  sample?: boolean;
}) {
  const name = useRef<HTMLElement>(null);
  const [cut, setCut] = useState(false);
  // The name is clamped to two lines; when it is cut, the full name is its title (a hover hint).
  useEffect(() => {
    const element = name.current;
    if (!element) return;
    const measure = () => setCut(element.scrollHeight > element.clientHeight + 1);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [tripName]);

  return (
    <header className="trip:hidden flex flex-wrap items-center gap-3 px-4 py-3 sm:px-6">
      <Link
        href="/"
        aria-label="Layover, home"
        className="inline-flex min-h-11 min-w-11 shrink-0 items-center"
      >
        <Logo />
      </Link>
      <Name
        ref={name as never}
        title={cut ? tripName : undefined}
        data-trip-name
        // When the page's h1 is elsewhere, the heading says the name; this copy is only drawn.
        aria-hidden={Name === "p" ? true : undefined}
        className="font-display line-clamp-2 min-w-0 flex-1 text-xl leading-normal font-semibold [overflow-wrap:anywhere] break-words"
      >
        {tripName}
      </Name>
      <ActionButton
        variant="secondary"
        onClick={onShare}
        iconOnlyOnPhone
        icon={<Share2 className="size-4" aria-hidden="true" />}
      >
        Share trip
      </ActionButton>
      <NewTripLink />
      {sample ? (
        <div className="basis-full" data-sample-label>
          <SampleBanner />
        </div>
      ) : null}
    </header>
  );
}
