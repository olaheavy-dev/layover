import Link from "next/link";

// The summary card on the welcome map (approved words, welcome review v2; owner, 14 Dec 2026:
// "Keep approved words", on the condition that everything it promises works before Layover goes
// public). `frame` is the frosted card on the desktop map; `preview` puts the same words on the
// dark scrim at the foot of the phone and tablet map.
const SOURCES = [
  { label: "Live", mark: "bg-text-primary" },
  {
    label: "Cached",
    mark: "bg-[linear-gradient(90deg,var(--color-text-primary)_50%,transparent_50%)]",
  },
  { label: "Not known", mark: "" },
] as const;

export function TripMapCard({ variant }: { variant: "frame" | "preview" }) {
  if (variant === "preview") {
    return (
      <div className="text-text-on-photo pointer-events-none flex flex-col gap-1 bg-(image:--scrim-photo) px-4 pt-16 pb-4 sm:px-6">
        <p className="font-display text-xl font-semibold">Your trip builds on the map</p>
        <p className="text-sm">
          Compare places in the UK or abroad, check real fares, events and FCDO advice, and plan
          each day.
        </p>
      </div>
    );
  }
  return (
    <div className="bg-bg-secondary text-text-primary border-border-primary flex w-full max-w-[26rem] flex-col gap-3 rounded-2xl border p-5 shadow-(--shadow-map-card) supports-[backdrop-filter]:bg-(--color-surface-frost) supports-[backdrop-filter]:backdrop-blur-md motion-safe:animate-[card-settle_var(--duration-normal)_var(--easing-studio)_both]">
      <p className="font-display text-xl font-semibold">Your trip builds on the map</p>
      <p className="text-text-secondary text-sm">
        Compare places in the UK or abroad, check real fares, weather, events and FCDO advice, then
        map your days — or switch to Explore.
      </p>
      <div className="border-border-primary flex flex-wrap items-center justify-between gap-x-4 border-t pt-3 text-sm">
        <ul className="flex items-center gap-4" aria-label="Source labels">
          {SOURCES.map(({ label, mark }) => (
            <li key={label} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className={`border-text-primary size-2.5 rounded-full border ${mark}`}
              />
              <span className={label === "Not known" ? "italic" : ""}>{label}</span>
            </li>
          ))}
        </ul>
        <Link
          href="/how-it-works"
          className="text-text-link inline-flex min-h-11 items-center underline"
        >
          How Layover works <span aria-hidden="true">→</span>
        </Link>
      </div>
    </div>
  );
}
