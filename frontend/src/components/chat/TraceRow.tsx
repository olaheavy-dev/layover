"use client";

import { ChevronDown } from "lucide-react";
import { useId, useState } from "react";

import { SourceLabel } from "@/components/widgets/SourceLabel";

import type { TraceSource } from "./traceSources";

// How many source names the closed row spells out; the rest are in the list behind "Show".
const NAMES_SHOWN = 3;

// What a finished reply checked: "4 checks · Travelpayouts, Open-Meteo, FCDO · Show". It is drawn
// from the source labels of the reply's own widgets (owner, 14 Dec 2026, N3); #185 later makes the
// checks real tool steps. "Show" opens the full list, each source with its own label, so a source
// that was Unavailable says so. A web search is counted apart ("1 web search"), never as a check
// (owner, 14 Dec 2026: "Count it, labelled"), and keeps its own label in the list. With no sources
// the row is not drawn: never "0 checks".
export function TraceRow({
  sources,
  checked = [],
  pending = false,
}: {
  sources: TraceSource[];
  // What was looked up to answer a question about a place, one line each (live replies only).
  checked?: string[];
  // A reply is still being written: a pill in the row's place says so, the same size as the row so
  // the log does not move when the row replaces it (#324). The words are the owner's answer Q2 of
  // 14 Dec 2026; they never name what is being checked.
  pending?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  if (pending) {
    return (
      <div
        role="status"
        className="border-border-primary bg-bg-secondary text-text-secondary self-start rounded-2xl border px-3 py-2 text-sm"
      >
        <span className="inline-flex min-h-11 items-center gap-x-1.5">
          <span
            aria-hidden="true"
            className="bg-highlight motion-ok:animate-[pending-pulse_calc(var(--duration-slow)*4)_var(--easing-default)_infinite] size-2 shrink-0 rounded-full"
          />
          Layover is answering…
        </span>
      </div>
    );
  }
  if (sources.length === 0) return null;
  const searches = sources.filter((source) => source.label.status === "web_search").length;
  const checks = sources.length - searches;
  const counts = [
    checks > 0 ? `${checks} ${checks === 1 ? "check" : "checks"}` : null,
    searches > 0 ? `${searches} ${searches === 1 ? "web search" : "web searches"}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const names = sources.slice(0, NAMES_SHOWN).map((source) => source.name);
  const more = sources.length - names.length;
  return (
    <div className="border-border-primary bg-bg-secondary self-start rounded-2xl border px-3 py-2 text-sm">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        onClick={() => setOpen((value) => !value)}
        className="inline-flex min-h-11 flex-wrap items-center gap-x-1.5 text-left"
      >
        <span aria-hidden="true" className="bg-highlight size-2 shrink-0 rounded-full" />
        <span>{counts}</span>
        <span className="text-text-secondary">
          · {names.join(", ")}
          {more > 0 ? ` and ${more} more` : ""} ·
        </span>
        <span className="inline-flex items-center gap-0.5 font-medium">
          {open ? "Hide" : "Show"}
          <ChevronDown
            className={`size-4 transition-transform duration-(--duration-fast) ${open ? "rotate-180" : ""}`}
            aria-hidden="true"
          />
        </span>
      </button>
      {open ? (
        <ul id={listId} className="flex flex-col gap-1.5 pt-1 pb-1">
          {checked.map((line, index) => (
            <li key={`${index}-${line}`} className="text-text-secondary">
              {line}
            </li>
          ))}
          {sources.map((source) => (
            <li key={source.name}>
              <SourceLabel label={source.label} />
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
