import type { ExploreResult, SourceLabelData } from "@/lib/explore";

import { DiningCard } from "./DiningCard";
import { diningId, sightId, type Filter } from "./explorePins";
import { SightCard } from "./SightCard";
import { SourceLabels } from "./SourceLabels";

export type SectionName = "dining" | "sights";

const TITLES: Record<SectionName, string> = { dining: "Dining", sights: "Sights" };
// An empty section names its source and never shows a "0" (decision 0011, rule 4). The words are a
// draft for the owner's copy review.
const EMPTY: Record<SectionName, string> = {
  dining: "OpenStreetMap lists no places to eat here.",
  sights: "OpenStreetMap lists no sights here.",
};

function Banner({
  section,
  sources,
  reason,
  retrying,
  onRetry,
}: {
  section: SectionName;
  sources: SourceLabelData[];
  reason: string | null;
  retrying: boolean;
  onRetry: () => void;
}) {
  const name = sources[0]?.source ?? "The source";
  return (
    <div
      role="alert"
      className="bg-bg-tertiary border-status-warning flex flex-col gap-3 rounded-2xl border p-4"
    >
      <div className="flex flex-col gap-1">
        <p className="text-status-warning font-semibold">{TITLES[section]} unavailable right now</p>
        <p className="text-text-secondary text-sm">
          {reason ?? `${name} did not answer. The other sections are still shown.`}
        </p>
        <SourceLabels labels={sources} />
      </div>
      {/* With no map position for the place, asking again cannot help, so there is no button. */}
      {reason ? null : (
        <button
          type="button"
          disabled={retrying}
          onClick={onRetry}
          className="border-border-control text-text-primary hover:bg-bg-tertiary inline-flex min-h-11 items-center self-start rounded-full border px-5 text-sm font-medium disabled:opacity-60"
        >
          {retrying ? "Trying again" : "Try again"}
        </button>
      )}
    </div>
  );
}

// An empty section still carries its source label, so a cached empty answer shows "Cached" and its
// age (decision 0011, rule 2).
function EmptySection({ text, sources }: { text: string; sources: SourceLabelData[] }) {
  return (
    <div className="flex flex-col gap-1">
      <p className="text-text-secondary text-sm">{text}</p>
      <SourceLabels labels={sources} />
    </div>
  );
}

export function ExploreSections({
  result,
  filter,
  selectedId,
  onSelect,
  onRetry,
  retrying = [],
}: {
  result: ExploreResult;
  filter: Filter;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onRetry: (section: SectionName) => void;
  retrying?: SectionName[];
}) {
  const reason = result.unavailable_reason;
  const show = (section: SectionName) => filter === "all" || filter === section;
  const wrap = (section: SectionName, body: React.ReactNode) => (
    <section key={section} aria-labelledby={`explore-${section}`} className="flex flex-col gap-3">
      <h2 id={`explore-${section}`} className="font-display text-2xl font-semibold">
        {TITLES[section]}
      </h2>
      {body}
    </section>
  );
  const banner = (section: SectionName, sources: SourceLabelData[]) => (
    <Banner
      section={section}
      sources={sources}
      reason={reason}
      retrying={retrying.includes(section)}
      onRetry={() => onRetry(section)}
    />
  );
  const { dining, sights } = result;
  return (
    <div className="flex flex-col gap-6">
      {show("dining")
        ? wrap(
            "dining",
            dining.state === "error" ? (
              banner("dining", dining.sources)
            ) : dining.state === "empty" ? (
              <EmptySection text={EMPTY.dining} sources={dining.sources} />
            ) : (
              <ul className="trip:grid-cols-1 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {dining.venues.map((venue) => (
                  <DiningCard
                    key={venue.osm_id}
                    venue={venue}
                    labels={dining.sources}
                    selected={selectedId === diningId(venue.osm_id)}
                    onSelect={() => onSelect(diningId(venue.osm_id))}
                  />
                ))}
              </ul>
            ),
          )
        : null}
      {show("sights")
        ? wrap(
            "sights",
            sights.state === "error" ? (
              banner("sights", sights.sources)
            ) : sights.state === "empty" ? (
              <EmptySection text={EMPTY.sights} sources={sights.sources} />
            ) : (
              <ul className="trip:grid-cols-1 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {sights.sights.map((sight) => (
                  <SightCard
                    key={sight.osm_id}
                    sight={sight}
                    labels={sights.sources}
                    selected={selectedId === sightId(sight.osm_id)}
                    onSelect={() => onSelect(sightId(sight.osm_id))}
                  />
                ))}
              </ul>
            ),
          )
        : null}
    </div>
  );
}
