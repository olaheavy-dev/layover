"use client";

import { Send, Square } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { ChatLog, ChatNow } from "@/components/chat/ChatLog";
import {
  MAX_MESSAGE_LENGTH,
  useChat,
  type ChatMessage,
  type UseChatOptions,
} from "@/lib/chat/client";

// One example for each main intent; one is for a traveller who does not know where to go.
const EXAMPLE_PROMPTS = [
  "Somewhere warm in May, not sure where",
  "Do I need a visa for Turkey?",
  "Three days in Porto",
  "Cheapest flights from Bristol in March",
];

// Where the chat sends its messages. `tripId` is null on the welcome page: the first message goes
// to the new-trip route, and `onTripCreated` runs once that run has finished with a new trip (the
// stream's `trip_created` event). A page without `chat` (the sample trip) has no backend to talk to.
export type ChatConnection = {
  tripId: string | null;
  initialMessages?: ChatMessage[];
  onTripCreated?: (tripId: string) => void;
  fetch?: UseChatOptions["fetch"];
};

// The chat column. `strip` is the phone's trip strip, above the message box.
export function ChatColumn({
  strip,
  headingAs = "h2",
  chat,
}: {
  strip?: React.ReactNode;
  // The welcome question is the page's h1 on the welcome screen. The page picks the level.
  headingAs?: "h1" | "h2";
  chat?: ChatConnection;
}) {
  return chat ? (
    <ConnectedChat strip={strip} headingAs={headingAs} chat={chat} />
  ) : (
    <OfflineChat strip={strip} headingAs={headingAs} />
  );
}

function ConnectedChat({
  strip,
  headingAs,
  chat,
}: {
  strip?: React.ReactNode;
  headingAs: "h1" | "h2";
  chat: ChatConnection;
}) {
  const { messages, status, failure, tripId, send, retry, stop } = useChat(chat.tripId, {
    initialMessages: chat.initialMessages,
    fetch: chat.fetch,
  });
  const busy = status === "sending" || status === "streaming";
  const composer = useRef<HTMLInputElement>(null);
  // A button in the chat (a widget's answer, Try again) is disabled or goes once pressed, which
  // drops the keyboard's focus: it moves to the message box when the reply ends.
  const focusAfter = useRef(false);
  const answer = (text: string) => {
    focusAfter.current = true;
    void send(text);
  };
  useEffect(() => {
    if (!busy && focusAfter.current) {
      focusAfter.current = false;
      composer.current?.focus();
    }
  }, [busy]);
  const { onTripCreated } = chat;
  const started = chat.tripId;

  // A new trip opens once its first reply has finished, so the reply is saved before the page
  // moves; a run that failed stays here with Try again, which goes to the new trip's route.
  useEffect(() => {
    if (started === null && tripId !== null && status === "idle") onTripCreated?.(tripId);
  }, [started, tripId, status, onTripCreated]);

  return (
    <ChatFrame
      strip={strip}
      headingAs={headingAs}
      // A trip's chat with messages drops the welcome; the welcome page keeps it above the log.
      showWelcome={headingAs === "h1" || messages.length === 0}
      onSend={(text) => void send(text)}
      onStop={stop}
      busy={busy}
      inputRef={composer}
      log={
        <ChatLog
          messages={messages}
          busy={busy}
          onSend={answer}
          focusComposer={() => composer.current?.focus()}
        />
      }
      now={
        <ChatNow
          status={status}
          failure={failure}
          onRetry={() => {
            focusAfter.current = true;
            void retry();
          }}
        />
      }
      empty={messages.length === 0}
    />
  );
}

// The sample trip's chat: it makes no network call, because a sample has no backend trip.
function OfflineChat({ strip, headingAs }: { strip?: React.ReactNode; headingAs: "h1" | "h2" }) {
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
      headingAs={headingAs}
      showWelcome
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
  headingAs: Heading,
  showWelcome,
  onSend,
  onStop,
  busy,
  empty,
  log,
  now,
  inputRef,
}: {
  strip?: React.ReactNode;
  headingAs: "h1" | "h2";
  showWelcome: boolean;
  onSend: (text: string) => void;
  onStop?: () => void;
  busy: boolean;
  empty: boolean;
  log: React.ReactNode;
  // What is happening now (Layover answering, a failed reply): outside the log, so it is
  // announced once by its own role and not again as part of the conversation.
  now?: React.ReactNode;
  inputRef?: React.RefObject<HTMLInputElement | null>;
}) {
  const [draft, setDraft] = useState("");
  const promptsId = useId();
  const scroller = useRef<HTMLDivElement>(null);
  const ownInput = useRef<HTMLInputElement>(null);
  const input = inputRef ?? ownInput;
  const atBottom = useRef(true);
  // Whether the traveller was typing when the reply started: the box is disabled while Layover
  // answers, which drops its focus, so it is given back when the reply ends.
  const refocus = useRef(false);

  useEffect(() => {
    const element = scroller.current;
    if (element && atBottom.current) element.scrollTop = element.scrollHeight;
  });

  useEffect(() => {
    if (!busy && refocus.current) {
      refocus.current = false;
      input.current?.focus();
    }
  }, [busy, input]);

  function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    refocus.current = document.activeElement === input.current;
    onSend(trimmed);
    setDraft("");
  }

  const examples = (
    <>
      <p id={promptsId} className="text-sm font-medium">
        Or try one of these
      </p>
      <div role="group" aria-labelledby={promptsId} className="flex flex-col items-start gap-2">
        {EXAMPLE_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            onClick={() => send(prompt)}
            disabled={busy}
            className="border-border-control rounded-md border px-3 py-2 text-left text-sm disabled:opacity-60"
          >
            {prompt}
          </button>
        ))}
      </div>
    </>
  );

  return (
    <section aria-label="Chat" className="bg-bg-secondary flex min-h-0 flex-1 flex-col">
      {/* Focusable, so the keyboard can scroll the chat once the prompts scroll away. */}
      <div
        ref={scroller}
        role="region"
        aria-label="Chat messages and examples"
        tabIndex={0}
        onScroll={(event) => {
          const element = event.currentTarget;
          atBottom.current =
            element.scrollHeight - element.scrollTop - element.clientHeight < STICK_TO_BOTTOM_PX;
        }}
        className="flex flex-1 flex-col gap-3 overflow-y-auto p-4"
      >
        {showWelcome ? (
          <>
            <Heading className="font-display text-3xl font-semibold">Where to next?</Heading>
            <p className="text-text-secondary text-base">
              Tell me about the trip you have in mind, in your own words.
            </p>
            {empty ? examples : null}
          </>
        ) : (
          <Heading className="sr-only">Chat</Heading>
        )}
        <div
          role="log"
          aria-live="polite"
          aria-label="Conversation with Layover"
          aria-busy={busy || undefined}
          // An empty log is still a flex child, so the column's gap would add 12px below the
          // prompts. A negative top margin cancels that gap until there are messages.
          className={empty ? "-mt-3 flex flex-col gap-3" : "flex flex-col gap-3"}
        >
          {log}
        </div>
        {now}
        {/* Once the conversation has started, the examples follow it (boards: chat-not-travel.html). */}
        {showWelcome && !empty && !busy ? examples : null}
      </div>
      {strip ? <div className="px-4 pb-2">{strip}</div> : null}
      <form
        className="border-border-primary flex gap-2 border-t p-4"
        onSubmit={(event) => {
          event.preventDefault();
          send(draft);
        }}
      >
        <label htmlFor="chat-message" className="sr-only">
          Message to Layover
        </label>
        <input
          ref={input}
          id="chat-message"
          type="text"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder={busy ? "Layover is answering" : "Describe your trip"}
          autoComplete="off"
          disabled={busy}
          maxLength={MAX_MESSAGE_LENGTH}
          className="border-border-control min-h-11 flex-1 rounded-md border px-3 text-sm disabled:opacity-60"
        />
        {busy && onStop ? (
          // While Layover answers, Stop takes Send's place (boards: chat-stop.html).
          <button
            type="button"
            onClick={() => {
              refocus.current = true;
              onStop();
            }}
            aria-label="Stop the answer"
            className="border-border-control text-text-primary inline-flex min-h-11 items-center justify-center gap-1.5 rounded-md border px-4 text-sm font-medium"
          >
            <Square className="size-4" aria-hidden="true" />
            <span>Stop</span>
          </button>
        ) : (
          <button
            type="submit"
            aria-label="Send"
            disabled={busy}
            className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active inline-flex min-h-11 min-w-11 items-center justify-center rounded-md disabled:opacity-60"
          >
            <Send className="size-4" aria-hidden="true" />
          </button>
        )}
      </form>
    </section>
  );
}
