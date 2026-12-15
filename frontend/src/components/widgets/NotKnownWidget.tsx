import type { components } from "@/lib/api/schema";

import { NotKnownValue } from "./NotKnown";
import { WidgetFrame } from "./WidgetFrame";
import { NOTICE_PILL } from "./WidgetParts";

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
      notice={
        <p className={NOTICE_PILL}>
          <NotKnownValue />
        </p>
      }
    >
      {rows.length > 0 && (
        <dl className="flex flex-col gap-3 text-sm">
          {rows.map((row) => (
            <div key={row.name}>
              <dt className="text-text-secondary text-xs font-medium tracking-wide uppercase">
                {row.name}
              </dt>
              <dd>{row.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </WidgetFrame>
  );
}
