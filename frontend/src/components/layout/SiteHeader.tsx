import { CircleHelp } from "lucide-react";
import Link from "next/link";

import { Logo } from "./Logo";

// The studio header (Page 1 review v2): the logo, a two-item `Plan | Explore` switcher, and the
// How it works link. It has no background and no padding of its own: the page that holds it sets the
// side gutters, so it sits flush in the studio column. A Server Component: it holds no state.
//
// `nav` and `end` let other pages reuse it: Page 2 puts New trip at the end, Page 3 drops the
// switcher and adds its own actions. `current` marks the page you are on with `aria-current`,
// and the switcher's current item is also drawn raised and bolder, so colour is never the only cue.
// The switcher shows from 640 px (`sm`) and is hidden below it on every page (owner, 20 Dec 2026,
// #389); a phone reaches Explore from the page (the footer's "Explore places", or a link in the page).
const SWITCH_LINK =
  "inline-flex min-h-11 items-center rounded-full px-4 text-sm transition-colors duration-(--duration-fast) ease-(--easing-studio)";

export function HowItWorksLink() {
  return (
    <Link
      href="/how-it-works"
      className="border-border-primary text-text-primary hover:bg-bg-tertiary inline-flex size-11 items-center justify-center gap-2 rounded-full border text-sm font-medium transition-colors duration-(--duration-fast) ease-(--easing-studio) sm:h-11 sm:w-auto sm:px-4"
    >
      <CircleHelp className="size-4 shrink-0" aria-hidden="true" />
      <span className="sr-only whitespace-nowrap sm:not-sr-only">How it works</span>
    </Link>
  );
}

export function SiteHeader({
  current,
  nav = true,
  end = <HowItWorksLink />,
  after,
  className = "",
}: {
  current: "plan" | "explore" | null;
  nav?: boolean;
  end?: React.ReactNode;
  // Beside the logo (Page 3's "Shared trip" badge); the caller sets its own spacing.
  after?: React.ReactNode;
  className?: string;
}) {
  return (
    <header className={`flex items-center justify-between gap-3 py-3 ${className}`}>
      <Link
        href="/"
        aria-label="Layover, home"
        className="inline-flex min-h-11 min-w-11 items-center"
      >
        <Logo />
      </Link>
      {after}
      {nav ? (
        <nav
          aria-label="Main"
          className="bg-bg-tertiary border-border-primary hidden items-center gap-1 rounded-full border p-1 sm:flex"
        >
          {(
            [
              ["plan", "Plan", "/"],
              ["explore", "Explore", "/explore"],
            ] as const
          ).map(([id, label, href]) => (
            <Link
              key={id}
              href={href}
              aria-current={current === id ? "page" : undefined}
              className={`${SWITCH_LINK} ${
                current === id
                  ? "bg-bg-secondary text-text-primary font-semibold shadow-(--shadow-sm)"
                  : "text-text-secondary hover:text-text-primary"
              }`}
            >
              {label}
            </Link>
          ))}
        </nav>
      ) : null}
      {end}
    </header>
  );
}
