import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache } from "react";

import { Canvas } from "@/components/layout/Canvas";
import { Section, SECTION_TITLES, sectionsOf } from "@/components/trip/sections";
import { TripSections } from "@/components/trip/TripSections";
import { Workspace } from "@/components/trip/Workspace";
import { Widget } from "@/components/widgets/Widget";
import { TimeProvider } from "@/components/widgets/TimeContext";
import { workingTripId } from "@/lib/links";
import { getSampleTrip, SAMPLE_TODAY, SAMPLE_TRIP_ID } from "@/lib/samples";
import { toChatMessages, tripNameOf } from "@/lib/trips";
import { getWorkingTrip } from "@/lib/workingTrip";

// One API call per request, shared by the title and the page.
const sampleTrip = cache(getSampleTrip);
const workingTrip = cache(getWorkingTrip);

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
  return { title: tripNameOf(trip) };
}

export default async function TripPage({ params }: { params: Promise<{ tripId: string }> }) {
  const { tripId } = await params;
  if (tripId === SAMPLE_TRIP_ID) return samplePage(await sampleTrip());
  if (workingTripId(`/trip/${tripId}`) === null) notFound();
  const trip = await workingTrip(tripId);
  if (!trip) notFound();
  const name = tripNameOf(trip);
  // A working trip: the chat, connected, with the messages so far, and the brief over the map. A
  // trip with only a brief has no places, so the map shows the Europe view and the panel shows
  // only Brief. The rest of the trip joins the panel as the chat builds it (#166).
  const brief = trip.brief;
  return (
    <Workspace
      name={name}
      sample={false}
      mapTrip={{ place_widgets: [] }}
      readyCount={0}
      initialView="chat"
      chat={{ tripId: trip.id, initialMessages: toChatMessages(trip.messages) }}
      canvas={
        brief ? (
          <Canvas sections={["brief"]}>
            <Section id="brief" title={SECTION_TITLES.brief}>
              <Widget widget={brief} />
            </Section>
          </Canvas>
        ) : (
          <Canvas />
        )
      }
    />
  );
}

function samplePage(trip: Awaited<ReturnType<typeof getSampleTrip>>) {
  // The map is not a fact: "8 ready" counts the facts the panel shows, so a map widget is left out.
  const readyCount = trip.place_widgets.filter(
    (widget) => widget.state === "filled" && widget.kind !== "map",
  ).length;
  return (
    <TimeProvider now={SAMPLE_TODAY}>
      <Workspace
        name={trip.name}
        sample
        mapTrip={trip}
        place={trip.chosen_place ?? undefined}
        readyCount={readyCount}
        initialView="trip"
        canvas={
          <Canvas sections={sectionsOf(trip)} place={trip.chosen_place ?? undefined}>
            <TripSections trip={trip} />
          </Canvas>
        }
      />
    </TimeProvider>
  );
}
