import { ArrowUpRight } from "lucide-react";
import Link from "next/link";

import type { Trip } from "@/lib/samples";

import { NotKnown } from "../widgets/NotKnown";
import { SourceLabel } from "../widgets/SourceLabel";

type Intro = Extract<Trip["place_widgets"][number], { kind: "place_intro" }>;

// The top of the place section (Page 2 review): the place's name in the serif face, the intro's
// one-line hero line with its source label, and, when the intro carries a photo, the photo with
// its credit and licence (owner's answer to N1: only the sample trip has one until the photo
// source is chosen, so a null photo is just the title band with no empty frame). The intro's longer
// paragraphs are not drawn here (owner's answer to P2). The name is the section's heading, so the
// section index can focus it.
export function PlaceHero({
  intro,
  place,
  kicker = "The place you chose",
}: {
  intro: Intro | null;
  place: string;
  kicker?: string;
}) {
  const photo = intro?.photo ?? null;
  const hero = intro?.state === "filled" ? (intro.hero_line ?? null) : null;
  const wikipedia = intro?.state === "filled" && intro.intro_source === "wikipedia";
  return (
    <div className="flex flex-col gap-3">
      <div
        className={`relative flex flex-col justify-end gap-1 overflow-hidden rounded-2xl ${
          photo ? "min-h-48 p-4" : ""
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
            aria-hidden="true"
            className="absolute inset-0"
            style={{ backgroundImage: "var(--scrim-photo)" }}
          />
        ) : null}
        <p
          className={`relative text-xs font-medium tracking-wide uppercase ${
            photo ? "text-text-on-photo" : "text-text-secondary"
          }`}
        >
          {kicker}
        </p>
        <h2
          id="place-title"
          tabIndex={-1}
          className={`font-display relative text-3xl font-semibold ${
            photo ? "text-text-on-photo" : ""
          }`}
        >
          {place}
        </h2>
        {hero ? (
          <p className={`font-display relative text-lg ${photo ? "text-text-on-photo" : ""}`}>
            {hero}
          </p>
        ) : null}
      </div>
      {intro?.state === "error" ? (
        <p className="text-sm">
          Unavailable. Layover could not read the Wikivoyage guide just now. No introduction is
          shown.
        </p>
      ) : null}
      {intro?.state === "not_known" ? (
        <NotKnown missing={intro.missing ?? `an introduction to ${place}`} />
      ) : null}
      {wikipedia ? (
        <p className="text-text-secondary text-sm">
          Wikivoyage has no guide for this place, so Layover used Wikipedia.
        </p>
      ) : null}
      {intro && intro.state !== "loading" && intro.sources.length > 0 ? (
        <div className="text-text-secondary flex flex-col gap-1 text-xs">
          {intro.sources.map((label, index) => (
            <SourceLabel key={index} label={label} />
          ))}
        </div>
      ) : null}
      {photo ? (
        <p className="text-text-secondary text-xs">
          Photo:{" "}
          <a href={photo.credit_url} target="_blank" rel="noreferrer" className="underline">
            {photo.credit}
          </a>
          ,{" "}
          <a href={photo.licence_url} target="_blank" rel="noreferrer" className="underline">
            {photo.licence}
          </a>
        </p>
      ) : null}
      <Link
        href="/explore"
        className="border-border-primary bg-bg-secondary hover:bg-bg-tertiary inline-flex min-h-11 w-fit items-center gap-1.5 rounded-full border px-4 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio)"
      >
        Explore {place}
        <ArrowUpRight className="size-4" aria-hidden="true" />
      </Link>
    </div>
  );
}
