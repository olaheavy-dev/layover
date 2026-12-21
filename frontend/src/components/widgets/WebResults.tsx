import { Globe } from "lucide-react";

import type { components } from "@/lib/api/schema";

import { shortDate } from "./format";
import { NotKnown } from "./NotKnown";
import { ErrorNote } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";
import { httpUrl, LoadingBody, NOTICE_PILL, TextBar } from "./WidgetParts";

type Web = components["schemas"]["WebResults"];

const LABEL = "From a web search, not checked by Layover";

// A loading web search keeps the height of a typical filled one: the notice, two results (a title,
// a quote and a line with the site and date) and the footer line (#393). The words only give the
// bars their lengths.
function LoadingResults() {
  return (
    <LoadingBody announce="Loading Web results" className="flex flex-col gap-4">
      <p className={NOTICE_PILL}>
        <span className="size-4" />
        <TextBar>{LABEL}</TextBar>
      </p>
      <ul className="flex flex-col gap-5">
        {(
          [
            [
              "Trams with a pushchair (sample page one)",
              "Fold the pushchair before you board if the tram is busy.",
            ],
            [
              "Getting around with children (sample page two)",
              "Ask the driver where to stand with a pushchair.",
            ],
          ] as [title: string, quote: string][]
        ).map(([title, quote]) => (
          <li key={title} className="flex flex-col gap-1.5 text-sm">
            <p className="font-medium">
              <TextBar>{title}</TextBar>
            </p>
            <blockquote className="border-border-control border-l-2 py-0.5 pl-3">
              <TextBar>{`“${quote}”`}</TextBar>
            </blockquote>
            <p className="text-xs">
              <TextBar>example.org · Retrieved 18 Nov 2026</TextBar>
            </p>
          </li>
        ))}
      </ul>
    </LoadingBody>
  );
}

// Web results: short quotes with links and the retrieval date. They are never Live or Cached
// facts, so they carry their own label, and the widget has no "Add to trip" action (decision 0011
// rules 1 and 2).
export function WebResults({ widget }: { widget: Web }) {
  // A result with no usable http or https link is left out: each result shown has its link.
  const results = (widget.results ?? []).flatMap((result) => {
    const target = httpUrl(result.url);
    return target ? [{ ...result, url: new URL(target) }] : [];
  });
  // Parse the time, then format it in UTC, as the other date helpers do.
  const time = widget.retrieved_at ? new Date(widget.retrieved_at) : null;
  const retrieved =
    time && !Number.isNaN(time.getTime()) ? shortDate(time.toISOString().slice(0, 10)) : null;
  const showFooter = widget.state === "filled" && results.length > 0;
  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = (
      <ErrorNote message="I can’t help with that yet. The web search did not answer just now." />
    );
  } else if (widget.state === "empty" || (widget.state === "filled" && results.length === 0)) {
    body = (
      <p className="text-sm">I can’t help with that yet. The web search found nothing I can use.</p>
    );
  } else if (widget.state === "not_known") {
    body = <NotKnown missing={widget.missing ?? "the web results"} />;
  } else if (widget.state === "filled") {
    body = (
      <div className="flex flex-col gap-4">
        <p className={NOTICE_PILL}>
          <Globe className="size-4" aria-hidden="true" />
          <span>{LABEL}</span>
        </p>
        {retrieved ? null : <NotKnown missing="when these results were retrieved" />}
        <ul className="flex flex-col gap-5">
          {results.map((result, index) => {
            const url = result.url;
            const meta = [url.host, retrieved ? `Retrieved ${retrieved}` : null]
              .filter(Boolean)
              .join(" · ");
            return (
              <li key={`${result.url.href}-${index}`} className="flex flex-col gap-1.5 text-sm">
                <p className="font-medium">
                  <a
                    href={url.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-text-link underline underline-offset-2"
                  >
                    {result.title}
                  </a>
                </p>
                <blockquote className="border-border-control border-l-2 py-0.5 pl-3">
                  “{result.quote}”
                </blockquote>
                {meta ? <p className="text-text-secondary text-xs">{meta}</p> : null}
              </li>
            );
          })}
        </ul>
      </div>
    );
  }
  return (
    <WidgetFrame
      title="Web results"
      state={widget.state === "loading" ? "loading" : "filled"}
      // A failed search has no results, so it carries its Unavailable label (decision 0017 keeps the
      // Web search label for results only). Results name their source in the footer note below.
      sources={widget.state === "error" ? widget.sources : []}
      skipSourceCheck={widget.sources.length > 0}
      loadingBody={<LoadingResults />}
      loadingFooter={{
        note: (
          <>
            <span className="text-xs">
              <TextBar>Retrieved 18 Nov 2026</TextBar>
            </span>
            <span className="text-xs">
              <TextBar>Source: Tavily web search</TextBar>
            </span>
          </>
        ),
      }}
      footerNote={
        showFooter ? (
          <>
            {retrieved ? (
              <span className="text-text-secondary text-xs">Retrieved {retrieved}</span>
            ) : null}
            {widget.sources.map((label, index) => (
              <span key={`${label.source}-${index}`} className="text-text-secondary text-xs">
                Source: {label.source}
              </span>
            ))}
          </>
        ) : undefined
      }
    >
      {body}
    </WidgetFrame>
  );
}
