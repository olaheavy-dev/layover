import { ArrowUpRight } from "lucide-react";
import Link from "next/link";

import type { Trip } from "@/lib/samples";

import { NotKnown } from "../widgets/NotKnown";
import { RetryButton } from "../widgets/FactContext";
import { LoadingRegion } from "../widgets/InChatLog";
import { ErrorNote } from "../widgets/PlaceParts";
import { SourceBars, TextBar } from "../widgets/WidgetParts";
import { SourceLabel } from "../widgets/SourceLabel";
import { exploreHref } from "@/lib/explore";

type Intro = Extract<Trip["place_widgets"][number], { kind: "place_intro" }>;

// The text of a link in the credit line: a 44 px hit area, as every link is.
export const CREDIT_LINK = "inline-flex min-h-11 items-center underline";

// The darkening behind the name and hero line. Every stop that reaches the text is at least 50%
// of the scrim colour, so white text over even a pure white photo pixel is about 3.6:1 (WCAG
// 1.4.3, large text 3:1): about (132, 134, 140) has relative luminance 0.24, and 1.05 / 0.29 = 3.6.
// PlaceHero.test.tsx pins the stops.
export const SCRIM =
  "linear-gradient(to top, color-mix(in srgb, var(--color-scrim) 88%, transparent) 0%, color-mix(in srgb, var(--color-scrim) 70%, transparent) 40%, color-mix(in srgb, var(--color-scrim) 50%, transparent) 70%, color-mix(in srgb, var(--color-scrim) 0%, transparent) 100%)";

// What the loading introduction holds room for: two paragraphs of 479 and 311 characters, the
// shape of Wikivoyage's opening as recorded for Lisbon
// (backend/tests/recorded/wikivoyage/intro-lisbon.json). Filler, never shown: a longer or shorter
// introduction still moves what is below it.
const filler = (length: number) => "Sample words of an introduction. ".repeat(20).slice(0, length);
export const USUAL_INTRO = [filler(479), filler(311)] as const;

// The parts of the introduction, on their own so the gallery can measure one against the other
// without a second heading of the place (e2e/loading.spec.ts).
export function IntroLoading({ place }: { place: string }) {
  return (
    <LoadingRegion className="flex flex-col gap-3">
      <span className="sr-only">Loading the introduction to {place}</span>
      <blockquote
        className="border-border-primary flex flex-col gap-2 border-l-2 pl-3"
        aria-hidden="true"
      >
        {USUAL_INTRO.map((text) => (
          <p key={text.length}>
            <TextBar>{text}</TextBar>
          </p>
        ))}
      </blockquote>
      <div className="flex flex-col gap-1 text-xs">
        <SourceBars status="Cached" name="Wikivoyage, Lisbon" />
      </div>
    </LoadingRegion>
  );
}

export function IntroQuote({ paragraphs }: { paragraphs: readonly string[] }) {
  return (
    <blockquote className="border-border-primary flex flex-col gap-2 border-l-2 pl-3">
      {paragraphs.map((text, index) => (
        <p key={index}>{text}</p>
      ))}
    </blockquote>
  );
}

export function IntroSources({ labels }: { labels: Intro["sources"] }) {
  return (
    <div className="text-text-secondary flex flex-col gap-1 text-xs">
      {labels.map((label, index) => (
        <SourceLabel key={index} label={label} />
      ))}
    </div>
  );
}

// The top of the place section (Page 2 review): the place's name in the serif face, the intro's
// one-line hero line with its source label, and the intro's Wikivoyage paragraphs under it (owner's
// answer to P2: "the place paragraphs stay under the hero"). When the intro carries a photo and the
// trip is the sample trip (`sample`), the photo shows behind the name with its credit and
// licence (owner's answer to N1: only the sample trip has a photo until the photo source is
// chosen, so a real trip never draws one, and a null photo is just the title band with no empty
// frame). The name is the section's heading, so the section index can focus it.
export function PlaceHero({
  intro,
  place,
  sample,
  kicker = "The place you chose",
}: {
  intro: Intro | null;
  place: string;
  sample: boolean;
  kicker?: string;
}) {
  const photo = sample ? (intro?.photo ?? null) : null;
  const filled = intro?.state === "filled";
  const hero = filled ? (intro.hero_line ?? null) : null;
  const paragraphs = filled ? (intro.paragraphs ?? []) : [];
  const unmatched = filled && intro.intro_source === "wikipedia" && intro.guide_unmatched;
  return (
    <div data-place-hero className="flex flex-col gap-3">
      <p className="text-text-secondary text-xs font-medium tracking-wide uppercase">{kicker}</p>
      <div
        className={`relative flex flex-col justify-end gap-1 overflow-hidden rounded-2xl ${
          photo ? "min-h-56 p-4" : ""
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
        <h2
          id="place-title"
          tabIndex={-1}
          className={`font-display relative scroll-mt-16 text-3xl font-semibold ${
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
      {intro?.state === "loading" ? <IntroLoading place={place} /> : null}
      {intro?.state === "error" ? (
        <ErrorNote message="Layover could not read the Wikivoyage guide just now. No introduction is shown." />
      ) : null}
      <RetryButton describedBy="place-title" />
      {intro?.state === "empty" ? (
        <p className="text-text-secondary text-sm">Nothing to show yet</p>
      ) : null}
      {intro?.state === "not_known" ? (
        <NotKnown missing={intro.missing ?? `an introduction to ${place}`} />
      ) : null}
      {filled && paragraphs.length === 0 ? (
        <NotKnown missing={intro.missing ?? `an introduction to ${place}`} />
      ) : null}
      {paragraphs.length > 0 ? <IntroQuote paragraphs={paragraphs} /> : null}
      {unmatched ? (
        <p className="text-text-secondary text-sm">
          Layover could not match a Wikivoyage guide to this place, so it used Wikipedia.
        </p>
      ) : null}
      {intro && intro.state !== "loading" && intro.sources.length > 0 ? (
        <IntroSources labels={intro.sources} />
      ) : null}
      {photo ? (
        <p className="text-text-secondary text-xs">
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
      <Link
        href={exploreHref(place)}
        className="border-border-primary bg-bg-secondary hover:bg-bg-tertiary inline-flex min-h-11 w-fit items-center gap-1.5 rounded-full border px-4 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio)"
      >
        Explore {place}
        <ArrowUpRight className="size-4" aria-hidden="true" />
      </Link>
    </div>
  );
}
