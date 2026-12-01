"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { ChatColumn } from "@/components/layout/ChatColumn";
import { PhoneTabs, type PhoneView } from "@/components/layout/PhoneTabs";
import { TripStrip } from "@/components/layout/TripStrip";
import type { ChatMessage } from "@/lib/chat/client";
import { tripPath } from "@/lib/links";

// The two-column workspace: the chat on the left and the canvas on the right from 1024 px, each
// scrolling on its own. Below that, the Chat and Trip tabs show one at a time. The page gives the
// top bar and the canvas (both made on the server); this holds only which tab is open. `trip` is
// set once a trip exists: it puts the trip strip above the message box on the Chat tab. `chat`
// connects the chat to the backend: `tripId` null on the welcome page, where the first message
// that creates a trip opens that trip's page. Without it (the sample trip) the chat is offline.
export function Workspace({
  top,
  canvas,
  trip,
  welcome = false,
  chat,
}: {
  top: React.ReactNode;
  canvas: React.ReactNode;
  trip?: { name: string; factsReady: number };
  // On the welcome screen the welcome question is the page's h1. On a trip, the top bar owns it.
  welcome?: boolean;
  chat?: { tripId: string | null; initialMessages?: ChatMessage[] };
}) {
  const router = useRouter();
  const openTrip = useCallback((tripId: string) => router.push(tripPath(tripId)), [router]);
  // A trip link opens on the Trip tab (the board's first screen); the welcome screen has no trip yet.
  const [view, setView] = useState<PhoneView>(trip ? "trip" : "chat");
  return (
    <div className="relative flex h-dvh flex-col overflow-hidden">
      {top}
      <main className="flex min-h-0 flex-1 flex-col">
        <PhoneTabs view={view} onViewChange={setView} />
        <div className="flex min-h-0 flex-1 flex-col lg:grid lg:grid-cols-[minmax(22rem,2fr)_3fr] lg:grid-rows-[minmax(0,1fr)]">
          <div
            id="panel-chat"
            role="tabpanel"
            aria-labelledby="tab-chat"
            className={`${view === "chat" ? "flex" : "hidden"} border-border-primary min-h-0 flex-1 flex-col lg:flex lg:border-r`}
          >
            <ChatColumn
              headingAs={welcome ? "h1" : "h2"}
              chat={chat ? { ...chat, onTripCreated: openTrip } : undefined}
              strip={
                trip ? (
                  <TripStrip
                    name={trip.name}
                    factsReady={trip.factsReady}
                    onViewTrip={() => setView("trip")}
                  />
                ) : undefined
              }
            />
          </div>
          <div
            id="panel-trip"
            role="tabpanel"
            aria-labelledby="tab-trip"
            className={`${view === "trip" ? "flex" : "hidden"} min-h-0 flex-1 flex-col lg:flex`}
          >
            {canvas}
          </div>
        </div>
      </main>
    </div>
  );
}
