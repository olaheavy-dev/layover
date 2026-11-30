"use client";

import { CircleCheck, Pencil } from "lucide-react";

import { useChatActions } from "@/components/chat/actions";
import type { components } from "@/lib/api/schema";

import { chipsOf } from "./briefChips";
import { formatMoney } from "./format";
import { PreviewForm } from "./PreviewForm";
import { ActionButton, Actions, CHIP, Chips } from "./WidgetParts";
import { WidgetFrame } from "./WidgetFrame";

type Brief = components["schemas"]["BriefSummary"];

const EYEBROW: Record<string, string> = {
  waiting: "Waiting for your OK",
  editing: "Editing",
  confirmed: "Confirmed",
};

// In the chat, Confirm sends "Confirm" as the traveller's message; the brief agent reads it as the
// OK, and the next brief it sends is the confirmed one. An older brief's Confirm is disabled. The
// Edit buttons are not wired yet: the traveller types the change instead.
export function BriefSummary({ widget }: { widget: Brief }) {
  const actions = useChatActions();
  const briefState = widget.brief_state;
  // Only a filled brief has a state, and the contract requires it then.
  if (widget.state !== "filled" || !briefState) {
    return (
      <WidgetFrame
        title="Your brief"
        state={widget.state === "filled" ? "not_known" : widget.state}
        sources={widget.sources}
        missing={widget.missing}
      />
    );
  }
  const chips = chipsOf(widget);
  const editIcon = <Pencil className="size-4" aria-hidden="true" />;
  return (
    <WidgetFrame
      title="Your brief"
      state={widget.state}
      sources={widget.sources}
      missing={widget.missing}
    >
      <div className="flex flex-col gap-3">
        <p className="text-text-secondary text-xs font-medium tracking-wide uppercase">
          {EYEBROW[briefState]}
        </p>
        {briefState === "confirmed" ? (
          <>
            <Chips label="Your confirmed brief">
              {chips.map((chip) => (
                <li key={chip.key} className={CHIP}>
                  {chip.text}
                </li>
              ))}
            </Chips>
            <p className="text-status-live inline-flex items-center gap-1.5 text-sm">
              <CircleCheck className="size-4" aria-hidden="true" />
              Confirmed by you
            </p>
            <Actions>
              <ActionButton variant="link" icon={editIcon}>
                Edit
              </ActionButton>
            </Actions>
          </>
        ) : (
          <>
            <Chips
              label={
                briefState === "editing"
                  ? "Your brief, editing the budget"
                  : "Your brief, waiting for your OK"
              }
            >
              {chips.map((chip) =>
                briefState === "editing" && chip.key === "budget" ? (
                  <li key={chip.key} className="basis-full">
                    <PreviewForm className="flex flex-col gap-2">
                      <label htmlFor="brief-budget" className="text-sm font-medium">
                        Budget
                      </label>
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          id="brief-budget"
                          type="text"
                          inputMode="decimal"
                          defaultValue={(widget.budget && formatMoney(widget.budget)) || ""}
                          className="border-border-control bg-bg-primary text-text-primary min-h-11 w-40 rounded-md border px-3 text-sm"
                        />
                        <ActionButton variant="primary">Save</ActionButton>
                        <ActionButton variant="link">Cancel</ActionButton>
                      </div>
                      <p className="text-text-secondary text-xs">
                        Press Enter to save. The brief updates before any search starts.
                      </p>
                    </PreviewForm>
                  </li>
                ) : (
                  <li key={chip.key}>
                    <button type="button" className={`${CHIP} gap-1.5`}>
                      {chip.text} <Pencil className="size-3" aria-hidden="true" />
                      <span className="sr-only">(edit)</span>
                    </button>
                  </li>
                ),
              )}
            </Chips>
            {briefState === "waiting" ? (
              <p className="text-text-secondary text-sm">
                Nothing is searched until you confirm. Tap a part to change it.
              </p>
            ) : null}
            <Actions>
              <ActionButton
                variant="primary"
                icon={<CircleCheck className="size-4" aria-hidden="true" />}
                onClick={actions ? () => actions.send("Confirm") : undefined}
                disabled={actions?.locked === true}
              >
                Confirm brief
              </ActionButton>
              {briefState === "waiting" ? (
                <ActionButton variant="secondary" icon={editIcon}>
                  Edit brief
                </ActionButton>
              ) : null}
            </Actions>
          </>
        )}
      </div>
    </WidgetFrame>
  );
}
