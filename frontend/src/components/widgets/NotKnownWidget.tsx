import type { components } from "@/lib/api/schema";

import { NotKnownValue } from "./NotKnown";
import { WidgetFrame } from "./WidgetFrame";

type NotKnownContract = components["schemas"]["NotKnown"];

// The standalone "Not known" answer: what is missing, why, and what Layover can do instead. Each
// row comes from the contract; a row it does not give is left out, never filled in.
export function NotKnownWidget({ widget }: { widget: NotKnownContract }) {
  const rows = [
    { name: "What is missing", value: widget.missing },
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
        <p className="flex self-start text-sm">
          <NotKnownValue />
        </p>
      }
    >
      <dl className="flex flex-col gap-2 text-sm">
        {rows.map((row) => (
          <div key={row.name}>
            <dt className="text-text-secondary">{row.name}</dt>
            <dd>{row.value}</dd>
          </div>
        ))}
      </dl>
    </WidgetFrame>
  );
}
