"use client";

import { RefreshCw, WifiOff } from "lucide-react";

import { Widget } from "@/components/widgets/Widget";
import { ActionButton } from "@/components/widgets/WidgetParts";
import type { ChatFailure, ChatMessage, ChatStatus } from "@/lib/chat/client";

import { ChatActions } from "./actions";

// The conversation: the traveller's messages on the right, Layover's replies (text and widgets,
// in the order they arrived) on the left, then what is happening now: Layover answering, or a
// failed reply with "Try again". Copy for the failures comes from the boards
// (docs/design/boards/screens/chat-lost-connection.html) where they have it.
export function ChatLog({
  messages,
  status,
  failure,
  onSend,
  onRetry,
}: {
  messages: ChatMessage[];
  status: ChatStatus;
  failure: ChatFailure | null;
  onSend: (text: string) => void;
  onRetry: () => void;
}) {
  const busy = status === "sending" || status === "streaming";
  return (
    <>
      {messages.map((message, index) => {
        if (message.role === "traveller") {
          return <TravellerMessage key={message.id} text={message.text} unsent={message.unsent} />;
        }
        // The traveller's next message answers this reply's question, if there is one.
        const next = messages.slice(index + 1).find((m) => m.role === "traveller");
        const answer = next && next.role === "traveller" ? next.text : null;
        return (
          <ChatActions
            key={message.id}
            value={{ send: onSend, locked: busy || answer !== null, answer }}
          >
            <LayoverMessage parts={message.parts} />
          </ChatActions>
        );
      })}
      {busy ? (
        <p role="status" className="text-text-secondary text-sm">
          Layover is answering…
        </p>
      ) : null}
      {status === "error" && failure ? <FailureNotice failure={failure} onRetry={onRetry} /> : null}
    </>
  );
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

function LayoverMessage({ parts }: { parts: Extract<ChatMessage, { role: "layover" }>["parts"] }) {
  return (
    <div className="flex flex-col gap-2 self-stretch">
      <span className="text-text-secondary text-xs font-medium">Layover</span>
      {parts.map((part) =>
        part.type === "text" ? (
          <p key={part.id} className="text-sm whitespace-pre-wrap">
            {part.text}
          </p>
        ) : (
          <Widget key={part.id} widget={part.widget} />
        ),
      )}
    </div>
  );
}

function FailureNotice({ failure, onRetry }: { failure: ChatFailure; onRetry: () => void }) {
  return (
    <div
      role="alert"
      className="border-border-primary bg-bg-primary flex gap-2 rounded-md border p-3 text-sm"
    >
      {failure === "not_sent" ? (
        <WifiOff className="mt-0.5 size-4 flex-none" aria-hidden="true" />
      ) : null}
      <div className="flex flex-col gap-2">
        {failure === "not_sent" ? (
          <>
            <p>
              <strong>Lost connection.</strong> Layover could not be reached, so your message was
              not sent.
            </p>
            <p className="text-text-secondary">Your text is kept above.</p>
          </>
        ) : (
          <p>Layover could not finish this answer.</p>
        )}
        <div>
          <ActionButton
            variant="secondary"
            icon={<RefreshCw className="size-4" aria-hidden="true" />}
            onClick={onRetry}
          >
            Try again
          </ActionButton>
        </div>
      </div>
    </div>
  );
}
