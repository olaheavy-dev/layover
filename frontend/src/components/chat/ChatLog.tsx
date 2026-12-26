"use client";

import { RefreshCw, WifiOff } from "lucide-react";
import { useEffect, useRef } from "react";

import { AddToTrip } from "@/components/widgets/AddToTrip";
import { CardSlot } from "@/components/widgets/CardSlot";
import { InChatLog } from "@/components/widgets/InChatLog";
import { Widget } from "@/components/widgets/Widget";
import { ActionButton } from "@/components/widgets/WidgetParts";
import type { ChatFailure, ChatMessage, ChatStatus } from "@/lib/chat/client";

import { ChatActions } from "./actions";
import { TraceRow } from "./TraceRow";
import { traceSources } from "./traceSources";

// The conversation: the traveller's messages on the right, Layover's replies (text and widgets,
// in the order they arrived) on the left. `ChatNow` says what is happening now: Layover answering,
// or a failed reply with "Try again". Copy comes from the boards where they have it
// (screens/chat-lost-connection.html, screens/edge-after-stop.html).
export function ChatLog({
  messages,
  busy,
  onSend,
  focusComposer,
}: {
  messages: ChatMessage[];
  busy: boolean;
  onSend: (text: string) => void;
  focusComposer: () => void;
}) {
  // Only the newest brief can be confirmed or changed; an older one stays as a record.
  const lastBrief = messages.findLastIndex(
    (m) =>
      m.role === "layover" &&
      m.parts.some((p) => p.type === "widget" && p.widget.kind === "brief_summary"),
  );
  // The log is already a live region (`role="log"`), so a loading placeholder in it drops its own
  // `role="status"` and is read once (#378). The trip panel is outside, and keeps it.
  return (
    <InChatLog.Provider value>
      {messages.map((message, index) => {
        if (message.role === "traveller") {
          return (
            <TravellerMessage
              key={message.id}
              text={message.text}
              unsent={message.unsent && !message.mayHaveArrived}
            />
          );
        }
        // The traveller's next message that reached Layover answers this reply's question, if there
        // is one; a message that got no answer (`unsent`) answers nothing, so the buttons stay usable.
        const next = messages.slice(index + 1).find((m) => m.role === "traveller" && !m.unsent);
        const answer = next && next.role === "traveller" ? next.text : null;
        return (
          <ChatActions
            key={message.id}
            value={{
              send: onSend,
              locked: busy || answer !== null,
              answer,
              focusComposer,
              superseded: index < lastBrief,
            }}
          >
            {/* The newest reply is still being written while Layover is busy: no trace row yet. */}
            <LayoverMessage
              seq={message.seq}
              parts={message.parts}
              checks={message.checks}
              finished={!(busy && index === messages.length - 1)}
            />
          </ChatActions>
        );
      })}
    </InChatLog.Provider>
  );
}

// What is happening now, below the log: Layover answering, or why the last reply failed, with a
// way to send it again.
export function ChatNow({
  status,
  failure,
  onRetry,
}: {
  status: ChatStatus;
  failure: ChatFailure | null;
  onRetry: () => void;
}) {
  if (status === "sending" || status === "streaming") {
    return <TraceRow sources={[]} pending />;
  }
  if (status === "error" && failure) return <FailureNotice failure={failure} onRetry={onRetry} />;
  return null;
}

function TravellerMessage({ text, unsent }: { text: string; unsent?: boolean }) {
  return (
    <div className="bg-bg-tertiary flex max-w-[85%] flex-col gap-1 self-end rounded-md px-3 py-2">
      <p className="text-sm whitespace-pre-wrap">{text}</p>
      {unsent ? (
        <p className="text-text-secondary inline-flex items-center gap-1 text-xs">
          <WifiOff className="size-3" aria-hidden="true" />
          Not sent
        </p>
      ) : null}
    </div>
  );
}

function LayoverMessage({
  seq,
  parts,
  checks,
  finished,
}: {
  seq?: number;
  checks?: string[];
  parts: Extract<ChatMessage, { role: "layover" }>["parts"];
  finished: boolean;
}) {
  // A widget's index in the saved message counts the widgets only, in the order they arrived.
  const indexOf = (id: string) =>
    parts.filter((part) => part.type === "widget").findIndex((part) => part.id === id);
  const sources = finished
    ? traceSources(parts.flatMap((part) => (part.type === "widget" ? [part.widget] : [])))
    : [];
  return (
    // The chat stops at the start of a reply taller than itself (ChatColumn).
    <div data-reply className="flex flex-col gap-2 self-stretch">
      <span className="text-text-secondary text-xs font-medium">Layover</span>
      <TraceRow sources={sources} checked={checks} />
      {parts.map((part) =>
        part.type === "text" ? (
          <p key={part.id} className="text-sm whitespace-pre-wrap">
            {part.text}
          </p>
        ) : part.widget.kind === "web_results" ? (
          // Web results are never added to the trip (decision 0011; boards: chat-web-results.html).
          <div key={part.id} className="flex flex-col gap-2">
            <Widget widget={part.widget} />
            <p className="text-text-secondary text-sm">
              Web results stay in the chat. They are not added to your trip.
            </p>
          </div>
        ) : (
          // A side answer on a working trip with a chosen place can be added to it: the button
          // sits inside the card, above its source footer (a reply still being written has no
          // position yet, so no button).
          <CardSlot
            key={part.id}
            value={
              <AddToTrip
                seq={finished ? seq : undefined}
                index={indexOf(part.id)}
                widget={part.widget}
              />
            }
          >
            <Widget widget={part.widget} />
          </CardSlot>
        ),
      )}
    </div>
  );
}

function FailureNotice({ failure, onRetry }: { failure: ChatFailure; onRetry: () => void }) {
  const notSent = failure === "lost" || failure === "refused";
  const notice = useRef<HTMLDivElement>(null);
  const shown = useRef(false);
  // Each time the notice is, or becomes, not held at the foot (a short window, or one turned short),
  // it is brought into view once: its button at the foot of the view, which can be smaller than the
  // notice. A notice behind the phone's Trip tab has no size until the chat is opened, so it waits.
  useEffect(() => {
    const element = notice.current;
    if (!element) return;
    let frame = 0;
    const look = () => {
      cancelAnimationFrame(frame);
      // After the chat has made its own move, and put its place back.
      frame = requestAnimationFrame(() => {
        // Held at the foot it is in view anyway, and owes a move when it next is not.
        if (getComputedStyle(element).position === "sticky") {
          shown.current = false;
          return;
        }
        // jsdom gives no element a size.
        if (shown.current || element.clientHeight === 0) return;
        shown.current = true;
        element.scrollIntoView({ block: "end" });
      });
    };
    look();
    // A change of the window's height alone does not resize the notice.
    window.addEventListener("resize", look);
    const observer = typeof ResizeObserver === "undefined" ? undefined : new ResizeObserver(look);
    observer?.observe(element);
    return () => {
      window.removeEventListener("resize", look);
      observer?.disconnect();
      cancelAnimationFrame(frame);
    };
  }, []);
  return (
    // With room, held at the foot of the chat's view, so a partial answer never looks complete,
    // wherever the chat is scrolled. In a short window it would hide the answer and itself.
    <div
      ref={notice}
      data-failure
      role={failure === "stopped" ? "status" : "alert"}
      className="border-border-primary bg-bg-primary roomy:sticky bottom-0 z-10 flex gap-2 rounded-md border p-3 text-sm"
    >
      {failure === "lost" ? (
        <WifiOff className="mt-0.5 size-4 flex-none" aria-hidden="true" />
      ) : null}
      <div className="flex flex-col gap-2">
        {failure === "lost" ? (
          <p>
            <strong>Lost connection.</strong> Your message may not have been sent. You can try
            again.
          </p>
        ) : null}
        {failure === "refused" ? (
          <p>Layover could not take your message just now, so it was not sent.</p>
        ) : null}
        {notSent ? <p className="text-text-secondary">Your text is kept above.</p> : null}
        {failure === "unfinished" ? <p>Layover could not finish this answer.</p> : null}
        {failure === "stopped" ? <p>You stopped this answer.</p> : null}
        <div>
          <ActionButton
            variant="secondary"
            icon={<RefreshCw className="size-4" aria-hidden="true" />}
            onClick={onRetry}
          >
            {failure === "stopped" ? "Ask again" : "Try again"}
          </ActionButton>
        </div>
      </div>
    </div>
  );
}
