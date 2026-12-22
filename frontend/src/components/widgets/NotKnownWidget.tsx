import type { components } from "@/lib/api/schema";

import { NOT_KNOWN_TEXT } from "./NotKnown";
import { WidgetFrame } from "./WidgetFrame";
import { ActionLink, NOTICE_PILL } from "./WidgetParts";

type NotKnownContract = components["schemas"]["NotKnown"];

// The standalone "Not known" answer: why, and what Layover can do instead. Each
// row comes from the contract; a row it does not give is left out, never filled in.
export function NotKnownWidget({ widget }: { widget: NotKnownContract }) {
  const rows = [
    { name: "Why", value: widget.reason },
    { name: "What Layover can do", value: widget.instead },
  ].filter((row) => row.value);
  return (
    <WidgetFrame
      title={widget.missing ?? "Not known"}
      state={widget.state === "loading" ? "loading" : "filled"}
      sources={widget.sources}
      skipSourceCheck
      notice={<p className={NOTICE_PILL}>{NOT_KNOWN_TEXT}</p>}
    >
      {rows.length > 0 && (
        <dl className="flex flex-col gap-3 text-sm sm:grid sm:grid-cols-[auto_1fr] sm:gap-x-6 sm:gap-y-2">
          {rows.map((row) => (
            <div key={row.name} className="flex flex-col sm:contents">
              <dt className="text-text-secondary">{row.name}</dt>
              <dd>{row.value}</dd>
            </div>
          ))}
        </dl>
      )}
      <ActionLink href={widget.link} paragraph>
        Read the official travel advice
      </ActionLink>
    </WidgetFrame>
  );
}
