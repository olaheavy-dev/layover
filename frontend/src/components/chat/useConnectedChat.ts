import { useEffect, useRef } from "react";

import { useChat, type ChatMessage, type UseChatOptions } from "@/lib/chat/client";

// Where the chat sends its messages. `tripId` is null on the welcome page: the first message goes
// to the new-trip route, and `onTripCreated` runs once that run has finished with a new trip (the
// stream's `trip_created` event). A page without `chat` (the sample trip) has no backend to talk to.
export type ChatConnection = {
  tripId: string | null;
  initialMessages?: ChatMessage[];
  onTripCreated?: (tripId: string) => void;
  fetch?: UseChatOptions["fetch"];
};

// The chat's connection logic, shared by every screen that talks to Layover: the welcome studio and
// the chat column on a trip page. It was the body of `ConnectedChat` (ChatColumn.tsx), moved as it
// was: the focus that returns to the message box, and the page that opens once a trip exists.
// `E` is the kind of message box the screen uses (an input in the chat column, a text area in the
// composer); `composerRef` goes on it.
export function useConnectedChat<E extends HTMLElement = HTMLInputElement>(chat: ChatConnection) {
  const {
    messages,
    status,
    failure,
    tripId,
    tripUpdate,
    savedReplies,
    liveBrief,
    send,
    retry,
    stop,
  } = useChat(chat.tripId, { initialMessages: chat.initialMessages, fetch: chat.fetch });
  const busy = status === "sending" || status === "streaming";
  const composerRef = useRef<E>(null);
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
      composerRef.current?.focus();
    }
  }, [busy]);
  const { onTripCreated } = chat;
  const started = chat.tripId;

  // A new trip opens once its first reply has finished, so the reply is saved before the page
  // moves; a run that failed stays here with Try again, which goes to the new trip's route.
  useEffect(() => {
    if (started === null && tripId !== null && status === "idle") onTripCreated?.(tripId);
  }, [started, tripId, status, onTripCreated]);

  return {
    messages,
    status,
    failure,
    busy,
    tripUpdate,
    savedReplies,
    liveBrief,
    send: (text: string) => void send(text),
    answer,
    retry: () => {
      focusAfter.current = true;
      void retry();
    },
    stop,
    composerRef,
  };
}
