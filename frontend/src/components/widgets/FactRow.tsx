"use client";

import { ChevronDown, CircleAlert } from "lucide-react";
import { useContext, useId, useState } from "react";

import type { components } from "@/lib/api/schema";

import { HIDE_WIDGET_TITLE } from "@/components/trip/FoldedStrip";

import { AnchorContext, RetryButton, RetryContext } from "./FactContext";
import { useLoadingRole } from "./InChatLog";
import { NotKnownValue } from "./NotKnown";
import { SourceLabel, SourceNotKnown } from "./SourceLabel";
import { Skeleton, SourceBars, TextBar } from "./WidgetParts";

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

// A row's source labels: every label the widget carries, or "Source: Not known" when it has none
// (the same rule the card's footer follows). Links inside a row are 44 px tall (#365).
export function RowSources({ labels, nameOnly }: { labels: Label[]; nameOnly?: boolean }) {
  if (labels.length === 0) return <SourceNotKnown />;
  return (
    <>
      {labels.map((label, index) => (
        <SourceLabel key={`${label.source}-${index}`} label={label} nameOnly={nameOnly} touch />
      ))}
    </>
  );
}

// One line of a loading row's detail: plain text, a small line, a row of texts side by side, or a
// source label.
export type LoadingLine =
  | string
  | { small: string }
  | { row: string[] }
  | { source: [status: string, name: string, link?: "link"] }
  | { group: LoadingLine[] };

export type LoadingShape = {
  detail?: LoadingLine[];
  figure?: string;
  // A small line under the source labels (the advice row's "Layover’s copy").
  sourceNote?: string;
  sources?: [status: string, name: string, link?: "link"][];
  // The rest of the label, where the filled row's label is longer (a weather row names its months).
  labelRest?: string;
  // Lines of the paragraph under the row (the `extra`), and a 44 px link under it when true.
  // `extraBold` is its opening words that the filled row draws in bold, which are wider (#455).
  extraBold?: string;
  extra?: string;
  link?: boolean;
};

function LoadingDetailLine({ line }: { line: LoadingLine }) {
  if (typeof line === "string") {
    return (
      <div>
        <TextBar>{line}</TextBar>
      </div>
    );
  }
  if ("small" in line) {
    return (
      <div className="text-xs">
        <TextBar>{line.small}</TextBar>
      </div>
    );
  }
  if ("row" in line) {
    return (
      <div className="flex flex-wrap gap-x-3">
        {line.row.map((text) => (
          <span key={text}>
            <TextBar>{text}</TextBar>
          </span>
        ))}
      </div>
    );
  }
  if ("group" in line) {
    return (
      <div className="flex flex-col gap-0.5">
        {line.group.map((inner, index) => (
          <LoadingDetailLine key={index} line={inner} />
        ))}
      </div>
    );
  }
  return (
    <SourceBars status={line.source[0]} name={line.source[1]} link={line.source[2] === "link"} />
  );
}

function LoadingDetail({ lines }: { lines: LoadingLine[] }) {
  return (
    <div className="flex flex-col gap-0.5">
      {lines.map((line, index) => (
        <LoadingDetailLine key={index} line={line} />
      ))}
    </div>
  );
}

// The rest of a loading row's label, as a bar the length of the words.
function LabelRest({ placeholder }: { placeholder: LoadingShape }) {
  if (!placeholder.labelRest) return null;
  return (
    <>
      {" "}
      <TextBar>{placeholder.labelRest}</TextBar>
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
  loading = false,
  placeholder,
  holdShape = false,
}: {
  label: React.ReactNode;
  detail?: React.ReactNode;
  figure: React.ReactNode | null;
  source: React.ReactNode;
  extra?: React.ReactNode;
  more?: React.ReactNode;
  // The row is still loading: the label stays, the figure and source are placeholders, each the
  // height of what replaces it (a 28 px figure line, a source label of the usual length), so the row does not move
  // when it fills (#324). A source that is a link is 44 px tall in a row; no source label in the
  // contract's samples has an address yet. A loading row has no `extra` or `more`, but keeps the
  // place of the "Show details" button.
  loading?: boolean;
  // What the filled row has, so a loading row can reserve it: the lines of its detail, its figure,
  // its source labels (status and name) and an `extra` paragraph. The strings only give the bars
  // their length (see `TextBar`); they follow the typical filled row of the widget, and a row with
  // more or fewer lines than that still moves a little.
  placeholder?: LoadingShape;
  // The row has its answer, but less of it than the loading row held room for: it keeps that room
  // (the label's second line, the detail's lines and the "Show details" line), so it does not
  // shrink (#416).
  holdShape?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const loadingRole = useLoadingRole();
  const labelId = useId();
  const buttonId = useId();
  const moreId = useId();
  const anchor = useContext(AnchorContext);
  return (
    <li
      data-fact-row
      id={anchor}
      // "View" in the chat brings an anchored row into view and focuses it.
      tabIndex={anchor ? -1 : undefined}
      className="border-border-primary flex flex-col gap-2 border-b py-3 first:pt-0 last:border-b-0"
      aria-busy={loading || undefined}
    >
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="flex min-w-0 flex-1 basis-40 flex-col gap-0.5">
          {/* A row that holds the loading row's room stacks an unseen copy of its heading and detail
              under the real ones in one grid cell: the row is as tall as the taller of the two, and
              the spare height is below the words. */}
          <div className={holdShape ? "grid" : "contents"}>
            {holdShape && placeholder ? (
              <div
                className="invisible col-start-1 row-start-1 flex flex-col gap-0.5"
                aria-hidden="true"
              >
                <div className="text-base font-semibold">
                  {label}
                  <LabelRest placeholder={placeholder} />
                </div>
                {placeholder.detail ? (
                  <div className="text-sm">
                    <LoadingDetail lines={placeholder.detail} />
                  </div>
                ) : null}
              </div>
            ) : null}
            <div
              className={
                holdShape ? "col-start-1 row-start-1 flex flex-col gap-0.5 self-start" : "contents"
              }
            >
              <h3 id={labelId} tabIndex={-1} className="scroll-mt-16 text-base font-semibold">
                {label}
                {loading && placeholder ? (
                  <span aria-hidden="true">
                    <LabelRest placeholder={placeholder} />
                  </span>
                ) : null}
              </h3>
              {detail ? (
                <div className="text-text-secondary text-sm">{detail}</div>
              ) : loading ? (
                placeholder?.detail ? (
                  <div className="text-text-secondary text-sm" aria-hidden="true">
                    <LoadingDetail lines={placeholder.detail} />
                  </div>
                ) : (
                  <Skeleton className="my-0.5 h-4 w-40" />
                )
              ) : null}
            </div>
          </div>
        </div>
        <div className="ml-auto flex max-w-full flex-col items-end gap-0.5 text-right">
          <div className="font-display text-xl font-semibold tabular-nums">
            {loading ? (
              <div role={loadingRole}>
                <span className="sr-only">
                  Loading {typeof label === "string" ? label : "this row"}
                </span>
                {placeholder?.figure ? (
                  <span aria-hidden="true">
                    <TextBar>{placeholder.figure}</TextBar>
                  </span>
                ) : (
                  <Skeleton className="h-7 w-20" />
                )}
              </div>
            ) : (
              (figure ?? <NotKnownValue />)
            )}
          </div>
          <div className="flex flex-col items-end gap-0.5">
            {loading ? (
              <>
                {(placeholder?.sources ?? [["Cached", "Travelpayouts"]]).map(
                  ([status, name, link]) => (
                    <SourceBars key={name} status={status} name={name} link={link === "link"} />
                  ),
                )}
                {placeholder?.sourceNote ? (
                  <span className="text-xs" aria-hidden="true">
                    <TextBar>{placeholder.sourceNote}</TextBar>
                  </span>
                ) : null}
              </>
            ) : (
              source
            )}
          </div>
        </div>
      </div>
      {loading ? (
        <>
          {placeholder?.extra ? (
            <p className="text-sm" aria-hidden="true">
              {placeholder.extraBold ? (
                <>
                  <strong>
                    <TextBar>{placeholder.extraBold}</TextBar>
                  </strong>{" "}
                </>
              ) : null}
              <TextBar>{placeholder.extra}</TextBar>
            </p>
          ) : null}
          {placeholder?.link ? <span className="block min-h-11" aria-hidden="true" /> : null}
        </>
      ) : (
        extra
      )}
      <RetryButton describedBy={labelId} />
      {loading || holdShape ? (
        // Where a filled row has its 44 px "Show details" button and the (empty) box its details
        // open in, so the row does not grow when it fills (#324), or shrink when there are no
        // details to open (#416).
        <>
          <span
            className={`inline-flex min-h-11 items-center gap-1 self-start text-sm ${loading ? "" : "invisible"}`}
            aria-hidden="true"
          >
            <TextBar>Show details</TextBar>
            <span className="size-4" />
          </span>
          <div />
        </>
      ) : null}
      {more && !loading ? (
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
            {/* The card inside a row has no "Try again" or anchor of its own: the row has them. */}
            <RetryContext value={null}>
              <AnchorContext value={undefined}>{open ? more : null}</AnchorContext>
            </RetryContext>
          </div>
        </>
      ) : null}
    </li>
  );
}
