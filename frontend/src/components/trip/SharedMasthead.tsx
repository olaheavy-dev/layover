import { ArrowUpRight } from "lucide-react";
import Link from "next/link";

import { dayRoutes, shownRoute } from "@/components/map/marks/routes";
import { pinsOf } from "@/components/map/pins";
import { TripMap } from "@/components/map/TripMap";
import { SourceLabel, SourceNotKnown } from "@/components/widgets/SourceLabel";
import type { Trip } from "@/lib/samples";

import { CREDIT_LINK, SCRIM } from "./PlaceHero";
import { placeParts } from "./sections";
import { exploreHref } from "@/lib/explore";

// The shared trip's masthead (Page 3 review): the trip's name as the page's one h1 over the place's
// photo, with the intro's hero line and its source label (as of the share date, through
// `TimeProvider`), and beside it a fixed map of the hotel and Day 1.
//
// The photo shows only for the sample trip, and only when its intro carries one (owner's answer to
// N1); a real shared trip shows the title band with no empty frame. The map shows only when the
// hotel or a day's stop has a position: nothing is drawn at a made-up place (decision 0011, rule 4).
// "Explore {place}" goes to the place's Explore page (owner's answer to N2; /explore when the name makes no slug). Without a map it sits under the title.
export function SharedMasthead({ trip }: { trip: Trip }) {
  const { intro } = placeParts(trip);
  const photo = trip.is_sample ? (intro?.photo ?? null) : null;
  const filled = intro?.state === "filled";
  const hero = filled ? (intro.hero_line ?? null) : null;
  const place = trip.chosen_place;
  const hasMap =
    pinsOf(trip).some((pin) => pin.kind === "hotel") || shownRoute(dayRoutes(trip.days)) !== null;
  const explore = place ? (
    <Link
      href={exploreHref(place)}
      className="border-border-primary bg-bg-secondary text-text-primary hover:bg-bg-tertiary inline-flex min-h-11 w-fit items-center gap-1.5 rounded-full border px-4 text-sm font-medium shadow-(--shadow-md) transition-colors duration-(--duration-fast) ease-(--easing-studio)"
    >
      Explore {place}
      <ArrowUpRight className="size-4" aria-hidden="true" />
    </Link>
  ) : null;
  const sources = intro && intro.state !== "loading" ? intro.sources : [];
  const on = photo ? "text-text-on-photo" : "";

  return (
    <div className={`grid gap-4 py-2 ${hasMap ? "md:grid-cols-[3fr_2fr]" : ""}`}>
      <div
        className={`relative flex flex-col gap-1 overflow-hidden rounded-2xl ${
          photo ? "min-h-72 justify-end p-5 md:min-h-96" : "gap-2 self-start py-2"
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
        {photo ? (
          <div
            data-photo-scrim
            aria-hidden="true"
            className="absolute inset-0"
            style={{ backgroundImage: SCRIM }}
          />
        ) : null}
        <h1 className={`font-display relative text-4xl font-semibold ${on}`}>{trip.name}</h1>
        {hero ? <p className={`font-display relative text-lg ${on}`}>{hero}</p> : null}
        {sources.length > 0 || filled ? (
          <div
            className={`relative flex flex-col gap-1 text-xs ${
              photo
                ? "bg-bg-secondary text-text-primary border-border-primary w-fit max-w-full rounded-lg border px-2 py-1"
                : "text-text-secondary"
            }`}
          >
            {sources.length > 0 ? (
              sources.map((label, index) => <SourceLabel key={index} label={label} />)
            ) : (
              // A filled introduction with no label still says so (decision 0011, rule 2).
              <SourceNotKnown />
            )}
          </div>
        ) : null}
        {photo ? (
          <p className="text-text-on-photo relative text-xs">
            Photo:{" "}
            <a href={photo.credit_url} target="_blank" rel="noreferrer" className={CREDIT_LINK}>
              {photo.credit}
            </a>
            ,{" "}
            <a href={photo.licence_url} target="_blank" rel="noreferrer" className={CREDIT_LINK}>
              {photo.licence}
            </a>
          </p>
        ) : null}
        {hasMap ? null : <div className="relative pt-1">{explore}</div>}
      </div>
      {hasMap ? (
        <div
          data-map-card
          className="border-border-primary relative min-h-72 overflow-hidden rounded-2xl border md:min-h-96"
        >
          {/* TripMap's own root is `relative`, so the box that fills the card is this wrapper. */}
          <div className="absolute inset-0">
            {/* The bottom padding keeps the hotel's name, under its pin, clear of the caption and the credit. */}
            <TripMap
              trip={trip}
              padding={{ top: 16, bottom: 56 }}
              variant="banner"
              placesLabel="Places in this trip"
              className="size-full"
            />
          </div>
          <div className="absolute top-3 right-3 z-10">{explore}</div>
        </div>
      ) : null}
    </div>
  );
}
