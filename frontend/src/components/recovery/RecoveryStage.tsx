import Image from "next/image";

import { CONTAINER } from "@/components/layout/SectionIndex";

// The shared stage of the recovery pages (Page 5 review v1): an illustration floated on the page
// (no box), an optional kicker, a heading, words and actions. Used by the 404 page, the error pages
// and the limit-reached notice.
//
// The art has a fixed width and height so the page never shifts when it loads. The sizes are the
// files' own (494 x 434 and 578 x 378 px, docs/assets/README.md) shown at a fixed width, so the
// ratio is kept. The alt text describes the picture; it carries no words of its own.
const ART = {
  "lost-link": {
    src: "/illustrations/lost-link.webp",
    alt: "A brass compass, a luggage tag on a cord and a folded paper map.",
    ratio: 434 / 494,
  },
  "paused-journey": {
    src: "/illustrations/paused-journey.webp",
    alt: "A vintage amber suitcase resting beside a steaming cup of coffee.",
    ratio: 378 / 578,
  },
} as const;

export type RecoveryArt = keyof typeof ART;

// Pills at 44 px (the target minimum), in the Studio & Map grammar.
const PILL =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full px-5 text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio) motion-reduce:transition-none";
export const PRIMARY_PILL = `${PILL} bg-accent-primary text-text-on-accent hover:bg-accent-primary-hover active:bg-accent-primary-active`;
export const SECONDARY_PILL = `${PILL} border-border-control text-text-primary hover:bg-bg-tertiary border`;

// The page shell: an optional header in the shared 1200 px container (gutters 16, 24 and 32 px, so
// 152 px at 1440), and a centred main.
export function RecoveryShell({
  header,
  children,
}: {
  header?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-dvh flex-col">
      {header ? <div className={`mx-auto w-full ${CONTAINER}`}>{header}</div> : null}
      <main
        className={`mx-auto flex w-full flex-1 flex-col items-center justify-center py-10 ${CONTAINER}`}
      >
        {children}
      </main>
    </div>
  );
}

export function RecoveryStage({
  art,
  kicker,
  title,
  titleAs,
  titleId,
  actions,
  children,
  plain = false,
  compact = titleAs === "h3",
}: {
  art: RecoveryArt;
  kicker?: string;
  title: string;
  titleAs: "h1" | "h3";
  titleId?: string;
  actions: React.ReactNode;
  children: React.ReactNode;
  // A plain <img>, for global-error, which must not depend on anything the layout provides.
  plain?: boolean;
  // Art beside a small heading, for a notice inside a page. Default: when the title is an h3.
  compact?: boolean;
}) {
  const { src, alt, ratio } = ART[art];
  const width = compact ? 120 : 260;
  const height = Math.round(width * ratio);
  const Heading = titleAs;
  const picture = plain ? (
    // eslint-disable-next-line @next/next/no-img-element -- global-error stays free of next/image
    <img src={src} alt={alt} width={width} height={height} className="h-auto max-w-full" />
  ) : (
    <Image
      src={src}
      alt={alt}
      width={width}
      height={height}
      unoptimized
      className="h-auto max-w-full"
    />
  );
  const heading = (
    <Heading
      id={titleId}
      className={`font-display font-semibold ${compact ? "text-lg" : "text-3xl sm:text-4xl"}`}
    >
      {title}
    </Heading>
  );
  if (compact) {
    return (
      <div className="flex flex-col gap-3">
        <div className="flex items-center gap-4">
          <div className="shrink-0">{picture}</div>
          {heading}
        </div>
        {children}
        {actions}
      </div>
    );
  }
  return (
    <div className="flex max-w-xl flex-col items-center gap-4 text-center">
      {picture}
      {kicker ? (
        <p className="text-text-secondary text-xs font-semibold tracking-widest uppercase">
          {kicker}
        </p>
      ) : null}
      {heading}
      <div className="text-text-secondary flex flex-col gap-3 text-base">{children}</div>
      <div className="flex flex-wrap items-center justify-center gap-3">{actions}</div>
    </div>
  );
}
