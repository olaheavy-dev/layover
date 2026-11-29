import { ChevronRight } from "lucide-react";
import { useId } from "react";

import type { components } from "@/lib/api/schema";

import { Skeleton } from "./WidgetParts";
import { WidgetFrame } from "./WidgetFrame";

type ChoicesContract = components["schemas"]["Choices"];

const OPTION =
  "border-border-control bg-bg-primary text-text-primary enabled:hover:bg-bg-tertiary enabled:hover:border-accent-primary aria-pressed:border-accent-primary aria-pressed:bg-bg-tertiary flex min-h-11 w-full items-center justify-between gap-2 rounded-md border px-3 text-start text-sm focus-visible:outline-2 aria-pressed:border-2 disabled:cursor-default disabled:not-aria-pressed:opacity-60";

// "Which one?": every option comes from the source's data (an airport, or a group the dataset
// gives), never one Layover typed. The buttons do nothing yet: the chat wires them up in a later
// task (build step 2). A pick is sent as the traveller's message and the buttons are then
// disabled; until then nothing is searched, and the traveller can type their own answer instead.
export function Choices({ widget }: { widget: ChoicesContract }) {
  const questionId = useId();
  const options = widget.options ?? [];
  const picked = widget.chosen != null;
  if (widget.state === "loading") {
    return (
      <WidgetFrame title="Choose one" state="filled" sources={widget.sources}>
        <div className="flex flex-col gap-2" role="status">
          <span className="sr-only">Layover is looking up the airports</span>
          {[0, 1, 2].map((n) => (
            <Skeleton key={n} className="h-11 w-full rounded-md" />
          ))}
        </div>
      </WidgetFrame>
    );
  }
  return (
    <WidgetFrame
      title="Choose one"
      state={widget.state}
      sources={widget.sources}
      missing={widget.missing}
    >
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium" id={questionId}>
          {widget.question}
        </p>
        <div role="group" aria-labelledby={questionId} className="flex flex-col gap-2">
          {options.map((option) => (
            <button
              key={option.value}
              type="button"
              className={OPTION}
              aria-pressed={widget.chosen === option.value}
              disabled={picked}
            >
              {option.label}
              <ChevronRight className="text-text-secondary size-4 flex-none" aria-hidden="true" />
            </button>
          ))}
        </div>
        {picked ? null : (
          <>
            <p className="text-text-secondary text-sm">Nothing is searched until you pick one.</p>
            <p className="text-text-secondary text-sm">Or type your own answer.</p>
          </>
        )}
      </div>
    </WidgetFrame>
  );
}
