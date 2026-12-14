import { chipsOf } from "@/components/widgets/briefChips";
import { plural } from "@/components/widgets/format";
import { placesOf, PlaceList } from "@/components/widgets/MapWidget";
import { SourceLabel } from "@/components/widgets/SourceLabel";
import { ROW_KINDS, Widget } from "@/components/widgets/Widget";
import type { Trip } from "@/lib/samples";

import { arcsOf } from "@/components/map/marks/arcs";
import { MAP_CAPTIONS } from "@/components/map/marks/captions";
import { dayRoutes } from "@/components/map/marks/routes";

import { ExploreBridge } from "./ExploreBridge";
import { FoldedStrip } from "./FoldedStrip";
import { PlaceHero } from "./PlaceHero";
import { placeParts, Section, SECTION_TITLES } from "./sections";

// One line for a folded strip, from the fields the widget has. A missing field adds nothing.
function briefSummary(brief: NonNullable<Trip["brief"]>): string {
  const chips = chipsOf(brief).map((chip) => chip.text);
  return chips.length > 0 ? chips.join(" · ") : "Not set yet";
}

function compareSummary(table: NonNullable<Trip["comparison"]>): string {
  const count = table.cards?.length ?? 0;
  if (count === 0) return "Nothing to compare yet";
  return table.chosen_place
    ? `Compared ${plural(count, "place")}: you chose ${table.chosen_place}`
    : `Compared ${plural(count, "place")}`;
}

const listed = new Intl.ListFormat("en-GB", { style: "long", type: "conjunction" });

// The flight arcs the map draws, in words: the map never holds anything the panel does not. The
// airports come from the flight card (or the comparison), so they carry its source labels.
function ArcsText({ trip }: { trip: Trip }) {
  const arcs = arcsOf(trip);
  if (arcs.length === 0) return null;
  const fare = trip.place_widgets.find((widget) => widget.kind === "fare_card");
  const sources =
    fare && fare.kind === "fare_card" ? fare.sources : (trip.comparison?.sources ?? []);
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-display text-lg font-semibold">Flights on the map</h3>
      <ul aria-label="Flights on the map" className="flex flex-col gap-1 text-sm">
        {arcs.map((arc) => (
          <li key={arc.id}>
            {arc.place}
            {arc.style === "solid" ? " (chosen)" : ""}: {arc.description}
          </li>
        ))}
      </ul>
      <p className="text-text-secondary text-xs">{MAP_CAPTIONS.arc}.</p>
      <div className="text-text-secondary flex flex-col gap-1 text-xs">
        {sources.map((label, index) => (
          <SourceLabel key={index} label={label} />
        ))}
      </div>
    </div>
  );
}

// The day routes the map draws, in words, and the stops it leaves out. The stops' own positions
// carry the stops' source labels in the day cards above.
function RoutesText({ days }: { days: Trip["days"] }) {
  const lines = dayRoutes(days).flatMap((route) => [
    ...(route.line
      ? [
          `Day ${route.day}: stops ${listed.format(route.stops.map((stop) => String(stop.number)))} are joined by a line.`,
        ]
      : []),
    ...route.notOnMap.map((line) => `Day ${route.day}: ${line}`),
  ]);
  if (lines.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-display text-lg font-semibold">Day routes on the map</h3>
      <ul aria-label="Day routes on the map" className="flex flex-col gap-1 text-sm">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      <p className="text-text-secondary text-xs">{MAP_CAPTIONS.route}.</p>
    </div>
  );
}

// The working trip's panel sections, in journey order. Each section appears only when it has
// content. The Brief and Compare fold into strips (Page 2 review); the place section opens with
// its hero and ends with the map's places and the link to Explore.
export function TripSections({ trip }: { trip: Trip }) {
  const parts = placeParts(trip);
  const places = parts.map?.state === "filled" ? placesOf(parts.map) : [];
  // The one-figure facts are rows; the rest of the place's widgets stay cards, after the rows.
  const rows = parts.cards.filter((widget) => ROW_KINDS.has(widget.kind));
  const cards = parts.cards.filter((widget) => !ROW_KINDS.has(widget.kind));
  return (
    <>
      {trip.brief ? (
        <FoldedStrip id="brief" label="Brief" summary={briefSummary(trip.brief)} action="Edit">
          <Widget widget={trip.brief} />
        </FoldedStrip>
      ) : null}
      {trip.comparison ? (
        <FoldedStrip
          id="compare"
          label="Compare"
          summary={compareSummary(trip.comparison)}
          action="Show"
        >
          <Widget widget={trip.comparison} />
        </FoldedStrip>
      ) : null}
      {trip.chosen_place && trip.place_widgets.length > 0 ? (
        <section
          id="place"
          aria-labelledby="place-title"
          className="flex scroll-mt-16 flex-col gap-4"
        >
          <PlaceHero intro={parts.intro} place={trip.chosen_place} sample={trip.is_sample} />
          {rows.length > 0 ? (
            <ul aria-label="Key facts" className="flex flex-col">
              {rows.map((widget, index) => (
                <Widget key={`${widget.kind}-${index}`} widget={widget} variant="row" />
              ))}
            </ul>
          ) : null}
          {cards.length > 0 ? (
            <div className="flex flex-col gap-4">
              {cards.map((widget, index) => (
                <Widget key={`${widget.kind}-${index}`} widget={widget} />
              ))}
            </div>
          ) : null}
          {parts.map && places.length > 0 ? (
            <div className="flex flex-col gap-2">
              <h3 className="font-display text-lg font-semibold">Places on the map</h3>
              <PlaceList places={places} />
              <div className="text-text-secondary flex flex-col gap-1 text-xs">
                {parts.map.sources.map((label, index) => (
                  <SourceLabel key={index} label={label} />
                ))}
              </div>
            </div>
          ) : parts.map ? (
            // Loading, error or not known: the card says so, as it always did.
            <Widget widget={parts.map} />
          ) : null}
          <ArcsText trip={trip} />
          <ExploreBridge place={trip.chosen_place} />
        </section>
      ) : null}
      {trip.stay ? (
        <Section id="stay" title={SECTION_TITLES.stay}>
          <Widget widget={trip.stay} />
        </Section>
      ) : null}
      {trip.days.length > 0 ? (
        <Section id="days" title={SECTION_TITLES.days}>
          <div className="flex flex-col gap-4">
            {trip.days.map((day) => (
              <Widget key={day.day_number} widget={day} />
            ))}
            <RoutesText days={trip.days} />
          </div>
        </Section>
      ) : null}
      {trip.booking ? (
        <Section id="booking" title={SECTION_TITLES.booking}>
          <Widget widget={trip.booking} />
        </Section>
      ) : null}
    </>
  );
}
