"use client";

import { ExternalLink, X } from "lucide-react";
import Link from "next/link";

import { SourceLabel } from "@/components/widgets/SourceLabel";
import { httpUrl } from "@/components/widgets/WidgetParts";
import { addToTripHref, type SourceLabelData } from "@/lib/explore";

// The card over the map for the selected pin: what it is, its name, "Add to a new trip" and its
// source. "Add to a new trip" opens the welcome page with the place and the venue in the message
// box, unsent (owner's answer to Q6, 14 Dec 2026, "Prefill the message"): nothing is stored and
// nothing is sent.
export function PinPreview({
  place,
  eyebrow,
  name,
  website,
  labels,
  onClose,
}: {
  place: string;
  eyebrow: string;
  name: string;
  website: string | null;
  labels: SourceLabelData[];
  onClose: () => void;
}) {
  const site = httpUrl(website);
  return (
    <section
      aria-label={`Selected: ${name}`}
      className="bg-bg-secondary/90 border-border-primary flex w-full max-w-sm flex-col gap-2 rounded-2xl border p-4 shadow-(--shadow-map-card) backdrop-blur-sm"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-text-secondary text-xs font-semibold tracking-widest uppercase">
            {eyebrow}
          </p>
          <p className="font-display text-xl font-semibold">{name}</p>
        </div>
        <button
          type="button"
          aria-label="Close the selected place"
          onClick={onClose}
          className="text-text-primary hover:bg-bg-tertiary inline-flex size-11 shrink-0 items-center justify-center rounded-full"
        >
          <X className="size-5" aria-hidden="true" />
        </button>
      </div>
      {labels.map((label) => (
        <SourceLabel touch key={`${label.status}-${label.source}`} label={label} />
      ))}
      <div className="flex flex-wrap items-center gap-2">
        <Link
          href={addToTripHref(place, name)}
          className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover inline-flex min-h-11 items-center rounded-full px-5 text-sm font-medium"
        >
          Add to a new trip
        </Link>
        {site ? (
          <a
            href={site}
            target="_blank"
            rel="noopener noreferrer"
            className="border-border-control text-text-link inline-flex min-h-11 items-center gap-1 rounded-full border px-4 text-sm font-medium"
          >
            Website
            <ExternalLink className="size-3.5" aria-hidden="true" />
          </a>
        ) : null}
      </div>
    </section>
  );
}
