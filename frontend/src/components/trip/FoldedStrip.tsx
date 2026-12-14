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
  const summaryId = useId();
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="flex scroll-mt-16 flex-col gap-3">
      <div className="border-border-primary bg-bg-secondary hover:bg-bg-tertiary relative flex min-h-11 items-center gap-3 rounded-2xl border px-4 py-2 transition-colors duration-(--duration-fast) ease-(--easing-studio) has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-(--color-border-focus)">
        {/* The heading holds only the label, so the section is named "Compare"; the button's own
            box is stretched over the whole row (`after:`), so the summary and the action word,
            which sit beside it, are part of the click target but not of its name. */}
        <h2 id={`${id}-title`} tabIndex={-1} className="text-base">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={bodyId}
            aria-describedby={summaryId}
            onClick={() => setOpen((value) => !value)}
            className="font-display text-lg font-semibold after:absolute after:inset-0 after:content-[''] focus-visible:outline-none"
          >
            {label}
          </button>
        </h2>
        <span
          id={summaryId}
          className="text-text-secondary min-w-0 flex-1 truncate text-sm font-normal"
        >
          {summary}
        </span>
        <span
          aria-hidden="true"
          className="text-text-link inline-flex shrink-0 items-center gap-1 text-sm font-medium"
        >
          {open ? "Hide" : action}
          <ChevronDown
            className={`size-4 motion-safe:transition-transform ${open ? "rotate-180" : ""}`}
          />
        </span>
      </div>
      <div id={bodyId} hidden={!open}>
        {open ? children : null}
      </div>
    </section>
  );
}
