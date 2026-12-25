"use client";

import { ChevronRight } from "lucide-react";
import { useId } from "react";

import { useChatActions } from "@/components/chat/actions";

import type { components } from "@/lib/api/schema";

import { ActionLink, LoadingBody, Skeleton, TextBar } from "./WidgetParts";
import { WidgetFrame } from "./WidgetFrame";

type ChoicesContract = components["schemas"]["Choices"];

export const OPTION =
  "bg-bg-primary text-text-primary enabled:hover:bg-bg-tertiary enabled:hover:border-accent-primary aria-pressed:border-accent-primary aria-pressed:bg-bg-tertiary flex min-h-11 w-full items-center justify-between gap-2 rounded-choice border px-3.5 text-start text-sm focus-visible:outline-2 aria-pressed:border-2 disabled:cursor-default disabled:not-aria-pressed:opacity-60 motion-ok:transition-colors motion-ok:duration-200";
// A group option ("Any London airport", a `city_group` departure) has a stronger border and a lift.
// It is marked by its kind, never by its place in the list: a list of single airports has no group,
// and none of them is singled out.
const GROUP = "border-text-secondary dark:border-text-primary shadow-sm";
export const PLAIN = "border-border-control";

// "Which one?": every option comes from cited data (an airport, or a group from a cited source),
// never one typed by hand. In the chat, a pick is sent as the traveller's message (its label), and
// once the traveller has written after the question the buttons are disabled, so an older pick is
// never sent twice; the pressed one is the option they picked, if their answer was one. Until then
// nothing is searched, and the traveller can type their own answer instead (owner, D2: no
// "Somewhere else" button on this widget). Outside the chat the buttons send nothing.
export function Choices({ widget }: { widget: ChoicesContract }) {
  const questionId = useId();
  const actions = useChatActions();
  const options = widget.options ?? [];
  const answered = actions?.locked && actions.answer !== null;
  const pressed = (option: { value: string; label: string }) =>
    widget.chosen != null
      ? widget.chosen === option.value
      : answered === true && actions?.answer === option.label;
  const picked = widget.chosen != null || answered === true;
  // A question about places: nothing is about to be searched, and the list is from Wikidata.
  const places = widget.sets_place === true || options.some((option) => option.place);
  const disabled = picked || actions?.locked === true;
  return (
    <WidgetFrame
      title="Choose one"
      state={widget.state}
      sources={widget.sources}
      skipSourceCheck
      loadingFooter={{ sources: [["Cached", places ? "Wikidata" : "OurAirports"]] }}
      missing={widget.missing}
      loadingBody={
        // A typical question: the question, six options, and the two lines under them (#393).
        <LoadingBody announce="Layover is looking up the choices" className="flex flex-col gap-3">
          <p className="text-sm font-medium">
            <TextBar>
              {places
                ? "Which Barcelona should this trip be about?"
                : "Which London airport would you fly from?"}
            </TextBar>
          </p>
          <div className="flex flex-col gap-2">
            {[0, 1, 2, 3, 4, 5].map((n) => (
              <Skeleton key={n} shape="row" className="w-full" />
            ))}
          </div>
          {places ? null : (
            <p className="text-sm">
              <TextBar>Nothing is searched until you pick one.</TextBar>
            </p>
          )}
          <p className="text-sm">
            <TextBar>Or type your own answer.</TextBar>
          </p>
        </LoadingBody>
      }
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
              className={`${OPTION} ${option.departure?.kind === "city_group" ? GROUP : PLAIN}`}
              aria-pressed={pressed(option)}
              disabled={disabled}
              onClick={actions ? () => actions.send(option.label) : undefined}
            >
              {option.label}
              <ChevronRight className="text-text-secondary size-4 flex-none" aria-hidden="true" />
            </button>
          ))}
        </div>
        {picked ? null : (
          <>
            {places ? null : (
              <p className="text-text-secondary text-sm">Nothing is searched until you pick one.</p>
            )}
            <p className="text-text-secondary text-sm">Or type your own answer.</p>
          </>
        )}
        {widget.link ? (
          <ActionLink href={widget.link} paragraph>
            Read the official travel advice
          </ActionLink>
        ) : null}
      </div>
    </WidgetFrame>
  );
}
