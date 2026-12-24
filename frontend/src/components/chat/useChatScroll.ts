import { useEffect, useRef } from "react";

import { useRestoredScroll } from "@/components/layout/useRestoredScroll";

// How close to the bottom (in pixels) the traveller must be for a new message to scroll the chat:
// someone who scrolled up to reread is left where they are.
const STICK_TO_BOTTOM_PX = 80;
// The space left above a reply the chat stops at.
const REPLY_GAP_PX = 8;

// The trip the welcome page has just made and is opening. Its first reply is read there as saved
// history, but the traveller has not read it yet. Kept only in this page's memory, so a reload or a
// link opens the trip as any older one.
let justStartedTrip: string | null = null;
export function markJustStarted(tripId: string) {
  justStartedTrip = tripId;
}
export const isJustStarted = (tripId: string | null) =>
  tripId !== null && tripId === justStartedTrip;
export function forgetJustStarted(tripId: string | null) {
  if (tripId === justStartedTrip) justStartedTrip = null;
}

// The newest turn, when it is a reply of Layover's (and not the message just sent).
const newestReply = (box: HTMLElement) =>
  box.querySelector('[role="log"] > [data-reply]:last-child');

// How a chat's scrolling box moves, for the chat on a trip page and on the welcome page. It follows
// the end of the conversation while the traveller is there. A new reply taller than the box is
// stopped at its first line instead, once. `scroller` goes on the box and `onScroll` on its scroll
// event.
export function useChatScroll(
  busy: boolean,
  // The conversation was started here, so its newest reply counts as new from the first draw.
  unread = false,
) {
  const scroller = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  // Replies to what the traveller sends here; a saved conversation opens at its end.
  const replying = useRef(unread);
  const wasBusy = useRef(busy);
  // The reply the traveller has had, which is never scrolled back to: the chat stopped at it, or
  // showed it whole once finished, or the traveller scrolled with it there (finished, or already
  // taller than the box).
  const read = useRef<Element | null>(null);
  // Where the box was last, while it could be seen. A scroll event that says the same place is the
  // chat's own (and may arrive after the reply has grown).
  const top = useRef<number | null>(null);

  const moveTo = (box: HTMLElement, to: number) => {
    box.scrollTop = to;
    top.current = box.scrollTop;
  };

  useRestoredScroll(scroller, (box) => {
    if (top.current !== null) moveTo(box, top.current);
  });

  useEffect(() => {
    // A new message takes the chat to the newest turn, wherever it was.
    if (busy && !wasBusy.current) {
      replying.current = true;
      atBottom.current = true;
    }
    wasBusy.current = busy;
    const box = scroller.current;
    // A hidden chat (the Trip tab is showing) has no size: nothing can be measured until it is back.
    if (!box || box.clientHeight === 0 || !atBottom.current) return;
    const reply = newestReply(box);
    if (replying.current && reply && reply !== read.current) {
      const area = reply.getBoundingClientRect();
      // Taller than the chat: its end would push its first line out of view, so stop at its
      // start, and stay. Only the reply counts, not the "answering" row that comes and goes below.
      if (area.height + REPLY_GAP_PX > box.clientHeight) {
        moveTo(box, box.scrollTop + area.top - box.getBoundingClientRect().top - REPLY_GAP_PX);
        read.current = reply;
        atBottom.current = false;
        return;
      }
    }
    moveTo(box, box.scrollHeight);
    if (!busy) read.current = reply;
  });

  const onScroll = (event: React.UIEvent<HTMLDivElement>) => {
    const box = event.currentTarget;
    if (box.clientHeight === 0 || box.scrollTop === top.current) return;
    const end = box.scrollHeight - box.clientHeight;
    // A shorter conversation or a taller window moves the box back to its end by itself.
    const clamped = top.current !== null && box.scrollTop < top.current && box.scrollTop >= end - 1;
    top.current = box.scrollTop;
    atBottom.current = end - box.scrollTop < STICK_TO_BOTTOM_PX;
    // A nudge while a short reply is still arriving is not reading it.
    const reply = newestReply(box);
    if (!clamped && reply && (!busy || reply.getBoundingClientRect().height > box.clientHeight)) {
      read.current = reply;
    }
  };

  return { scroller, onScroll };
}
