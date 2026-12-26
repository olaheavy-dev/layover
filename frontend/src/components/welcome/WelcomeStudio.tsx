"use client";

import { MapPin, Plane, ShieldAlert, Sun } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";

import { ChatLog, ChatNow } from "@/components/chat/ChatLog";
import { markJustStarted, useChatScroll } from "@/components/chat/useChatScroll";
import { useConnectedChat, type ChatConnection } from "@/components/chat/useConnectedChat";
import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { TripMapCard } from "@/components/map/TripMapCard";
import { useIsWide } from "@/components/map/useIsWide";
import { WelcomeMap } from "@/components/map/WelcomeMap";
import { EXAMPLE_PROMPTS, type ExamplePrompt } from "@/lib/chat/examples";
import { tripPath } from "@/lib/links";

import { Composer, type InsertWord } from "./Composer";
import { NearMeChip } from "./NearMeChip";

const ICONS = { sun: Sun, "map-pin": MapPin, "shield-alert": ShieldAlert, plane: Plane } as const;

// The welcome page (Page 1 review v2, "Studio & Map"): the studio column (the question, the message
// box, the example prompts) beside a live map from 1280 px, and below it on a tablet or phone.
// Once a first message is sent the same column holds the conversation: the h1 stays on top, the
// log fills the middle, and the message box docks at the bottom, so it is always on screen. A first
// message that makes a trip opens /trip/{id}; one Layover declines stays here.
//
// Next keeps this page, hidden, while the trip shows (`cacheComponents`: React's Activity), with its
// state, and runs its effects again when Back shows it, which would open the same trip again (#469).
// So a page that has opened a trip starts afresh as it is hidden. Docs:
// node_modules/next/dist/docs/01-app/02-guides/preserving-ui-state.md, "Resetting form state on
// submit".
export function WelcomeStudio({ fetch }: { fetch?: ChatConnection["fetch"] }) {
  const [visit, setVisit] = useState(0);
  const opened = useRef(false);
  const markOpened = useCallback(() => {
    opened.current = true;
  }, []);
  useLayoutEffect(
    () => () => {
      if (!opened.current) return;
      opened.current = false;
      setVisit((previous) => previous + 1);
    },
    [],
  );
  return <Studio key={visit} fetch={fetch} onOpen={markOpened} />;
}

function Studio({ fetch, onOpen }: { fetch?: ChatConnection["fetch"]; onOpen: () => void }) {
  const router = useRouter();
  const openTrip = useCallback(
    (tripId: string) => {
      markJustStarted(tripId);
      onOpen();
      router.push(tripPath(tripId));
    },
    [router, onOpen],
  );
  const chat = useConnectedChat<HTMLTextAreaElement>({
    tripId: null,
    onTripCreated: openTrip,
    fetch,
  });
  const wide = useIsWide();
  const started = chat.messages.length > 0;
  const promptsId = useId();
  const { scroller, onScroll } = useChatScroll(chat.busy);
  const insertWord = useRef<InsertWord>(null);
  // `/?q=` (Explore's "Plan a trip" and "Add to a new trip"): the words wait in the message box,
  // focused, until the traveller sends them. Read in the browser after the page loads, so the page
  // stays a static page; nothing is stored or sent here.
  const [prefill, setPrefill] = useState<string | undefined>(undefined);
  useEffect(() => {
    const text = new URLSearchParams(window.location.search).get("q")?.trim();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reading the address needs the browser
    if (text) setPrefill(text);
  }, []);

  // The pieces keep their place in the page when the first message arrives (so the message box is
  // never rebuilt and keeps its focus); only their order and the scrolling box around them change.
  const first = (order: string) => (started ? "" : order);

  const prompts =
    !started || !chat.busy ? (
      <div className={`${first("order-4")} ${started ? "mt-4" : "mt-6"} flex flex-col gap-3`}>
        <p
          id={promptsId}
          className="text-text-secondary text-center text-xs font-semibold tracking-(--letter-spacing-wide) uppercase"
        >
          Or try one of these
        </p>
        <div role="group" aria-labelledby={promptsId} className="grid gap-3 sm:grid-cols-2">
          {EXAMPLE_PROMPTS.map((prompt) => (
            <PromptPill key={prompt.text} prompt={prompt} disabled={chat.busy} onPick={chat.send} />
          ))}
        </div>
      </div>
    ) : null;

  return (
    <div className="bg-bg-primary text-text-primary trip:grid trip:h-dvh trip:grid-cols-[var(--width-studio-column)_minmax(0,1fr)]">
      <div
        data-studio
        className={`trip:h-dvh trip:min-h-0 trip:px-7 flex flex-col px-4 sm:px-6 ${
          started ? "h-dvh" : "min-h-dvh"
        }`}
      >
        <SiteHeader current="plan" />
        <main
          className={`trip:max-w-none mx-auto flex min-h-0 w-full max-w-[40rem] flex-1 flex-col ${
            started ? "" : "justify-center pb-8 text-center"
          }`}
        >
          {/* The scrolling box once there is a conversation; before it, its pieces join the column. */}
          <div
            ref={scroller}
            {...(started
              ? {
                  role: "region",
                  "aria-label": "Chat messages and examples",
                  tabIndex: 0,
                  onScroll,
                }
              : {})}
            className={
              started
                ? "roomy:has-data-failure:scroll-pb-36 roomy:has-data-failure:pb-0 relative flex min-h-0 flex-1 flex-col overflow-y-auto pb-3"
                : "contents"
            }
          >
            <h1
              className={`font-display ${first("order-1")} font-semibold tracking-(--letter-spacing-tight) ${
                started
                  ? "text-2xl"
                  : "trip:text-(length:--font-size-welcome) text-(length:--font-size-welcome-phone) leading-(--line-height-tight)"
              }`}
            >
              Where to next?
            </h1>
            {started ? null : (
              <p className="text-text-secondary order-2 mx-auto mt-3 max-w-[30rem] text-base">
                Describe a trip in the UK or abroad. Layover compares places, checks real facts and
                plans your days.
              </p>
            )}
            <div
              role="log"
              aria-live="polite"
              aria-label="Conversation with Layover"
              aria-busy={chat.busy || undefined}
              className={`flex flex-col gap-3 text-left ${started ? "mt-4" : "order-2"}`}
            >
              <ChatLog
                messages={chat.messages}
                busy={chat.busy}
                onSend={chat.answer}
                focusComposer={() => chat.composerRef.current?.focus()}
              />
            </div>
            {/* A failure notice stays at the foot of the view (`ChatNow`). */}
            <div
              className={`text-left ${first("order-2")} ${started ? "mt-3" : ""} ${
                chat.status === "error" ? "roomy:sticky bottom-0 z-10" : ""
              }`}
            >
              <ChatNow status={chat.status} failure={chat.failure} onRetry={chat.retry} />
            </div>
            {started ? prompts : null}
          </div>
          <div
            className={`${first("order-3")} ${started ? "pt-2 pb-3" : "mt-6"} flex flex-col gap-3 text-left`}
          >
            <Composer
              // Before a first message there is no chat to make room for.
              oneLineWhenShort={started}
              onSend={chat.send}
              onStop={chat.stop}
              busy={chat.busy}
              inputRef={chat.composerRef}
              insertRef={insertWord}
              initialText={prefill}
              footer={
                <NearMeChip
                  onTown={(town) => insertWord.current?.(town) ?? false}
                  disabled={chat.busy}
                />
              }
            />
            <p className="text-text-secondary text-center text-sm">
              <span
                aria-hidden="true"
                className="bg-highlight mr-2 inline-block size-2 rounded-full align-middle"
              />
              Every figure shows its source and age · No account needed
            </p>
          </div>
          {started ? null : prompts}
        </main>
        {/* The privacy link: here from a wide screen (and during a conversation), below the map card otherwise. */}
        <SiteFooter
          className={started ? "justify-center" : "trip:flex hidden justify-center"}
          explore
        />
      </div>
      <section
        aria-label="Trip map"
        className={`trip:mx-0 trip:max-w-none trip:p-0 trip:py-(--space-map-surround) trip:pr-(--space-map-surround) mx-auto w-full max-w-[40rem] px-4 pb-6 sm:px-6 ${
          started ? "trip:block hidden" : ""
        }`}
      >
        <div className="border-border-primary trip:h-full relative h-80 overflow-hidden rounded-(--border-radius-map) border">
          <WelcomeMap variant={wide ? "frame" : "preview"} className="size-full" />
          {wide ? (
            <div
              data-map-card
              className="absolute bottom-[calc(var(--target-min)+1.5rem)] left-4 max-w-[calc(100%-2rem)]"
            >
              <TripMapCard variant="frame" />
            </div>
          ) : (
            <div className="absolute inset-x-0 bottom-0">
              <TripMapCard variant="preview" />
            </div>
          )}
        </div>
      </section>
      {started ? null : <SiteFooter className="trip:hidden justify-center pb-2" explore />}
    </div>
  );
}

function PromptPill({
  prompt,
  disabled,
  onPick,
}: {
  prompt: ExamplePrompt;
  disabled: boolean;
  onPick: (text: string) => void;
}) {
  const Icon = ICONS[prompt.icon];
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={() => onPick(prompt.text)}
      className="bg-bg-tertiary text-text-primary hover:bg-border-primary motion-ok:active:scale-[0.97] flex min-h-14 items-center gap-3 rounded-2xl px-4 py-2 text-left text-sm transition-[background-color,transform] duration-(--duration-fast) ease-(--easing-studio) disabled:opacity-60"
    >
      <Icon className="text-text-secondary size-5 shrink-0" aria-hidden="true" />
      {prompt.text}
    </button>
  );
}
