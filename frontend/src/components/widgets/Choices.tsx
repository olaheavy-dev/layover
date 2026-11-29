import { ChevronRight } from "lucide-react";

import type { components } from "@/lib/api/schema";

import { WidgetFrame } from "./WidgetFrame";

type ChoicesContract = components["schemas"]["Choices"];

const OPTION =
  "border-border-control bg-bg-primary text-text-primary hover:bg-bg-tertiary hover:border-accent-primary aria-pressed:border-accent-primary aria-pressed:bg-bg-tertiary flex min-h-11 w-full items-center justify-between gap-2 rounded-md border px-3 text-start text-sm focus-visible:outline-2";

// "Which one?": the options the source offered, such as the matching airports. The buttons do
// nothing yet: the chat wires them up in a later task (build step 2). Nothing is searched until
// one is picked, and Layover adds no option of its own (journey board, "Several airports").
export function Choices({ widget }: { widget: ChoicesContract }) {
  const options = widget.options ?? [];
  const question = widget.question ?? "Which one do you mean?";
  return (
    <WidgetFrame
      title="Choose one"
      state={widget.state}
      sources={widget.sources}
      missing={widget.missing}
    >
      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium" id="choices-question">
          {question}
        </p>
        <div role="group" aria-labelledby="choices-question" className="flex flex-col gap-2">
          {options.map((option) => (
            <button
              key={option.value}
              type="button"
              className={OPTION}
              aria-pressed={widget.chosen === option.value}
            >
              {option.label}
              <ChevronRight className="text-text-secondary size-4 flex-none" aria-hidden="true" />
            </button>
          ))}
        </div>
        <p className="text-text-secondary text-sm">Nothing is searched until you pick one.</p>
      </div>
    </WidgetFrame>
  );
}
