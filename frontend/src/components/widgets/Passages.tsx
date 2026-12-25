import { ChevronDown } from "lucide-react";

import type { components } from "@/lib/api/schema";

import { longDate } from "./format";
import { ErrorNote, frameState } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";
import { ActionLink, httpUrl } from "./WidgetParts";

const TRAVEL_ADVICE_URL = "https://www.gov.uk/foreign-travel-advice";

type Quoted = components["schemas"]["Passages"];
type Passage = NonNullable<Quoted["passages"]>[number];

// The page's date and licence.
function Terms({ passage }: { passage: Passage }) {
  return (
    <p className="text-text-secondary text-sm">
      Updated {longDate(passage.updated_on)}
      {" · "}
      <ActionLink href={passage.licence_url}>{passage.licence}</ActionLink>
    </p>
  );
}

// Where one quote is from, on one line under it: the page, its date and its licence.
function Source({ passage }: { passage: Passage }) {
  return (
    <p className="text-text-secondary text-sm">
      <ActionLink href={passage.url}>
        {passage.source_name}
        <span className="sr-only">: {passage.heading}</span>
      </ActionLink>
      {" · "}
      Updated {longDate(passage.updated_on)}
      {" · "}
      <ActionLink href={passage.licence_url}>{passage.licence}</ActionLink>
    </p>
  );
}

function Quote({ passage }: { passage: Passage }) {
  return (
    <blockquote className="border-border-primary border-l-2 pl-3 text-sm wrap-anywhere whitespace-pre-wrap">
      {passage.text}
    </blockquote>
  );
}

// The passages of each part of the page, in the page's order.
function parts(passages: Passage[]): [string, Passage[]][] {
  const found = new Map<string, Passage[]>();
  for (const passage of passages) {
    const group = passage.group ?? "";
    found.set(group, [...(found.get(group) ?? []), passage]);
  }
  return [...found];
}

// A long page in parts: each heading opens its own text, so nothing is cut and little is shown.
// The server says which are open from the start.
function InParts({ passages }: { passages: Passage[] }) {
  const first = passages[0]!;
  const same = passages.every(
    (passage) => passage.updated_on === first.updated_on && passage.licence === first.licence,
  );
  return (
    <div className="flex flex-col gap-4">
      {same ? <Terms passage={first} /> : null}
      {parts(passages).map(([group, held]) => (
        // A part whose first heading has the part's own name shows it once: the heading that
        // opens it names the part.
        <section key={group} aria-label={group || undefined} className="flex flex-col gap-1">
          {group && held[0]!.heading !== group ? (
            <h4 className="font-semibold wrap-anywhere">{group}</h4>
          ) : null}
          {held.map((passage) => (
            <details key={passage.id} open={passage.open} className="group">
              <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 font-medium focus-visible:outline-2 [&::-webkit-details-marker]:hidden">
                <span
                  className={`min-w-0 wrap-anywhere ${passage.heading === group ? "font-semibold" : ""}`}
                >
                  {passage.heading}
                </span>
                <ChevronDown className="size-4 shrink-0 group-open:rotate-180" aria-hidden="true" />
              </summary>
              <div className="flex flex-col gap-1.5 pb-2">
                <Quote passage={passage} />
                {same ? (
                  <ActionLink href={passage.url} paragraph>
                    {passage.source_name}
                    <span className="sr-only">: {passage.heading}</span>
                  </ActionLink>
                ) : (
                  <Source passage={passage} />
                )}
              </div>
            </details>
          ))}
        </section>
      ))}
    </div>
  );
}

// GOV.UK's advice, under quotes that warn about crime or safety: a guide is written by anyone.
function AdviceLink({ link }: { link: NonNullable<Quoted["advice_link"]> }) {
  return (
    <p className="border-border-primary border-t pt-3 text-sm">
      For official safety advice, see{" "}
      <a
        href={httpUrl(link.url) ?? TRAVEL_ADVICE_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="text-text-link underline"
      >
        GOV.UK&apos;s travel advice{link.country ? ` for ${link.country}` : ""}
      </a>
      .
    </p>
  );
}

// Text from travel advice and guides, word for word, with where it came from and its date.
export function Passages({ widget }: { widget: Quoted }) {
  // Nothing is quoted and the reply's words say why.
  if (widget.hidden) return null;
  let body: React.ReactNode = null;
  const passages = widget.passages ?? [];
  if (widget.state === "error") {
    body = <ErrorNote message="Layover could not read this just now. Nothing is quoted." />;
  } else if (widget.state === "filled" && passages.some((passage) => passage.group)) {
    body = <InParts passages={passages} />;
  } else if (widget.state === "filled") {
    body = (
      <ul className="flex flex-col gap-4">
        {passages.map((passage) => (
          <li key={passage.id} className="flex flex-col gap-1.5">
            <h4 className="font-medium wrap-anywhere">{passage.heading}</h4>
            <Quote passage={passage} />
            <Source passage={passage} />
          </li>
        ))}
      </ul>
    );
  }
  return (
    <WidgetFrame
      title={widget.title ?? widget.place}
      state={frameState(widget.state)}
      sources={widget.sources}
      missing={widget.missing}
      emptyText="Nothing is quoted."
    >
      {body}
      {widget.advice_link ? <AdviceLink link={widget.advice_link} /> : null}
    </WidgetFrame>
  );
}
