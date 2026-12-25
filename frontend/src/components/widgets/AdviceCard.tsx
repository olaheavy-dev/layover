import { ArrowUpRight } from "lucide-react";

import type { components } from "@/lib/api/schema";

import { FactRow, RowSources, UnavailableFigure } from "./FactRow";
import { shortDate } from "./format";
import { NotKnown } from "./NotKnown";
import { ErrorNote } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";
import { ActionLink, httpUrl } from "./WidgetParts";

type Advice = components["schemas"]["AdviceCard"];

// The FCDO index, used when the advice's own address is not a usable http(s) address, so the
// advice never shows without an FCDO link (decision 0011 rule 6).
const FCDO_INDEX_URL = "https://www.gov.uk/foreign-travel-advice";

const ICON = <ArrowUpRight className="size-4" aria-hidden="true" />;

// What FCDO advises against, in Layover's fixed lines, chosen by the server from the page's alert
// status. Always above the link.
function Warnings({ lines }: { lines: string[] | null | undefined }) {
  return lines?.map((line) => (
    <p key={line} className="text-text-primary text-sm font-semibold">
      {line}
    </p>
  ));
}

// Entry advice always links to the FCDO page and shows its update date (decision 0011
// rule 6). The link stays in every state. The widget never judges a destination itself.
export function AdviceCard({
  widget,
  variant = "card",
}: {
  widget: Advice;
  variant?: "card" | "row";
}) {
  if (variant === "row") return <AdviceRow widget={widget} />;
  const link = (text: string) => (
    <ActionLink href={httpUrl(widget.fcdo_url) ?? FCDO_INDEX_URL} icon={ICON} paragraph>
      {text}
    </ActionLink>
  );
  const readLink = link(`Read the FCDO advice for ${widget.place}`);
  const updated = widget.updated_on ? shortDate(widget.updated_on) : null;
  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = (
      <ErrorNote message="Layover could not read it just now. The FCDO page is still there.">
        {readLink}
      </ErrorNote>
    );
  } else if (widget.state === "not_known") {
    body = (
      <div className="flex flex-col gap-2">
        <NotKnown missing={widget.missing ?? `FCDO travel advice for ${widget.place}`} />
        {link("Find a country on the FCDO travel advice index")}
      </div>
    );
  } else if (widget.state === "filled") {
    body = (
      <div className="flex flex-col gap-2">
        {widget.title ? (
          <p>
            <strong>{widget.title}</strong>
          </p>
        ) : null}
        {updated ? (
          <p>Updated {updated}</p>
        ) : (
          <NotKnown missing="the date the FCDO last updated this advice" />
        )}
        <Warnings lines={widget.warnings} />
        {widget.layover_copy ? <p className="text-sm">{widget.layover_copy}</p> : null}
        {readLink}
        {widget.has_map ? link("GOV.UK's page also has a map.") : null}
      </div>
    );
  }
  return (
    <WidgetFrame
      title="Travel advice"
      state={widget.state === "error" || widget.state === "not_known" ? "filled" : widget.state}
      sources={widget.sources}
      missing={widget.missing}
      footerNote={
        widget.state === "filled" ? (
          <span className="text-text-secondary text-xs">Layover’s copy</span>
        ) : undefined
      }
    >
      {body}
    </WidgetFrame>
  );
}

// The same advice as one row: the FCDO's title and update date, the link that is always there
// (decision 0011 rule 6) and the full card behind "Show details". The row never judges a place.
function AdviceRow({ widget }: { widget: Advice }) {
  const href = httpUrl(widget.fcdo_url) ?? FCDO_INDEX_URL;
  const link = (text: string) => (
    <ActionLink href={href} icon={ICON} paragraph>
      {text}
    </ActionLink>
  );
  // As in the card's footer: "Layover’s copy" tells the reader the date above is the FCDO's, and
  // the age below is the age of Layover's copy of it.
  const source = (
    <>
      <RowSources labels={widget.sources} />
      {widget.state === "filled" ? (
        <span className="text-text-secondary text-xs">Layover’s copy</span>
      ) : null}
    </>
  );
  const more = <AdviceCard widget={widget} />;
  if (widget.state === "loading") {
    return (
      <FactRow
        label="Travel advice"
        loading
        figure={null}
        source={null}
        placeholder={{
          detail: ["FCDO travel advice: Portugal"],
          figure: "Updated 12 Nov 2026",
          sources: [["Cached", "FCDO, gov.uk", "link"]],
          sourceNote: "Layover’s copy",
          link: true,
        }}
      />
    );
  }
  if (widget.state === "error") {
    return (
      <FactRow
        label="Travel advice"
        detail="Layover could not read it just now. The FCDO page is still there."
        figure={<UnavailableFigure />}
        source={source}
        extra={link(`Read the FCDO advice for ${widget.place}`)}
        more={more}
      />
    );
  }
  if (widget.state === "not_known" || widget.state === "empty") {
    return (
      <FactRow
        label="Travel advice"
        detail={widget.missing ?? `FCDO travel advice for ${widget.place}`}
        figure={null}
        source={source}
        extra={link("Find a country on the FCDO travel advice index")}
        more={more}
      />
    );
  }
  const updated = widget.updated_on ? shortDate(widget.updated_on) : null;
  return (
    <FactRow
      label="Travel advice"
      detail={
        <>
          {widget.title ? <strong className="text-text-primary">{widget.title}</strong> : null}
          {updated ? null : (
            <span className="block">the date the FCDO last updated this advice</span>
          )}
        </>
      }
      figure={updated ? `Updated ${updated}` : null}
      source={source}
      extra={
        <>
          <Warnings lines={widget.warnings} />
          {widget.layover_copy ? <p className="text-sm">{widget.layover_copy}</p> : null}
          {link(`Read the FCDO advice for ${widget.place}`)}
        </>
      }
      more={more}
    />
  );
}
