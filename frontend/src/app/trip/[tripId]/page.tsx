import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";

import { Canvas } from "@/components/layout/Canvas";
import { TopBar } from "@/components/layout/TopBar";
import { SampleBanner } from "@/components/layout/SampleBanner";
import { sectionsOf } from "@/components/trip/sections";
import { TripSections } from "@/components/trip/TripSections";
import { Workspace } from "@/components/trip/Workspace";
import { TimeProvider } from "@/components/widgets/TimeContext";
import { workingTripId } from "@/lib/links";
import { getSampleTrip, SAMPLE_TODAY, SAMPLE_TRIP_ID } from "@/lib/samples";
import { toChatMessages } from "@/lib/trips";
import { getWorkingTrip } from "@/lib/workingTrip";

// One API call per request, shared by the title and the page.
const sampleTrip = cache(getSampleTrip);
const workingTrip = cache(getWorkingTrip);

// A working trip's name before the brief has one.
const UNNAMED_TRIP = "A new trip";

// The page reads the API, which is not there at build, so it renders on each request.
// The status and headers are sent at once; the body waits for the API, so an API error shows the
// error page and not a half-drawn trip. A working trip the backend doesn't have is answered with
// 404 by the proxy (src/proxy.ts) before this runs; `notFound()` here is the second guard.
export const instant = false;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ tripId: string }>;
}): Promise<Metadata> {
  const { tripId } = await params;
  if (tripId === SAMPLE_TRIP_ID) return { title: (await sampleTrip()).name };
  if (workingTripId(`/trip/${tripId}`) === null) notFound();
  const trip = await workingTrip(tripId);
  if (!trip) notFound();
  return { title: trip.brief?.trip_name ?? UNNAMED_TRIP };
}

export default async function TripPage({ params }: { params: Promise<{ tripId: string }> }) {
  const { tripId } = await params;
  if (tripId === SAMPLE_TRIP_ID) return samplePage(await sampleTrip());
  if (workingTripId(`/trip/${tripId}`) === null) notFound();
  const trip = await workingTrip(tripId);
  if (!trip) notFound();
  const name = trip.brief?.trip_name ?? UNNAMED_TRIP;
  // A working trip: the chat, connected, with the messages so far. The canvas stays empty until
  // the map-first trip layout (#166) puts the brief and the rest of the trip on it.
  return (
    <Workspace
      chat={{ tripId: trip.id, initialMessages: toChatMessages(trip.messages) }}
      top={<TopBar tripName={name} nameAs="h1" />}
      canvas={<Canvas />}
    />
  );
}

function samplePage(trip: Awaited<ReturnType<typeof getSampleTrip>>) {
  const factsReady = trip.place_widgets.filter((widget) => widget.state === "filled").length;
  return (
    <TimeProvider now={SAMPLE_TODAY}>
      <Workspace
        trip={{ name: trip.name, factsReady }}
        top={
          <TopBar tripName={trip.name} nameAs="h1">
            <SampleBanner />
          </TopBar>
        }
        canvas={
          <Canvas sections={sectionsOf(trip)} place={trip.chosen_place ?? undefined}>
            <TripSections trip={trip} />
          </Canvas>
        }
      />
    </TimeProvider>
  );
}
