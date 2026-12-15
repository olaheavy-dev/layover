import { Plus } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";

import { ComparisonStrip } from "@/components/howItWorks/ComparisonStrip";
import { PromisePills } from "@/components/howItWorks/PromisePills";
import { SampleLedger } from "@/components/howItWorks/SampleLedger";
import { SourcesDrawer } from "@/components/howItWorks/SourcesDrawer";
import { CONTAINER } from "@/components/layout/SectionIndex";
import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";
import { dayRoutes, shownRoute } from "@/components/map/marks/routes";
import { pinsOf } from "@/components/map/pins";
import { TripMap } from "@/components/map/TripMap";
import { NotKnownValue } from "@/components/widgets/NotKnown";
import { TimeProvider } from "@/components/widgets/TimeContext";
import { getSampleTrip, SAMPLE_TODAY, type Trip } from "@/lib/samples";

import { PROMISES, SOURCES, SOURCES_CHECKED } from "./content";

export const metadata: Metadata = { title: "How Layover works" };

// The page reads the sample trip through the API, which is not there at build, so it renders on
// each request (as the shared trip's page does).
export const instant = false;

const EYEBROW = "text-text-secondary text-xs font-semibold tracking-widest uppercase";
const PILL =
  "inline-flex min-h-11 items-center gap-2 rounded-full px-5 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio) motion-reduce:transition-none";
const DOT = (
  <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full bg-(--color-highlight)" />
);

// An unreadable sample is not an error page: the figures say "Not known" and the rest of the page
// stays (decision 0011, rule 4; plan Review Focus 1).
//
// `connection()` comes first and outside the `try`: it makes the page a request-time page. Without
// it, a failed read at build time would be caught here and the "Not known" page would be baked in
// for every visitor. Docs: https://nextjs.org/docs/app/api-reference/functions/connection
async function readSample(): Promise<Trip | null> {
  await connection();
  try {
    return await getSampleTrip();
  } catch {
    return null;
  }
}

// "How Layover works" (Page 4 review v7, approved 13 Dec 2026): a hero with a live map and a sample
// ledger, a row that shows how a comparison is labelled, the six promises, the sources drawer and
// an honest footer line. Every figure on it is the sample trip's, labelled "Sample trip" (owner's
// answer C1); the number of sources is the length of the list. No trip has been scored yet, so the
// footer says so and shows no result (AGENTS.md, "Evaluations at each gate").
export default async function HowItWorks() {
  const trip = await readSample();
  const intro = trip?.place_widgets.find((widget) => widget.kind === "place_intro");
  const photo = trip?.is_sample && intro?.state === "filled" ? (intro.photo ?? null) : null;
  // The map shows only where the sample has a position: nothing is drawn at a made-up place.
  const hasMap =
    trip !== null &&
    (pinsOf(trip).some((pin) => pin.kind === "hotel") || shownRoute(dayRoutes(trip.days)) !== null);
  const sourceCount = SOURCES.length;

  return (
    <TimeProvider now={SAMPLE_TODAY}>
      <div className="flex min-h-dvh flex-col">
        <SiteHeader
          current={null}
          className={`mx-auto w-full ${CONTAINER}`}
          end={
            <Link
              href="/"
              className={`${PILL} bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active`}
            >
              <Plus className="size-4" aria-hidden="true" />
              Plan a trip
            </Link>
          }
        />
        <main className="flex flex-1 flex-col">
          <div className={`mx-auto flex w-full flex-col gap-12 py-8 lg:gap-16 ${CONTAINER}`}>
            <section className="grid items-center gap-8 lg:grid-cols-2 lg:gap-12">
              <div className="flex flex-col gap-5">
                <p className={EYEBROW}>How Layover works</p>
                <h1 className="font-display text-[2.125rem] leading-tight font-medium lg:text-[3.25rem]">
                  Plan a trip with figures you can actually check.
                </h1>
                <p className="text-text-secondary max-w-[34rem] text-lg">
                  Describe a UK break or trip abroad in your own words. Layover pulls fares,
                  weather, travel advice, and day plans from licensed travel sources, always
                  labelled with where they came from.
                </p>
                <ul className="text-text-secondary flex flex-wrap gap-x-5 gap-y-1 text-sm">
                  <li className="inline-flex min-h-6 items-center gap-2">
                    {DOT}UK breaks &amp; abroad
                  </li>
                  <li className="inline-flex min-h-6 items-center gap-2">
                    {DOT}
                    {sourceCount} licensed sources
                  </li>
                  <li className="inline-flex min-h-6 items-center gap-2">
                    {DOT}Sandbox booking only
                  </li>
                </ul>
              </div>
              {hasMap && trip ? (
                <div
                  data-map-card
                  className="border-border-primary relative flex min-h-[34rem] flex-col justify-end overflow-hidden rounded-[22px] border lg:min-h-[30rem]"
                >
                  <div className="absolute inset-0">
                    <TripMap
                      trip={trip}
                      padding={{ top: 16, bottom: 56 }}
                      variant="banner"
                      className="size-full"
                    />
                  </div>
                  <div className="relative z-10 p-4 pb-16">
                    <SampleLedger trip={trip} />
                  </div>
                </div>
              ) : (
                <SampleLedger trip={trip} />
              )}
            </section>

            <hr className="border-border-primary" />

            <section className="grid items-center gap-8 lg:grid-cols-2 lg:gap-12">
              <div
                className={`border-border-primary relative flex min-h-[26rem] flex-col justify-end overflow-hidden rounded-[22px] border ${
                  photo ? "" : "bg-bg-tertiary"
                }`}
              >
                {photo ? (
                  // eslint-disable-next-line @next/next/no-img-element -- the photo is one fixed file of the sample trip; next/image would resize it through the image optimiser for no gain.
                  <img
                    src={photo.url}
                    alt={photo.alt}
                    className="absolute inset-0 size-full object-cover"
                  />
                ) : null}
                <div className="relative z-10 flex flex-col gap-2 p-4">
                  <ComparisonStrip trip={trip} />
                  {photo ? (
                    <p className="text-text-on-photo self-end rounded-full bg-black/55 px-3 text-xs">
                      Photo:{" "}
                      <a
                        href={photo.credit_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex min-h-11 items-center underline"
                      >
                        {photo.credit}
                      </a>
                      ,{" "}
                      <a
                        href={photo.licence_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex min-h-11 items-center underline"
                      >
                        {photo.licence}
                      </a>
                    </p>
                  ) : null}
                </div>
              </div>
              <div className="flex flex-col gap-5">
                <p className={EYEBROW}>How it checks your trip</p>
                <h2 className="font-display text-[1.75rem] leading-tight font-medium lg:text-4xl">
                  Real places side by side, never guessed by AI.
                </h2>
                <p className="text-text-secondary max-w-[34rem] text-lg">
                  Tell Layover what you want in plain words and confirm your brief before anything
                  is searched. Totals, currency conversions, and budget checks run in tested code.
                  When a source has no answer, Layover says “Not known” instead of £0.
                </p>
                <ul aria-label="What a figure's label can say" className="flex flex-wrap gap-2">
                  {["Live", "Cached, with age", "Not known (never £0)"].map((word) => (
                    <li
                      key={word}
                      className="border-border-primary bg-bg-tertiary inline-flex min-h-11 items-center rounded-full border px-4 text-sm font-medium"
                    >
                      {word}
                    </li>
                  ))}
                </ul>
                {trip ? null : (
                  <p className="text-sm">
                    <NotKnownValue label="The sample trip" />
                  </p>
                )}
              </div>
            </section>

            <hr className="border-border-primary" />

            <section aria-labelledby="promises-title" className="flex flex-col gap-4">
              <h2 id="promises-title" className={EYEBROW}>
                Six promises · {sourceCount} licensed sources (checked {SOURCES_CHECKED})
              </h2>
              <div className="flex flex-col items-start justify-between gap-4 lg:flex-row lg:items-start">
                <PromisePills promises={PROMISES} />
                <div className="w-full lg:w-auto lg:shrink-0">
                  <SourcesDrawer sources={SOURCES} />
                </div>
              </div>
            </section>

            <hr className="border-border-primary" />

            <section aria-labelledby="ready-title" className="flex flex-col gap-6">
              <div className="flex flex-col items-start justify-between gap-5 sm:flex-row sm:items-center">
                <h2
                  id="ready-title"
                  className="font-display text-[1.75rem] leading-tight font-medium lg:text-4xl"
                >
                  Ready for your next break?
                </h2>
                <div className="flex flex-wrap gap-3">
                  <Link
                    href="/explore"
                    className={`${PILL} border-border-control text-text-primary hover:bg-bg-tertiary border`}
                  >
                    Explore places
                  </Link>
                  <Link
                    href="/"
                    className={`${PILL} bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active`}
                  >
                    <Plus className="size-4" aria-hidden="true" />
                    Start planning
                  </Link>
                </div>
              </div>
              <p className="text-text-secondary text-sm">
                No evaluation results yet. Booking runs in sandbox mode only (no real booking or
                payment).
              </p>
            </section>
          </div>
        </main>
        <SiteFooter className={`mx-auto w-full justify-start ${CONTAINER}`} flush />
      </div>
    </TimeProvider>
  );
}
