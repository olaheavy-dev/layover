"use client";

import { ChevronDown } from "lucide-react";
import { useId, useState } from "react";

// A slim row that folds a long section away (Page 2 review: the Brief and Compare strips). It is
// the section itself: the heading holds the disclosure button, so the section index can still
// focus `#{id}-title`. Opening shows the full widget with all its actions; closed, only the label,
// a one-line summary and the action word show. Docs:
// https://www.w3.org/WAI/ARIA/apg/patterns/accordion/
export function FoldedStrip({
  id,
  label,
  summary,
  action,
  children,
}: {
  id: string;
  label: string;
  summary: string;
  action: "Edit" | "Show";
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const bodyId = useId();
  const labelId = useId();
  const summaryId = useId();
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="flex scroll-mt-16 flex-col gap-3">
      <h2 id={`${id}-title`} tabIndex={-1} className="text-base">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={bodyId}
          // The name is the label alone, so the section's heading is named "Compare", not
          // "Compare Compared 3 places"; the summary is read as the description.
          aria-labelledby={labelId}
          aria-describedby={summaryId}
          onClick={() => setOpen((value) => !value)}
          className="border-border-primary bg-bg-secondary hover:bg-bg-tertiary flex min-h-11 w-full items-center gap-3 rounded-2xl border px-4 py-2 text-left transition-colors duration-(--duration-fast) ease-(--easing-studio)"
        >
          <span id={labelId} className="font-display text-lg font-semibold">
            {label}
          </span>
          <span
            id={summaryId}
            className="text-text-secondary min-w-0 flex-1 truncate text-sm font-normal"
          >
            {summary}
          </span>
          <span className="text-text-link inline-flex shrink-0 items-center gap-1 text-sm font-medium">
            {open ? "Hide" : action}
            <ChevronDown
              className={`size-4 motion-safe:transition-transform ${open ? "rotate-180" : ""}`}
              aria-hidden="true"
            />
          </span>
        </button>
      </h2>
      <div id={bodyId} hidden={!open}>
        {open ? children : null}
      </div>
    </section>
  );
}
