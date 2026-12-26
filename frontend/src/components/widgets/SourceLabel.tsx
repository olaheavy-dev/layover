"use client";

import { Circle, Contrast, Globe, OctagonAlert, TriangleAlert } from "lucide-react";

import type { components } from "@/lib/api/schema";

import { shortDate } from "./format";
import { AgeTooltip } from "./AgeTooltip";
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

// The age of a Cached value, for its tooltip (decision 0025; decision 0011 rule 2). The age is
// whole days between `captured_at` and `now`, rounded down. With no usable capture time, the
// release date is shown; with neither, no age is invented.
export function cachedAge(label: Label, now: Date): string {
  // An unparseable time, or one further ahead than the skew allowance, is never turned into an
  // age: fall through to the next value.
  const captured = label.captured_at ? new Date(label.captured_at).getTime() : Number.NaN;
  if (!Number.isNaN(captured) && captured <= now.getTime() + CLOCK_SKEW_MS) {
    const days = Math.max(0, Math.floor((now.getTime() - captured) / DAY_MS));
    if (days === 0) return "less than a day old";
    return `${days} ${days === 1 ? "day" : "days"} old`;
  }
  // A data file Layover downloaded says "downloaded"; a publisher's own date says "released".
  const date = label.data_date ? shortDate(label.data_date.slice(0, 10)) : null;
  if (date) {
    return label.date_kind === "downloaded" ? `downloaded ${date}` : `data released ${date}`;
  }
  return "age not known";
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
  nameOnly = false,
}: {
  label: Label;
  now?: Date;
  // The source link gets a 44 px target, with real room: no negative margin, so no two targets overlap (a row in the trip panel, #365).
  touch?: boolean;
  // With `touch`: the link's 44 px box is drawn over 10 px of the space above and below, so the row
  // takes 24 px but the target stays 44 px. The caller leaves 20 px between rows (`SourceLabels`).
  tight?: boolean;
  // The source and its link without a status word, for a row that has no value to call Live or
  // Cached and already says "Unavailable" (owner, 26 Dec 2026).
  nameOnly?: boolean;
}) {
  // The `now` prop wins, then the page's TimeProvider, then the clock.
  const time = useTime();
  const now = given ?? time.now ?? new Date();
  // The words shown, and the text of the tooltip on them (none for most labels).
  let text: string;
  let tip: string | null = null;
  let icon: React.ReactNode;
  let colour: string;
  switch (label.status) {
    case "live":
      text = "Live";
      icon = LIVE_MARK;
      colour = "text-status-live";
      break;
    case "cached":
      text = "Cached";
      tip = cachedAge(label, now);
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
  // A shared trip is frozen: its Live and Cached labels also say the date they are "as of".
  if (time.asOf && (label.status === "live" || label.status === "cached")) {
    const asOf = `as of ${shortDate(now.toISOString().slice(0, 10))}`;
    tip = tip ? `${tip}, ${asOf}` : asOf;
  }
  // The source name links to the provider's page when the label has an http(s) address.
  const href = httpUrl(label.source_url);
  // The status word and the source name start level: each part is a box from the top with the same
  // padding over its first line, so it holds when either one wraps. A 24 px box has 4 px over its
  // 16 px line; a 44 px one has 14 px. A tight row's link is pulled up 10 px, so there the two
  // differ by that much and the words still meet.
  const touchLink = touch && href !== null;
  return (
    // The dot sits on the status's first line (items-start inside).
    <span
      data-source-label
      data-name-only={nameOnly || undefined}
      className="inline-flex flex-nowrap items-start gap-x-1.5 text-xs"
    >
      {nameOnly ? (
        // The word's room is kept, empty, so the row wraps where its loading row did. The word is
        // drawn by CSS into a hidden box, so it is not in the page's text.
        <span aria-hidden="true" className="invisible inline-flex min-h-6 items-start gap-1 py-1">
          <span className="size-3" />
          <span className="before:content-['Live']" />
        </span>
      ) : (
        <span
          className={`inline-flex min-h-6 items-start gap-1 ${touchLink && !tight ? "py-3.5" : "py-1"} ${colour}`}
        >
          {tip ? (
            <AgeTooltip word={text} age={tip}>
              {icon}
            </AgeTooltip>
          ) : (
            <>
              {icon}
              <span>{text}</span>
            </>
          )}
        </span>
      )}
      {href ? (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className={
            touch
              ? `text-text-link inline-flex min-h-11 items-start py-3.5 underline ${tight ? "-my-2.5" : ""}`
              : "text-text-link inline-flex min-h-6 items-start py-1 underline"
          }
        >
          {label.source}
        </a>
      ) : (
        <span className="text-text-secondary inline-flex min-h-6 items-start py-1">
          {label.source}
        </span>
      )}
    </span>
  );
}

// "Source: Not known": the one wording for a value or widget with no source label. Layover shows
// no value without a label, so a missing label says so (decision 0011 rule 2).
export function SourceNotKnown({ as: Tag = "span" }: { as?: "span" | "p" }) {
  return <Tag className="text-text-secondary text-xs">Source: Not known</Tag>;
}
