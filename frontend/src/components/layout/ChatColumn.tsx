"use client";

import { useEffect, useState } from "react";

import type { ChatWidget, TripUpdate } from "@/lib/chat/client";

import { ChatLog, ChatNow } from "@/components/chat/ChatLog";
import { forgetJustStarted, isJustStarted, useChatScroll } from "@/components/chat/useChatScroll";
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
  onReplySaved,
}: {
  strip?: React.ReactNode;
  chat?: ChatConnection;
  place?: string;
  // Told each brief card a reply brings, as it arrives. Cards of the saved history are not told.
  onBriefChange?: (brief: BriefWidget) => void;
  // Told when the chat says the trip's place, name or month changed.
  onTripUpdate?: (update: TripUpdate) => void;
  // Told when the server says it has saved a reply.
  onReplySaved?: () => void;
}) {
  return chat ? (
    <ConnectedChat
      strip={strip}
      chat={chat}
      place={place}
      onBriefChange={onBriefChange}
      onTripUpdate={onTripUpdate}
      onReplySaved={onReplySaved}
    />
  ) : (
    <OfflineChat strip={strip} place={place} />
  );
}

export type BriefWidget = Extract<ChatWidget, { kind: "brief_summary" }>;

function ConnectedChat({
  strip,
  chat,
  place,
  onBriefChange,
  onTripUpdate,
  onReplySaved,
}: {
  strip?: React.ReactNode;
  chat: ChatConnection;
  place?: string;
  onBriefChange?: (brief: BriefWidget) => void;
  onTripUpdate?: (update: TripUpdate) => void;
  onReplySaved?: () => void;
}) {
  const {
    messages,
    status,
    failure,
    busy,
    tripUpdate,
    savedReplies,
    liveBrief,
    send,
    retry,
    stop,
    answer,
    composerRef,
  } = useConnectedChat<HTMLTextAreaElement>(chat);
  // A trip the welcome page has just made: its first reply has not been read yet.
  const [unread] = useState(() => isJustStarted(chat.tripId));
  useEffect(() => forgetJustStarted(chat.tripId), [chat.tripId]);
  // First, so the read of the saved trip starts before anything else the reply says is taken on.
  useEffect(() => {
    if (savedReplies > 0) onReplySaved?.();
  }, [savedReplies, onReplySaved]);
  useEffect(() => {
    if (tripUpdate) onTripUpdate?.(tripUpdate);
  }, [tripUpdate, onTripUpdate]);
  useEffect(() => {
    if (liveBrief) onBriefChange?.(liveBrief);
  }, [liveBrief, onBriefChange]);

  return (
    <ChatFrame
      strip={strip}
      place={place}
      onSend={send}
      onStop={stop}
      busy={busy}
      unread={unread}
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
  unread,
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
  // The newest reply of a conversation just started is still to be read (useChatScroll).
  unread?: boolean;
}) {
  const { scroller, onScroll } = useChatScroll(busy, unread);

  return (
    <section aria-label="Chat" className="flex min-h-0 flex-1 flex-col">
      {/* Focusable, so the keyboard can scroll the chat. */}
      <div
        ref={scroller}
        role="region"
        aria-label="Chat messages"
        tabIndex={0}
        onScroll={onScroll}
        // The foot's padding keeps a focused control clear of a failure notice (WCAG 2.4.11).
        className="trip:px-5 roomy:has-data-failure:scroll-pb-36 roomy:has-data-failure:pb-0 relative flex flex-1 flex-col gap-3 overflow-y-auto px-4 py-2 sm:px-6"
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
      {/* Not in a short window, where the Trip tab still shows the trip (#470). */}
      {strip ? <div className="trip:hidden short:hidden px-4 pb-2 sm:px-6">{strip}</div> : null}
      <div className="trip:px-5 px-4 pt-2 pb-4 sm:px-6">
        <Composer
          oneLineWhenShort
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
