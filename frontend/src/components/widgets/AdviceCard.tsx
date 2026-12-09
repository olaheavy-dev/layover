import { ArrowUpRight } from "lucide-react";

import type { components } from "@/lib/api/schema";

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

// Entry advice always links to the FCDO page and shows its update date (decision 0011
// rule 6). The link stays in every state. The widget never judges a destination itself.
export function AdviceCard({ widget }: { widget: Advice }) {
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
        {widget.layover_copy ? <p className="text-sm">{widget.layover_copy}</p> : null}
        {readLink}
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
