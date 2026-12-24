import { useEffect, useRef } from "react";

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

// How a chat's scrolling box moves, for the chat on a trip page and on the welcome page. It follows
// the end of the conversation while the traveller is there. A reply taller than the box is stopped
// at its first line instead. `scroller` goes on the box and `onScroll` on its scroll event.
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
    // A hidden chat (the Trip tab is showing) has no size: nothing can be measured until it is back.
    if (!element || element.clientHeight === 0 || !atBottom.current) return;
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

  const onScroll = (event: React.UIEvent<HTMLDivElement>) => {
    const element = event.currentTarget;
    if (element.scrollTop === ownTop.current) return;
    ownTop.current = null;
    atBottom.current =
      element.scrollHeight - element.scrollTop - element.clientHeight < STICK_TO_BOTTOM_PX;
  };

  return { scroller, onScroll };
}
