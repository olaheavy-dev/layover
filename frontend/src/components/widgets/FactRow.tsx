"use client";

import { ChevronDown, CircleAlert } from "lucide-react";
import { useId, useState } from "react";

import type { components } from "@/lib/api/schema";

import { HIDE_WIDGET_TITLE } from "@/components/trip/FoldedStrip";

import { NotKnownValue } from "./NotKnown";
import { SourceLabel, SourceNotKnown } from "./SourceLabel";

type Label = components["schemas"]["SourceLabel"];

// "Unavailable" for a row whose value could not be checked (decision 0011 rule 2): words and an
// icon, in the same warning colour the cards use.
export function UnavailableFigure() {
  return (
    <span className="text-status-warning inline-flex items-center gap-1.5 font-sans text-sm font-medium">
      <CircleAlert className="size-4" aria-hidden="true" />
      <span>Unavailable</span>
    </span>
  );
}

// The placeholder for a row still loading, with its name for a screen reader.
export function LoadingFigure({ name }: { name: string }) {
  return (
    <span role="status" className="inline-flex">
      <span className="sr-only">Loading {name}</span>
      <span className="bg-bg-tertiary h-5 w-16 rounded-sm" aria-hidden="true" />
    </span>
  );
}

// A row's source labels: every label the widget carries, or "Source: Not known" when it has none
// (the same rule the card's footer follows). Links inside a row are 44 px tall (#365).
export function RowSources({ labels }: { labels: Label[] }) {
  if (labels.length === 0) return <SourceNotKnown />;
  return (
    <>
      {labels.map((label, index) => (
        <SourceLabel key={`${label.source}-${index}`} label={label} touch />
      ))}
    </>
  );
}

// One fact of the trip panel (Page 2 render): the label and its detail on the left, the figure in
// serif with tabular numerals and its source on the right. `figure={null}` is a missing value and
// says "Not known", never zero (decision 0011 rule 4). `extra` is for what must stay in view
// under the row (a link, a budget sentence). `more` is the widget's full card, opened in place
// by the details button, so nothing the card shows is lost (owner's answer to Question P2).
export function FactRow({
  label,
  detail,
  figure,
  source,
  extra,
  more,
}: {
  label: React.ReactNode;
  detail?: React.ReactNode;
  figure: React.ReactNode | null;
  source: React.ReactNode;
  extra?: React.ReactNode;
  more?: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const labelId = useId();
  const buttonId = useId();
  const moreId = useId();
  return (
    <li
      data-fact-row
      className="border-border-primary flex flex-col gap-2 border-b py-3 first:pt-0 last:border-b-0"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="flex min-w-0 flex-1 basis-40 flex-col gap-0.5">
          <h3 id={labelId} className="text-base font-semibold">
            {label}
          </h3>
          {detail ? <div className="text-text-secondary text-sm">{detail}</div> : null}
        </div>
        <div className="ml-auto flex max-w-full flex-col items-end gap-0.5 text-right">
          <div className="font-display text-xl font-semibold tabular-nums">
            {figure ?? <NotKnownValue />}
          </div>
          <div className="flex flex-col items-end gap-0.5">{source}</div>
        </div>
      </div>
      {extra}
      {more ? (
        <>
          <button
            type="button"
            id={buttonId}
            aria-labelledby={`${buttonId} ${labelId}`}
            aria-expanded={open}
            aria-controls={moreId}
            onClick={() => setOpen((value) => !value)}
            className="text-text-link inline-flex min-h-11 min-w-11 items-center gap-1 self-start text-sm underline focus-visible:outline-2"
          >
            <span>{open ? "Hide details" : "Show details"}</span>
            <ChevronDown
              className={`size-4 transition-transform duration-(--duration-fast) ease-(--easing-studio) motion-reduce:transition-none ${open ? "rotate-180" : ""}`}
              aria-hidden="true"
            />
          </button>
          <div id={moreId} className={HIDE_WIDGET_TITLE}>
            {open ? more : null}
          </div>
        </>
      ) : null}
    </li>
  );
}
