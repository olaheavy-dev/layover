"use client";

import { ArrowUp, Square } from "lucide-react";
import { useEffect, useImperativeHandle, useLayoutEffect, useRef, useState } from "react";

import { useIsShort } from "@/components/layout/useIsShort";
import { MAX_MESSAGE_LENGTH } from "@/lib/chat/client";
import { insertAtCaret } from "@/lib/nearMe/insertAtCaret";

// The message box: a card with a multi-line text area, a footer slot (the "Near me" chip goes there)
// and a round Send button. Enter sends; Shift+Enter starts a new line; Enter that confirms an input
// method's text (`isComposing`) never sends. While Layover answers the box is disabled and Stop
// takes Send's place (boards: chat-stop.html). Page 2's follow-up box reuses it with its own `placeholder`.
const MAX_LINES = 8; // the box grows with its text up to 8 lines, then scrolls (agent's call, register 14 Dec 2026)
// In a short window it starts at one line, beside Send, and grows to a fifth of the window (#470).
const SHORT_MAX_HEIGHT = "20dvh";

// What `insertRef` holds: puts a word into the box where the caret is, as if typed (the "Near me" chip
// uses it). It returns false, and changes nothing, when the word would not fit in MAX_MESSAGE_LENGTH.
export type InsertWord = (word: string) => boolean;

export function Composer({
  onSend,
  onStop,
  busy,
  inputRef,
  footer,
  insertRef,
  placeholder = "Describe a trip in the UK or abroad — month, budget, starting point…",
  initialText,
  oneLineWhenShort = false,
}: {
  onSend: (text: string) => void;
  onStop?: () => void;
  busy: boolean;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
  footer?: React.ReactNode;
  insertRef?: React.Ref<InsertWord>;
  placeholder?: string;
  // Words to put in the box, focused and not sent (a link from Explore: `/?q=`). Set when it arrives
  // or changes; the traveller edits or sends them like any typed text.
  initialText?: string;
  // In a short window (#470): one line, with Send beside it, so the chat keeps its room.
  oneLineWhenShort?: boolean;
}) {
  const [draft, setDraft] = useState("");
  const ownRef = useRef<HTMLTextAreaElement>(null);
  const input = inputRef ?? ownRef;
  const compact = useIsShort() && oneLineWhenShort;
  // Whether the traveller was typing when the reply started: a disabled box drops its focus, so it
  // is given back when the reply ends.
  const refocus = useRef(false);
  const shownPlaceholder = busy ? "Layover is answering" : placeholder;
  // Where the caret goes after an insert: set with the new text, applied once it is drawn.
  const nextCaret = useRef<number | null>(null);

  // Grow with the text.
  useLayoutEffect(() => {
    const element = input.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${element.scrollHeight}px`;
  }, [draft, input, compact]);

  // After an insert, put the caret just after the word.
  useLayoutEffect(() => {
    const caret = nextCaret.current;
    if (caret === null) return;
    nextCaret.current = null;
    input.current?.setSelectionRange(caret, caret);
  }, [draft, input]);

  useImperativeHandle(
    insertRef,
    () => (word: string) => {
      const element = input.current;
      if (!element) return false;
      const result = insertAtCaret(
        element.value,
        element.selectionStart,
        element.selectionEnd,
        word,
      );
      if (result.text.length > MAX_MESSAGE_LENGTH) return false;
      nextCaret.current = result.caret;
      setDraft(result.text);
      element.focus();
      return true;
    },
    [input],
  );

  // New words from outside arrive as a change of `initialText`: the draft is set while drawing (React's
  // documented way to adjust state to a changed prop), and the focus and caret follow in an effect.
  const [applied, setApplied] = useState<string | undefined>(undefined);
  if (initialText !== applied) {
    setApplied(initialText);
    if (initialText) setDraft(initialText.slice(0, MAX_MESSAGE_LENGTH));
  }
  useEffect(() => {
    if (!initialText) return;
    input.current?.focus(); // a value set from outside puts the caret at its end
  }, [initialText, input]);

  useEffect(() => {
    if (!busy && refocus.current) {
      refocus.current = false;
      input.current?.focus();
    }
  }, [busy, input]);

  function send() {
    const text = draft.trim();
    if (!text || busy) return;
    refocus.current = document.activeElement === input.current;
    onSend(text);
    setDraft("");
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
      className={`bg-bg-secondary border-border-primary flex rounded-3xl border shadow-(--shadow-composer) transition-shadow duration-(--duration-composer) ease-(--easing-studio) focus-within:shadow-(--shadow-focus) ${
        compact ? "flex-row flex-wrap items-end gap-2 p-1.5" : "flex-col gap-2 p-3"
      }`}
    >
      <label htmlFor="chat-message" className="sr-only">
        Message to Layover
      </label>
      {/* The wrapper is a box only in the short window; the text area keeps its place in the page,
          so turning a phone never takes the focus or the caret. */}
      <div
        className={
          compact
            ? // On a narrow screen, beside "Near me" and Send, the box keeps room to read what is typed.
              `relative flex min-w-24 flex-1 ${footer ? "max-sm:min-w-[min(10rem,100%)]" : ""}`
            : "contents"
        }
      >
        <textarea
          ref={input}
          id="chat-message"
          rows={compact ? 1 : 2}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              send();
            }
          }}
          placeholder={shownPlaceholder}
          disabled={busy}
          maxLength={MAX_MESSAGE_LENGTH}
          autoComplete="off"
          style={{ maxHeight: compact ? SHORT_MAX_HEIGHT : `${MAX_LINES * 1.5}em` }}
          className={`placeholder:text-text-secondary w-full resize-none bg-transparent px-2 text-base leading-normal outline-none disabled:opacity-60 ${
            compact
              ? "min-h-11 py-2.5 placeholder:overflow-hidden placeholder:whitespace-nowrap placeholder:opacity-0"
              : "min-h-[3.25rem] py-1"
          }`}
        />
        {/* Chromium draws no "…" on a text area's placeholder, so the one-line box draws the same
            words over itself. The text area's own stays, unseen, as its hint to a screen reader. */}
        {compact && draft === "" ? (
          <span
            aria-hidden="true"
            data-placeholder
            className={`text-text-secondary pointer-events-none absolute inset-x-0 top-0 truncate px-2 py-2.5 text-base leading-normal ${
              busy ? "opacity-60" : ""
            }`}
          >
            {shownPlaceholder}
          </span>
        ) : null}
      </div>
      <div className={`flex items-start justify-between gap-3 ${compact ? "ml-auto" : ""}`}>
        <div className={`flex min-w-0 flex-1 items-center gap-3 ${compact ? "empty:hidden" : ""}`}>
          {footer}
        </div>
        {busy && onStop ? (
          <button
            type="button"
            aria-label="Stop the answer"
            onClick={() => {
              refocus.current = true;
              onStop();
            }}
            className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover motion-ok:active:scale-[0.97] inline-flex size-11 shrink-0 items-center justify-center rounded-full transition-transform duration-(--duration-fast) ease-(--easing-studio)"
          >
            <Square className="size-4 fill-current" aria-hidden="true" />
          </button>
        ) : (
          <button
            type="submit"
            aria-label="Send"
            disabled={busy}
            className="bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active motion-ok:active:scale-[0.97] inline-flex size-11 shrink-0 items-center justify-center rounded-full transition-transform duration-(--duration-fast) ease-(--easing-studio) disabled:opacity-60"
          >
            <ArrowUp className="size-5" aria-hidden="true" />
          </button>
        )}
      </div>
    </form>
  );
}
