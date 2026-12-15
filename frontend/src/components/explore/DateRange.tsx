"use client";

import { Calendar } from "lucide-react";
import { useId, useState } from "react";

import { shortDate } from "@/components/widgets/format";
import { DEFAULT_RANGE_DAYS, defaultRange, rangeProblem } from "@/lib/explore";

// The dates Explore looks at. The dates live in the page's URL (`?from=&to=`), so a link from a trip
// carries its dates. With none, the summary says "Next 30 days" (owner's answer to Q5) and the form
// starts at today to today plus 30 days. The inputs are the browser's own date inputs (no package).
// A reversed range can't be sent: Apply is off and the reason is read out.
export function DateRange({
  from,
  to,
  onChange,
  now,
}: {
  from?: string;
  to?: string;
  onChange: (range: { from: string; to: string }) => void;
  // For tests: the clock the default comes from.
  now?: Date;
}) {
  const [open, setOpen] = useState(false);
  const base = defaultRange(now);
  const [draftFrom, setDraftFrom] = useState(from ?? base.from);
  const [draftTo, setDraftTo] = useState(to ?? base.to);
  const problemId = useId();
  const problem = rangeProblem(draftFrom, draftTo);

  const first = from ? shortDate(from) : null;
  const last = to ? shortDate(to) : null;
  const summary = first && last ? `${first} to ${last}` : `Next ${DEFAULT_RANGE_DAYS} days`;

  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => {
          setDraftFrom(from ?? base.from);
          setDraftTo(to ?? base.to);
          setOpen((value) => !value);
        }}
        className="bg-bg-secondary border-border-primary text-text-primary hover:bg-bg-tertiary inline-flex min-h-11 items-center gap-2 self-start rounded-2xl border px-4 text-sm font-medium"
      >
        <Calendar className="size-4 shrink-0" aria-hidden="true" />
        {summary} · Change dates
      </button>
      {open ? (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (problem) return;
            onChange({ from: draftFrom, to: draftTo });
            setOpen(false);
          }}
          className="bg-bg-secondary border-border-primary flex flex-col gap-3 rounded-2xl border p-4"
        >
          <div className="flex flex-wrap gap-3">
            {(
              [
                ["From", draftFrom, setDraftFrom],
                ["To", draftTo, setDraftTo],
              ] as const
            ).map(([label, value, set]) => (
              <label key={label} className="flex flex-col gap-1 text-sm font-medium">
                {label}
                <input
                  type="date"
                  value={value}
                  onChange={(event) => set(event.target.value)}
                  aria-describedby={problem ? problemId : undefined}
                  aria-invalid={problem ? true : undefined}
                  className="border-border-control bg-bg-primary text-text-primary min-h-11 rounded-md border px-3"
                />
              </label>
            ))}
          </div>
          {problem ? (
            <p id={problemId} role="alert" className="text-status-warning text-sm">
              {problem}
            </p>
          ) : null}
          <button
            type="submit"
            disabled={problem !== null}
            className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover inline-flex min-h-11 items-center self-start rounded-full px-5 text-sm font-medium disabled:opacity-60"
          >
            Apply
          </button>
        </form>
      ) : null}
    </div>
  );
}
