"use client";

import { Send } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { ChatLog } from "@/components/chat/ChatLog";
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
  const { messages, status, failure, tripId, send, retry } = useChat(chat.tripId, {
    initialMessages: chat.initialMessages,
    fetch: chat.fetch,
  });
  const busy = status === "sending" || status === "streaming";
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
      busy={busy}
      log={
        <ChatLog
          messages={messages}
          status={status}
          failure={failure}
          onSend={(text) => void send(text)}
          onRetry={() => void retry()}
        />
      }
      empty={messages.length === 0 && !busy}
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
      { from: "layover", text: "The chat isn't connected yet" },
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

function ChatFrame({
  strip,
  headingAs: Heading,
  showWelcome,
  onSend,
  busy,
  empty,
  log,
}: {
  strip?: React.ReactNode;
  headingAs: "h1" | "h2";
  showWelcome: boolean;
  onSend: (text: string) => void;
  busy: boolean;
  empty: boolean;
  log: React.ReactNode;
}) {
  const [draft, setDraft] = useState("");
  const promptsId = useId();
  const scroller = useRef<HTMLDivElement>(null);

  // The newest message stays in view as the reply streams in.
  useEffect(() => {
    const element = scroller.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [log]);

  function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    onSend(trimmed);
    setDraft("");
  }

  return (
    <section aria-label="Chat" className="bg-bg-secondary flex min-h-0 flex-1 flex-col">
      {/* Focusable, so the keyboard can scroll the chat once the prompts scroll away. */}
      <div
        ref={scroller}
        role="region"
        aria-label="Chat messages and examples"
        tabIndex={0}
        className="flex flex-1 flex-col gap-3 overflow-y-auto p-4"
      >
        {showWelcome ? (
          <>
            <Heading className="font-display text-3xl font-semibold">Where to next?</Heading>
            <p className="text-text-secondary text-base">
              Tell me about the trip you have in mind, in your own words.
            </p>
            <p id={promptsId} className="text-sm font-medium">
              Or try one of these
            </p>
            <div
              role="group"
              aria-labelledby={promptsId}
              className="flex flex-col items-start gap-2"
            >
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
        ) : (
          <Heading className="sr-only">Chat</Heading>
        )}
        <div
          role="log"
          aria-live="polite"
          aria-label="Conversation with Layover"
          // An empty log is still a flex child, so the column's gap would add 12px below the
          // prompts. A negative top margin cancels that gap until there are messages.
          className={empty ? "-mt-3 flex flex-col gap-3" : "flex flex-col gap-3"}
        >
          {log}
        </div>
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
        <button
          type="submit"
          aria-label="Send"
          disabled={busy}
          className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active inline-flex min-h-11 min-w-11 items-center justify-center rounded-md disabled:opacity-60"
        >
          <Send className="size-4" aria-hidden="true" />
        </button>
      </form>
    </section>
  );
}
