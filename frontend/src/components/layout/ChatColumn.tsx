"use client";

import { useEffect, useRef, useState } from "react";

import type { ChatMessage, ChatWidget, TripUpdate } from "@/lib/chat/client";

import { ChatLog, ChatNow } from "@/components/chat/ChatLog";
import { useConnectedChat, type ChatConnection } from "@/components/chat/useConnectedChat";
import { Composer } from "@/components/welcome/Composer";

export type { ChatConnection };

// The chat column of a trip page (Page 2 review): the conversation, and a follow-up composer that
// stays at the bottom. It has no welcome heading and no example prompts: the trip is already open
// beside it (they are on the welcome page, `WelcomeStudio`). `strip` is the phone's trip strip,
// above the message box; `place` names the chosen place in the composer's placeholder.
// The page's one h1 is the trip's name, owned by the page; this column's heading is only for
// screen readers.
export function ChatColumn({
  strip,
  chat,
  place,
  onBriefChange,
  onTripUpdate,
}: {
  strip?: React.ReactNode;
  chat?: ChatConnection;
  place?: string;
  // Told the newest brief the chat shows, whenever it changes, so the trip panel shows the same one.
  onBriefChange?: (brief: BriefWidget) => void;
  // Told when the chat says the trip's place, name or month changed.
  onTripUpdate?: (update: TripUpdate) => void;
}) {
  return chat ? (
    <ConnectedChat
      strip={strip}
      chat={chat}
      place={place}
      onBriefChange={onBriefChange}
      onTripUpdate={onTripUpdate}
    />
  ) : (
    <OfflineChat strip={strip} place={place} />
  );
}

export type BriefWidget = Extract<ChatWidget, { kind: "brief_summary" }>;

// The newest brief a conversation shows (an older one stays in the log as a record).
export function latestBrief(messages: ChatMessage[]): BriefWidget | null {
  for (const message of [...messages].reverse()) {
    if (message.role !== "layover") continue;
    for (const part of [...message.parts].reverse()) {
      if (part.type === "widget" && part.widget.kind === "brief_summary") return part.widget;
    }
  }
  return null;
}

function ConnectedChat({
  strip,
  chat,
  place,
  onBriefChange,
  onTripUpdate,
}: {
  strip?: React.ReactNode;
  chat: ChatConnection;
  place?: string;
  onBriefChange?: (brief: BriefWidget) => void;
  onTripUpdate?: (update: TripUpdate) => void;
}) {
  const { messages, status, failure, busy, tripUpdate, send, retry, stop, answer, composerRef } =
    useConnectedChat<HTMLTextAreaElement>(chat);
  useEffect(() => {
    if (tripUpdate) onTripUpdate?.(tripUpdate);
  }, [tripUpdate, onTripUpdate]);
  const brief = latestBrief(messages);
  useEffect(() => {
    if (brief) onBriefChange?.(brief);
  }, [brief, onBriefChange]);

  return (
    <ChatFrame
      strip={strip}
      place={place}
      onSend={send}
      onStop={stop}
      busy={busy}
      inputRef={composerRef}
      log={
        <ChatLog
          messages={messages}
          busy={busy}
          onSend={answer}
          focusComposer={() => composerRef.current?.focus()}
        />
      }
      now={<ChatNow status={status} failure={failure} onRetry={retry} />}
      empty={messages.length === 0}
    />
  );
}

// The sample trip's chat: it makes no network call, because a sample has no backend trip.
function OfflineChat({ strip, place }: { strip?: React.ReactNode; place?: string }) {
  const [messages, setMessages] = useState<{ from: "traveller" | "layover"; text: string }[]>([]);
  function send(text: string) {
    setMessages((previous) => [
      ...previous,
      { from: "traveller", text },
      {
        from: "layover",
        text: "This is a sample trip, so Layover can't answer here. Start a new trip to chat.",
      },
    ]);
  }
  return (
    <ChatFrame
      strip={strip}
      place={place}
      onSend={send}
      busy={false}
      empty={messages.length === 0}
      log={messages.map((message, index) => (
        <p
          key={index}
          className={
            message.from === "traveller"
              ? "bg-bg-tertiary self-end rounded-md px-3 py-2 text-sm"
              : "text-text-secondary self-start text-sm"
          }
        >
          {message.text}
        </p>
      ))}
    />
  );
}

// How close to the bottom (in pixels) the traveller must be for a new message to scroll the chat:
// someone who scrolled up to reread is left where they are.
const STICK_TO_BOTTOM_PX = 80;

function ChatFrame({
  strip,
  place,
  onSend,
  onStop,
  busy,
  empty,
  log,
  now,
  inputRef,
}: {
  strip?: React.ReactNode;
  place?: string;
  onSend: (text: string) => void;
  onStop?: () => void;
  busy: boolean;
  empty: boolean;
  log: React.ReactNode;
  // What is happening now (Layover answering, a failed reply): outside the log, so it is
  // announced once by its own role and not again as part of the conversation. A card's error
  // text is the opposite: inside the log, with no role, so the log reads it once (#317).
  now?: React.ReactNode;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);

  useEffect(() => {
    const element = scroller.current;
    if (element && atBottom.current) element.scrollTop = element.scrollHeight;
  });

  return (
    <section aria-label="Chat" className="flex min-h-0 flex-1 flex-col">
      {/* Focusable, so the keyboard can scroll the chat. */}
      <div
        ref={scroller}
        role="region"
        aria-label="Chat messages"
        tabIndex={0}
        onScroll={(event) => {
          const element = event.currentTarget;
          atBottom.current =
            element.scrollHeight - element.scrollTop - element.clientHeight < STICK_TO_BOTTOM_PX;
        }}
        className="trip:px-5 flex flex-1 flex-col gap-3 overflow-y-auto px-4 py-2 sm:px-6"
      >
        <h2 className="sr-only">Chat</h2>
        <div
          role="log"
          aria-live="polite"
          aria-label="Conversation with Layover"
          aria-busy={busy || undefined}
          // An empty log is still a flex child, so the column's gap would add 12px below the
          // heading. A negative top margin cancels that gap until there are messages.
          className={empty ? "-mt-3 flex flex-col gap-3" : "flex flex-col gap-3"}
        >
          {log}
        </div>
        {now}
      </div>
      {/* The phone's trip strip: it goes from 1280 px, where the trip is beside the chat (P1). */}
      {strip ? <div className="trip:hidden px-4 pb-2 sm:px-6">{strip}</div> : null}
      <div className="trip:px-5 px-4 pt-2 pb-4 sm:px-6">
        <Composer
          onSend={onSend}
          onStop={onStop}
          busy={busy}
          inputRef={inputRef}
          placeholder={place ? `Ask a follow-up about ${place}…` : "Ask a follow-up…"}
        />
      </div>
    </section>
  );
}
