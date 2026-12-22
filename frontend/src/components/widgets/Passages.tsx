import type { components } from "@/lib/api/schema";

import { longDate } from "./format";
import { ErrorNote, frameState } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";
import { ActionLink } from "./WidgetParts";

type Quoted = components["schemas"]["Passages"];

// Text from travel advice and guides, word for word, with where it came from and its date.
export function Passages({ widget }: { widget: Quoted }) {
  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = <ErrorNote message="Layover could not read this just now. Nothing is quoted." />;
  } else if (widget.state === "filled") {
    body = (
      <ul className="flex flex-col gap-4">
        {(widget.passages ?? []).map((passage) => (
          <li key={passage.id} className="flex flex-col gap-1.5">
            <h4 className="font-medium">{passage.heading}</h4>
            <blockquote className="border-border-primary border-l-2 pl-3 text-sm">
              {passage.text}
            </blockquote>
            <p className="text-text-secondary text-sm">
              Updated {longDate(passage.updated_on)}
              {" · "}
              <ActionLink href={passage.licence_url}>{passage.licence}</ActionLink>
            </p>
            <ActionLink href={passage.url} paragraph>
              {passage.source_name}
            </ActionLink>
          </li>
        ))}
      </ul>
    );
  }
  return (
    <WidgetFrame
      title={widget.place}
      state={frameState(widget.state)}
      sources={widget.sources}
      missing={widget.missing}
    >
      {body}
    </WidgetFrame>
  );
}
