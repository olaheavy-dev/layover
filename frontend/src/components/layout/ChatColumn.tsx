"use client";

import { useEffect, useRef, useState } from "react";

import type { ChatWidget, TripUpdate } from "@/lib/chat/client";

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
// The space left above a reply the chat stops at.
const REPLY_GAP_PX = 8;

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
  // Layover's replies to what the traveller sends here; a saved conversation opens at its end.
  const replying = useRef(false);
  const wasBusy = useRef(busy);
  // The reply the chat has stopped at. It stops at each reply once: a traveller who then scrolls
  // to the end is followed there.
  const stoppedAt = useRef<Element | null>(null);
  // Where the chat last scrolled itself. The browser says so later, when the reply may have grown:
  // read as the traveller's own scroll, it would look as if they had left the end.
  const ownTop = useRef<number | null>(null);

  useEffect(() => {
    // A new message takes the chat to the newest turn, wherever it was.
    if (busy && !wasBusy.current) {
      replying.current = true;
      atBottom.current = true;
    }
    wasBusy.current = busy;
    const element = scroller.current;
    if (!element || !atBottom.current) return;
    // The newest turn, when it is a reply of Layover's (and not the message just sent).
    const reply = element.querySelector('[role="log"] > [data-reply]:last-child');
    if (replying.current && reply && reply !== stoppedAt.current) {
      const box = reply.getBoundingClientRect();
      // Taller than the chat: its end would push its first line out of view, so stop at its
      // start, and stay. Only the reply counts, not the "answering" row that comes and goes below.
      if (box.height + REPLY_GAP_PX > element.clientHeight) {
        element.scrollTop += box.top - element.getBoundingClientRect().top - REPLY_GAP_PX;
        ownTop.current = element.scrollTop;
        stoppedAt.current = reply;
        atBottom.current = false;
        return;
      }
    }
    element.scrollTop = element.scrollHeight;
    ownTop.current = element.scrollTop;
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
          if (element.scrollTop === ownTop.current) return;
          ownTop.current = null;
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
