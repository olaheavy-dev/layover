"use client";

import { Circle, Contrast, Globe, OctagonAlert, TriangleAlert } from "lucide-react";

import type { components } from "@/lib/api/schema";

import { shortDate } from "./format";
import { useTime } from "./TimeContext";
import { httpUrl } from "./WidgetParts";

type Label = components["schemas"]["SourceLabel"];

// The Live dot and the Cached icon, shared with the labels on pages that explain them (Page 4's
// three status pills), so the marks are drawn in one place.
export const LIVE_MARK = (
  <Circle className="mt-0.5 size-3 shrink-0 fill-current" aria-hidden="true" />
);
export const CACHED_MARK = <Contrast className="mt-0.5 size-3 shrink-0" aria-hidden="true" />;

const DAY_MS = 24 * 60 * 60 * 1000;

// A capture time up to this far ahead of "now" is clock skew between two machines, not a fault: it
// counts as age 0. This is a tolerance in code, not a product figure.
const CLOCK_SKEW_MS = 5 * 60 * 1000;

// "Cached, 3 days old" (decision 0011 rule 2). The age is whole days between `captured_at` and
// `now`. With no capture time, the release date is shown; with neither, no age is invented.
function cachedText(label: Label, now: Date): string {
  // An unparseable time, or one further ahead than the skew allowance, is never turned into an
  // age: fall through to the next value.
  const captured = label.captured_at ? new Date(label.captured_at).getTime() : Number.NaN;
  if (!Number.isNaN(captured) && captured <= now.getTime() + CLOCK_SKEW_MS) {
    const days = Math.max(0, Math.floor((now.getTime() - captured) / DAY_MS));
    if (days === 0) return "Cached, less than a day old";
    return `Cached, ${days} ${days === 1 ? "day" : "days"} old`;
  }
  // A data file Layover downloaded says "downloaded"; a publisher's own date says "released".
  const date = label.data_date ? shortDate(label.data_date.slice(0, 10)) : null;
  if (date) {
    return label.date_kind === "downloaded"
      ? `Cached, downloaded ${date}`
      : `Cached, data released ${date}`;
  }
  return "Cached, age not known";
}

// "From a web search, not checked by Layover, retrieved 18 Nov 2026" (decision 0017). A missing or
// unparseable retrieval time is left out, never invented.
function webSearchText(label: Label): string {
  const words = "From a web search, not checked by Layover";
  const time = label.captured_at ? new Date(label.captured_at) : null;
  if (!time || Number.isNaN(time.getTime())) return words;
  return `${words}, retrieved ${shortDate(time.toISOString().slice(0, 10))}`;
}

// Live and Cached use normal text colours with different dot shapes. Fallback and Unavailable use
// the warning colour with their own shapes. Web search (decision 0017) has a globe and its own
// words. The words always name the state.
export function SourceLabel({
  label,
  now: given,
  touch = false,
  tight = false,
}: {
  label: Label;
  now?: Date;
  // The source link gets a 44 px target, with real room: no negative margin, so no two targets overlap (a row in the trip panel, #365).
  touch?: boolean;
  // With `touch`: the link's 44 px box is drawn over 10 px of the space above and below, so the row
  // takes 24 px but the target stays 44 px. The caller leaves 20 px between rows (`SourceLabels`).
  tight?: boolean;
}) {
  // The `now` prop wins, then the page's TimeProvider, then the clock.
  const time = useTime();
  const now = given ?? time.now ?? new Date();
  let text: string;
  let icon: React.ReactNode;
  let colour: string;
  switch (label.status) {
    case "live":
      text = "Live";
      icon = LIVE_MARK;
      colour = "text-status-live";
      break;
    case "cached":
      text = cachedText(label, now);
      icon = CACHED_MARK;
      colour = "text-status-cached";
      break;
    case "fallback":
      text = "Fallback";
      icon = <TriangleAlert className="mt-0.5 size-3 shrink-0" aria-hidden="true" />;
      colour = "text-status-warning";
      break;
    case "unavailable":
      text = "Unavailable";
      icon = <OctagonAlert className="mt-0.5 size-3 shrink-0" aria-hidden="true" />;
      colour = "text-status-warning";
      break;
    case "web_search":
      text = webSearchText(label);
      icon = <Globe className="mt-0.5 size-3 shrink-0" aria-hidden="true" />;
      colour = "text-text-primary";
      break;
  }
  if (time.asOf && (label.status === "live" || label.status === "cached")) {
    text = `${text}, as of ${shortDate(now.toISOString().slice(0, 10))}`;
  }
  // The source name links to the provider's page when the label has an http(s) address.
  const href = httpUrl(label.source_url);
  return (
    // The dot sits on the status's first line (items-start inside). In a touch row the source link is
    // a 44 px box with its words in the middle, so the status is centred on it too: from the top, it
    // would sit 14 px above the source name.
    <span
      className={`inline-flex flex-nowrap gap-x-1.5 text-xs ${touch ? "items-center" : "items-start"}`}
    >
      <span className={`inline-flex min-h-6 items-start gap-1 py-1 ${colour}`}>
        {icon}
        <span>{text}</span>
      </span>
      {href ? (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className={
            touch
              ? `text-text-link inline-flex min-h-11 items-center underline ${tight ? "-my-2.5" : ""}`
              : "text-text-link inline-flex min-h-6 items-center underline"
          }
        >
          {label.source}
        </a>
      ) : (
        <span className="text-text-secondary">{label.source}</span>
      )}
    </span>
  );
}

// "Source: Not known": the one wording for a value or widget with no source label. Layover shows
// no value without a label, so a missing label says so (decision 0011 rule 2).
export function SourceNotKnown({ as: Tag = "span" }: { as?: "span" | "p" }) {
  return <Tag className="text-text-secondary text-xs">Source: Not known</Tag>;
}
