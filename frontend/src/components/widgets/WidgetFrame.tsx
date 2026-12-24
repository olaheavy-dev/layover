import { CircleAlert } from "lucide-react";
import { useId } from "react";

import type { components } from "@/lib/api/schema";

import { CardSlotOutlet } from "./CardSlot";
import { RetryButton } from "./FactContext";
import { LoadingRegion } from "./InChatLog";
import { NotKnown } from "./NotKnown";
import { SourceLabel, SourceNotKnown } from "./SourceLabel";
import { Skeleton, SourceBars } from "./WidgetParts";

type Label = components["schemas"]["SourceLabel"];
// The states every widget of the generated contract shares.
export type WidgetState = components["schemas"]["AdviceCard"]["state"];

// The card every widget sits in: a title, the body for its state, and the source footer.
// `children` is the filled body. The other states have a shared shape so each widget needn't
// rebuild them.
export function WidgetFrame({
  title,
  kicker,
  state,
  sources,
  missing,
  emptyText = "Nothing to show yet",
  now,
  notice,
  footerNote,
  skipSourceCheck = false,
  loadingBody,
  loadingFooter,
  children,
}: {
  title: string;
  // A short uppercase line above the title, such as "Waiting for your approval".
  kicker?: React.ReactNode;
  state: WidgetState;
  sources: Label[];
  missing?: string | null;
  emptyText?: string;
  now?: Date;
  // A line that stays above the body in every state, such as "Sandbox: no real booking or payment".
  notice?: React.ReactNode;
  // A short fixed label that sits in the footer, on its own line below the source labels.
  footerNote?: React.ReactNode;
  // True when the widget needs no source label (a standalone answer) or names its sources in the
  // footer note itself, so the frame must not add "Source: Not known".
  skipSourceCheck?: boolean;
  // Replaces the two grey bars shown while loading, for a widget with its own placeholder shapes.
  loadingBody?: React.ReactNode;
  // What the filled footer has, so a loading card keeps its height (#393): the source labels as
  // bars (status and name, each a length sample only, never a real label) and a footer note.
  loadingFooter?: { sources?: [status: string, name: string][]; note?: React.ReactNode };
  children?: React.ReactNode;
}) {
  const titleId = useId();
  let body: React.ReactNode;
  switch (state) {
    case "loading":
      body = loadingBody ?? (
        <LoadingRegion className="flex flex-col gap-2">
          <span className="sr-only">Loading {title}</span>
          <Skeleton className="w-2/3" />
          <Skeleton className="w-1/2" />
        </LoadingRegion>
      );
      break;
    case "empty":
      body = <p className="text-text-secondary text-sm">{emptyText}</p>;
      break;
    case "error":
      body = (
        <div className="flex flex-col items-start gap-1.5 text-sm">
          <p className="text-status-warning inline-flex items-center gap-1.5 font-medium">
            <CircleAlert className="size-4" aria-hidden="true" />
            Unavailable
          </p>
          <p>This part of the trip couldn&apos;t load.</p>
        </div>
      );
      break;
    case "not_known":
      body = <NotKnown missing={missing ?? title} />;
      break;
    case "filled":
      body = children;
      break;
  }
  // A filled widget with no source label says so, once, here: no widget keeps its own note.
  const noSource = state === "filled" && sources.length === 0 && !skipSourceCheck;
  return (
    <section
      data-widget
      className="bg-bg-secondary border-border-primary rounded-card flex flex-col gap-3 border p-4 shadow-sm"
      aria-busy={state === "loading"}
    >
      {kicker ? (
        <p className="text-text-secondary -mb-1 text-xs font-medium tracking-wide uppercase">
          {kicker}
        </p>
      ) : null}
      {/* Focusable by script: "Try again" moves focus here (FactContext.tsx). */}
      <h3
        id={titleId}
        data-widget-title
        tabIndex={-1}
        className="font-display scroll-mt-16 text-lg font-semibold"
      >
        {title}
      </h3>
      {notice}
      {body}
      <RetryButton describedBy={titleId} />
      <CardSlotOutlet />
      {state === "loading" && loadingFooter ? (
        <footer className="border-border-primary flex flex-col gap-1 border-t pt-2">
          {loadingFooter.sources ? (
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {loadingFooter.sources.map(([status, name]) => (
                <SourceBars key={name} status={status} name={name} />
              ))}
            </div>
          ) : null}
          {loadingFooter.note ? (
            <div className="flex flex-wrap gap-x-4 gap-y-1" aria-hidden="true">
              {loadingFooter.note}
            </div>
          ) : null}
        </footer>
      ) : sources.length > 0 || footerNote || noSource ? (
        <footer className="border-border-primary flex flex-col gap-1 border-t pt-2">
          {sources.length > 0 || noSource ? (
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {sources.map((label, index) => (
                <SourceLabel key={`${label.source}-${index}`} label={label} now={now} />
              ))}
              {noSource ? <SourceNotKnown /> : null}
            </div>
          ) : null}
          {footerNote ? <div className="flex flex-wrap gap-x-4 gap-y-1">{footerNote}</div> : null}
        </footer>
      ) : null}
    </section>
  );
}
