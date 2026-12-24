"use client";

import { ChevronRight } from "lucide-react";

import { useChatActions } from "@/components/chat/actions";
import type { components } from "@/lib/api/schema";

import { OPTION, PLAIN } from "./Choices";
import { LoadingBody, Skeleton, TextBar } from "./WidgetParts";
import { WidgetFrame } from "./WidgetFrame";

type Offer = components["schemas"]["PlaceOffer"];

// "Plan this trip around Lisbon?" (step 3, spec 6a.3). Like `choices`, a button sends its label as
// the traveller's message, and both lock once the traveller has written after the question, so an
// old offer is never answered twice. The question names the card and its group of answers.
export function PlaceOffer({ widget }: { widget: Offer }) {
  const actions = useChatActions();
  const { question, yes_label: yes, no_label: no } = widget;
  if (widget.state !== "filled" || !question || !yes || !no) {
    return (
      <WidgetFrame
        title="Choose one"
        state={widget.state === "filled" ? "not_known" : widget.state}
        sources={widget.sources}
        missing={widget.missing}
        skipSourceCheck
        loadingBody={
          <LoadingBody announce="Loading the question" className="flex flex-col gap-2">
            <p className="text-sm">
              <TextBar>Plan this trip around Lisbon?</TextBar>
            </p>
            <Skeleton shape="row" className="w-full" />
            <Skeleton shape="row" className="w-full" />
          </LoadingBody>
        }
      />
    );
  }
  const locked = actions?.locked === true;
  return (
    <WidgetFrame title={question} state="filled" sources={widget.sources} skipSourceCheck>
      <div role="group" aria-label={question} className="flex flex-col gap-2">
        {[yes, no].map((label) => (
          <button
            key={label}
            type="button"
            className={`${OPTION} ${PLAIN}`}
            aria-pressed={locked && actions?.answer === label}
            disabled={locked}
            onClick={actions ? () => actions.send(label) : undefined}
          >
            {label}
            <ChevronRight className="text-text-secondary size-4 flex-none" aria-hidden="true" />
          </button>
        ))}
      </div>
    </WidgetFrame>
  );
}
