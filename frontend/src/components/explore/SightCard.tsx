import { ExternalLink } from "lucide-react";

import { NotKnownValue } from "@/components/widgets/NotKnown";
import { SourceLabel } from "@/components/widgets/SourceLabel";
import { httpUrl } from "@/components/widgets/WidgetParts";
import type { Sight, SourceLabelData } from "@/lib/explore";

import { CardShell } from "./CardShell";
import { sightId } from "./explorePins";

const KINDS: Record<Sight["kind"], string> = {
  attraction: "Attraction",
  museum: "Museum",
  gallery: "Gallery",
  viewpoint: "Viewpoint",
  castle: "Castle",
  monument: "Monument",
};

// Wikivoyage's text is CC BY-SA 4.0: the licence is named beside it, with a link to the guide page
// (data-sources.md, Wikivoyage row). A card with no summary shows none: no empty quote.
export const SUMMARY_LICENCE = "CC BY-SA 4.0";
// The licence itself, linked beside the text (CC BY-SA 4.0, section 3(a)(1)(C)).
export const SUMMARY_LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/";

export function SightCard({
  sight,
  labels,
  selected = false,
  onSelect,
}: {
  sight: Sight;
  // The OpenStreetMap label of the whole section.
  labels: SourceLabelData[];
  selected?: boolean;
  onSelect?: () => void;
}) {
  const site = httpUrl(sight.website);
  const guide = httpUrl(sight.summary_source?.source_url);
  return (
    <CardShell
      itemId={sightId(sight.osm_id)}
      eyebrow={`Sight · ${KINDS[sight.kind]}`}
      name={sight.name}
      selected={selected}
      onSelect={onSelect}
    >
      {sight.summary ? (
        <blockquote className="text-text-secondary border-border-primary border-l-2 pl-3 text-sm">
          <p>{sight.summary}</p>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 text-xs">
            <a
              href={SUMMARY_LICENCE_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="text-text-link inline-flex min-h-11 items-center underline"
            >
              {SUMMARY_LICENCE}
            </a>
            {guide ? (
              <a
                href={guide}
                target="_blank"
                rel="noopener noreferrer"
                className="text-text-link inline-flex min-h-11 items-center underline"
              >
                Read the guide
              </a>
            ) : null}
          </p>
        </blockquote>
      ) : null}
      <p className="text-sm">
        {sight.opening_hours ? (
          `Opening hours: ${sight.opening_hours}`
        ) : (
          <NotKnownValue label="Opening hours" />
        )}
      </p>
      {site ? (
        <a
          href={site}
          target="_blank"
          rel="noopener noreferrer"
          className="text-text-link inline-flex min-h-11 items-center gap-1 self-start text-sm underline"
        >
          Website
          <ExternalLink className="size-3.5" aria-hidden="true" />
        </a>
      ) : null}
      <div className="border-border-primary flex flex-col border-t pt-2">
        {labels.map((label) => (
          <SourceLabel touch key={`${label.status}-${label.source}`} label={label} />
        ))}
        {sight.summary_source ? <SourceLabel touch label={sight.summary_source} /> : null}
      </div>
    </CardShell>
  );
}
