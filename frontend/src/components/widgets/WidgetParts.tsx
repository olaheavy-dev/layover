import type { ReactNode } from "react";

import { LoadingRegion } from "./InChatLog";

// Buttons and links shared by the widgets. They are plain controls over Layover's tokens.
// In the chat, some send the traveller's answer (components/chat/actions.tsx); the rest are not
// wired to the backend yet.
const BASE =
  "aria-disabled:cursor-default aria-disabled:opacity-60 inline-flex min-h-11 items-center justify-center gap-1.5 text-sm font-medium focus-visible:outline-2 disabled:cursor-default disabled:opacity-60 motion-ok:transition-colors motion-ok:duration-200";

const VARIANTS = {
  primary:
    "bg-bg-inverse text-text-inverse enabled:hover:opacity-90 disabled:bg-bg-tertiary disabled:text-text-secondary rounded-full px-5",
  secondary:
    "border-border-control text-text-primary enabled:hover:bg-bg-tertiary rounded-full border px-5",
  link: "text-text-link px-1 underline",
} as const;

export function ActionButton({
  variant,
  label,
  icon,
  onClick,
  disabled = false,
  busy = false,
  iconOnlyOnPhone = false,
  describedBy,
  children,
}: {
  variant: keyof typeof VARIANTS;
  label?: string;
  icon?: ReactNode;
  onClick?: (event?: React.MouseEvent<HTMLButtonElement>) => void;
  disabled?: boolean;
  // Working: the button looks dimmed and ignores presses but stays a button the keyboard is on
  // (`aria-disabled`, not `disabled`), so focus is not lost while it works.
  busy?: boolean;
  // Below `sm` only the icon shows, in a 44 px square; the words stay as the accessible name.
  iconOnlyOnPhone?: boolean;
  // The id of what the button is about, when its words alone do not say.
  describedBy?: string;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      className={`${BASE} ${iconOnlyOnPhone ? `min-w-11 ${VARIANTS[variant].replace("px-5", "px-0 sm:px-5")}` : VARIANTS[variant]}`}
      aria-label={label}
      aria-describedby={describedBy}
      onClick={busy ? undefined : onClick}
      aria-disabled={busy || undefined}
      disabled={disabled}
    >
      {icon}
      {iconOnlyOnPhone ? (
        <span className="sr-only whitespace-nowrap sm:not-sr-only">{children}</span>
      ) : (
        children
      )}
    </button>
  );
}

// Only http and https addresses become links (the one link check every widget uses).
export function httpUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

// A link out. An address that is missing or not http(s) gives no link and no text: a link label
// with nowhere to go would only look broken.
export function ActionLink({
  href,
  icon,
  paragraph = false,
  children,
}: {
  href: string | null | undefined;
  icon?: ReactNode;
  // Wrap the link in its own paragraph; the paragraph goes too when there is no link.
  paragraph?: boolean;
  children: ReactNode;
}) {
  const target = httpUrl(href);
  if (!target) return null;
  const link = (
    <a
      href={target}
      target="_blank"
      rel="noopener noreferrer"
      className="text-text-link inline-flex min-h-11 items-center gap-1.5 text-sm underline"
    >
      {children}
      {icon}
    </a>
  );
  return paragraph ? <p>{link}</p> : link;
}

export function Actions({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-center gap-2">{children}</div>;
}

export function Chips({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ul className="flex flex-wrap gap-2" aria-label={label}>
      {children}
    </ul>
  );
}

export const CHIP =
  "bg-bg-tertiary text-text-primary border-border-primary inline-flex min-h-9 items-center rounded-full border px-3 text-sm";

// A calm notice pill: a sandbox label, the web-search notice, "Not known". The tint is the design
// token --tint-surface-pill (docs/design/tokens.css).
export const NOTICE_PILL =
  "bg-(--tint-surface-pill) text-text-primary border-border-primary inline-flex items-center gap-1.5 self-start rounded-full border px-3 py-1.5 text-sm font-medium";

// An editable chip (a button): a 44 px pill with an outline strong enough to see (3:1, WCAG 1.4.11)
// and its own hover tint, so it never matches the card it sits on.
export const CHIP_BUTTON =
  "bg-bg-tertiary text-text-primary border-border-control inline-flex min-h-11 items-center gap-1.5 rounded-full border px-4 text-sm enabled:hover:bg-(--tint-surface-chip) disabled:cursor-default disabled:opacity-60 motion-ok:transition-colors motion-ok:duration-200";

// The shapes a loading placeholder takes, each a fixed height so the filled content replaces it
// without moving the page (#324): a text line, a 44 px row, a card and a pill.
const SKELETON_SHAPES = {
  line: "h-4 rounded-sm",
  row: "h-11 rounded-choice",
  card: "h-32 rounded-md",
  pill: "h-6 rounded-full",
  // A 44 px button (`ActionButton`), its width set by the caller.
  button: "h-11 rounded-full",
} as const;

// What every placeholder bar is painted with: the surface colour and the shimmer, a slow sweep of
// the surface colours run only through `motion-ok:` (see `@keyframes skeleton-shimmer` in
// globals.css), so with reduced motion it stands still (WCAG 2.3.3). The sweep takes four times
// the slow motion token.
export const SKELETON_FILL = `bg-bg-tertiary bg-[linear-gradient(90deg,var(--color-bg-tertiary)_25%,var(--color-bg-primary)_50%,var(--color-bg-tertiary)_75%)] bg-[length:200%_100%] motion-ok:animate-[skeleton-shimmer_calc(var(--duration-slow)*4)_var(--easing-default)_infinite]`;

// A placeholder for a run of text: a bar of invisible text, so it wraps and measures about as the
// real text would at any width. The text only gives the bar its length and its spaces: every
// digit and pound sign becomes a figure space (U+2007, as wide as a digit in the page's fonts) and
// a degree sign becomes "º", so no figure is in the page. A letter in their place is wider or
// narrower than the figure, and the line can then wrap where the real one does not. Hidden from
// screen readers.
export function TextBar({ children }: { children: string }) {
  return (
    <span
      className={`${SKELETON_FILL} rounded-sm box-decoration-clone text-transparent select-none`}
      aria-hidden="true"
    >
      {children.replace(/[\d£]/g, "\u2007").replace(/°/g, "º")}
    </span>
  );
}

// A source label as bars, built like `SourceLabel` (a status with its icon, then the source's name,
// side by side) so it wraps as the label will.
export function SourceBars({
  status,
  name,
  link = false,
}: {
  status: string;
  name: string;
  // The source is a link: in a row its box is 44 px tall (`SourceLabel` with `touch`).
  link?: boolean;
}) {
  return (
    <span
      className={`inline-flex flex-nowrap gap-x-1.5 text-xs ${link ? "items-center" : "items-start"}`}
      aria-hidden="true"
    >
      <span className="inline-flex min-h-6 items-start gap-1 py-1">
        {/* The size of the status icon in `SourceLabel` (`size-3`), so the label wraps as it will. */}
        <span className="size-3 shrink-0" />
        <span>
          <TextBar>{status}</TextBar>
        </span>
      </span>
      <span className={link ? "inline-flex min-h-11 items-center" : "min-h-6"}>
        <TextBar>{name}</TextBar>
      </span>
    </span>
  );
}

// The body of a loading card (#393): the shape of the filled body made of `TextBar`s and boxes, so
// the card keeps its height. `announce` is what screen readers hear (the same "Loading {title}"
// the plain loading card says); the shape itself is hidden from them. No figure is in it: the
// bars only give lengths.
export function LoadingBody({
  announce,
  className = "flex flex-col gap-3",
  children,
}: {
  announce: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <LoadingRegion>
      <span className="sr-only">{announce}</span>
      <div className={className} aria-hidden="true">
        {children}
      </div>
    </LoadingRegion>
  );
}

export function Skeleton({
  shape = "line",
  className = "",
}: {
  shape?: keyof typeof SKELETON_SHAPES;
  className?: string;
}) {
  return (
    <div className={`${SKELETON_FILL} ${SKELETON_SHAPES[shape]} ${className}`} aria-hidden="true" />
  );
}
