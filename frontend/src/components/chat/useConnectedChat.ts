import { useEffect, useMemo, useRef, useState } from "react";

import { useChat, type ChatMessage, type UseChatOptions } from "@/lib/chat/client";
import type { readSavedMessages } from "@/lib/trips";

// Where the chat sends its messages. `tripId` is null on the welcome page: the first message goes
// to the new-trip route, and `onTripCreated` runs once that run has finished with a new trip (the
// stream's `trip_created` event). A page without `chat` (the sample trip) has no backend to talk to.
export type ChatConnection = {
  tripId: string | null;
  initialMessages?: ChatMessage[];
  onTripCreated?: (tripId: string) => void;
  fetch?: UseChatOptions["fetch"];
  // Reads the trip's saved messages again after a reply, so the new reply's position is known and
  // "Add to trip" can point at it. Only a working trip that can pin passes it.
  readSaved?: (tripId: string) => ReturnType<typeof readSavedMessages>;
};

// The chat's connection logic, shared by every screen that talks to Layover: the welcome studio and
// the chat column on a trip page. It was the body of `ConnectedChat` (ChatColumn.tsx), moved as it
// was: the focus that returns to the message box, and the page that opens once a trip exists.
// `E` is the kind of message box the screen uses (an input in the chat column, a text area in the
// composer); `composerRef` goes on it.
export function useConnectedChat<E extends HTMLElement = HTMLInputElement>(chat: ChatConnection) {
  const { messages, status, failure, tripId, send, retry, stop } = useChat(chat.tripId, {
    initialMessages: chat.initialMessages,
    fetch: chat.fetch,
  });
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
  // The saved position of each reply that arrived live (a pin points at it), found by reading the
  // trip again once the run has finished: the newest saved message is this run's reply when it is
  // Layover's and has the same cards in the same order.
  const [seqs, setSeqs] = useState<Record<string, number>>({});
  const wasBusy = useRef(false);
  // Counts runs: a read that comes back after the next run has started is dropped, because the
  // newest saved message may then be that run's reply (same cards, a different position).
  const runs = useRef(0);
  const { readSaved } = chat;
  useEffect(() => {
    if (busy) {
      if (!wasBusy.current) runs.current += 1;
      wasBusy.current = true;
      return;
    }
    if (!wasBusy.current) return;
    wasBusy.current = false;
    const reply = messages.findLast((m) => m.role === "layover");
    if (status !== "idle" || !tripId || !readSaved || !reply || reply.role !== "layover") return;
    if (reply.seq !== undefined || !reply.live) return;
    const kinds = reply.parts.flatMap((p) => (p.type === "widget" ? [p.widget.kind] : []));
    if (kinds.length === 0) return;
    const run = runs.current;
    void readSaved(tripId).then((saved) => {
      if (runs.current !== run) return;
      const last = saved?.at(-1);
      if (!last || last.role !== "layover") return;
      if (last.widgets.map((w) => w.kind).join() !== kinds.join()) return;
      setSeqs((known) => ({ ...known, [reply.id]: last.seq }));
    });
  }, [busy, status, tripId, readSaved, messages]);
  const withSeq = useMemo(
    () =>
      messages.map((m) =>
        m.role === "layover" && m.seq === undefined && seqs[m.id] !== undefined
          ? { ...m, seq: seqs[m.id] }
          : m,
      ),
    [messages, seqs],
  );

  const { onTripCreated } = chat;
  const started = chat.tripId;

  // A new trip opens once its first reply has finished, so the reply is saved before the page
  // moves; a run that failed stays here with Try again, which goes to the new trip's route.
  useEffect(() => {
    if (started === null && tripId !== null && status === "idle") onTripCreated?.(tripId);
  }, [started, tripId, status, onTripCreated]);

  return {
    messages: withSeq,
    status,
    failure,
    busy,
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
