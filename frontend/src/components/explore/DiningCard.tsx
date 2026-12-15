import { ExternalLink } from "lucide-react";

import { NotKnownValue } from "@/components/widgets/NotKnown";
import { SourceLabel } from "@/components/widgets/SourceLabel";
import { shortDate } from "@/components/widgets/format";
import { httpUrl } from "@/components/widgets/WidgetParts";
import { fhrsDescriptor, type DiningVenue, type SourceLabelData } from "@/lib/explore";

import { CardShell } from "./CardShell";
import { diningId } from "./explorePins";

const TYPES: Record<DiningVenue["venue_type"], string> = {
  restaurant: "Restaurant",
  cafe: "Cafe",
  pub: "Pub",
};

// What OpenStreetMap's `diet:*` values mean, as tagged. A tag that says "no" is shown as "No"
// because someone tagged it; a tag that is missing is "Not known", never "No" (decision 0011 rule 4).
const DIET_VALUES: Record<string, string> = {
  yes: "Yes",
  only: "Only",
  limited: "Limited",
  no: "No",
};
const DIETS: [string, string][] = [
  ["vegetarian", "Vegetarian options"],
  ["vegan", "Vegan options"],
];

export const OGL_LINE =
  "Contains public sector information licensed under the Open Government Licence v3.0.";

function Hygiene({ venue }: { venue: DiningVenue }) {
  if (venue.hygiene_status === "not_in_scheme") return null;
  if (venue.hygiene_status === "not_known") return <NotKnownValue label="Hygiene rating" />;
  if (venue.hygiene_status === "unavailable") {
    return <p className="text-status-warning text-sm">Hygiene rating: Unavailable</p>;
  }
  const rating = venue.hygiene;
  if (!rating) return <NotKnownValue label="Hygiene rating" />;
  // The value is shown as given: "0" stays 0. No stars, ever.
  const words = rating.scheme === "FHRS" ? fhrsDescriptor(rating.value) : null;
  const date = rating.rating_date ? shortDate(rating.rating_date.slice(0, 10)) : null;
  return (
    <div className="flex flex-col gap-1 text-sm">
      <p className="font-medium">
        Hygiene rating: {rating.scheme} {rating.value}
        {words ? ` (${words})` : ""}
      </p>
      <p className="text-text-secondary flex flex-wrap items-center gap-x-2 text-xs">
        {date ? (
          <span>{rating.scheme === "FHIS" ? `Checked ${date}` : `Inspected ${date}`}</span>
        ) : null}
        <SourceLabel touch label={rating.source} />
      </p>
      <p className="text-text-secondary text-xs">{OGL_LINE}</p>
    </div>
  );
}

export function DiningCard({
  venue,
  labels,
  selected = false,
  onSelect,
}: {
  venue: DiningVenue;
  labels: SourceLabelData[];
  selected?: boolean;
  onSelect?: () => void;
}) {
  const site = httpUrl(venue.website);
  const extra = Object.keys(venue.diet).filter((key) => !DIETS.some(([id]) => id === key));
  return (
    <CardShell
      itemId={diningId(venue.osm_id)}
      eyebrow={`Dining · ${TYPES[venue.venue_type]}`}
      name={venue.name}
      selected={selected}
      onSelect={onSelect}
    >
      <p className="text-text-secondary text-sm">
        {venue.cuisine && venue.cuisine.length > 0 ? (
          `Cuisine: ${venue.cuisine.join(", ")}`
        ) : (
          <NotKnownValue label="Cuisine" />
        )}
      </p>
      <div className="flex flex-col gap-1 text-sm">
        {venue.opening_hours ? (
          <p>Opening hours: {venue.opening_hours}</p>
        ) : (
          <NotKnownValue label="Opening hours" />
        )}
        {DIETS.map(([key, label]) => {
          const value = venue.diet[key];
          return value ? (
            <p key={key}>
              {label}: {DIET_VALUES[value] ?? value}
            </p>
          ) : (
            <NotKnownValue key={key} label={label} />
          );
        })}
        {extra.map((key) => (
          <p key={key}>
            {key.charAt(0).toUpperCase() + key.slice(1).replaceAll("_", " ")}:{" "}
            {DIET_VALUES[venue.diet[key] ?? ""] ?? venue.diet[key]}
          </p>
        ))}
      </div>
      <Hygiene venue={venue} />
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
      </div>
    </CardShell>
  );
}
