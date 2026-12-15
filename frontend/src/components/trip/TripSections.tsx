import { chipsOf } from "@/components/widgets/briefChips";
import { plural } from "@/components/widgets/format";
import { placesOf, PlaceList } from "@/components/widgets/MapWidget";
import { SourceLabel, SourceNotKnown } from "@/components/widgets/SourceLabel";
import { ROW_KINDS, Widget } from "@/components/widgets/Widget";
import type { Trip } from "@/lib/samples";
import type { PinnedCard } from "@/lib/trips";

import { arcsOf } from "@/components/map/marks/arcs";
import { MAP_CAPTIONS } from "@/components/map/marks/captions";
import { dayRoutes, shownRoute } from "@/components/map/marks/routes";

import { ExploreBridge } from "./ExploreBridge";
import { FoldedStrip } from "./FoldedStrip";
import { PinnedCards } from "./PinnedCards";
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

// The source of an airport's position (OurAirports): the one label the arc itself rests on. A
// flight card's price source says nothing about where an airport is, so it is not shown here.
const AIRPORT_SOURCE = /OurAirports/;

// The labels for the arcs, from the widgets the arcs actually came from: the comparison for an arc
// drawn from a card, the flight card for one drawn from its route. Each label once.
function arcSources(trip: Trip, arcs: ReturnType<typeof arcsOf>) {
  const fare = trip.place_widgets.find((widget) => widget.kind === "fare_card");
  const labels = [
    ...(arcs.some((arc) => arc.via === "comparison") ? (trip.comparison?.sources ?? []) : []),
    ...(arcs.some((arc) => arc.via === "fare") && fare?.kind === "fare_card" ? fare.sources : []),
  ].filter((label) => AIRPORT_SOURCE.test(label.source));
  const seen = new Set<string>();
  return labels.filter((label) => {
    const key = JSON.stringify(label);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

// The flight arcs the map draws, in words: the map never holds anything the panel does not.
function ArcsText({ trip }: { trip: Trip }) {
  const arcs = arcsOf(trip);
  if (arcs.length === 0) return null;
  const sources = arcSources(trip, arcs);
  return (
    <div className="flex flex-col gap-2" data-arcs-text>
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
        {sources.length > 0 ? (
          sources.map((label, index) => <SourceLabel key={index} label={label} />)
        ) : (
          <SourceNotKnown />
        )}
      </div>
    </div>
  );
}

// The day routes in words, and the stops the map leaves out. The map draws one day (the first with
// a pinned stop: two days would share numbers), so the other days say they are not drawn. The
// stops' own source labels are in the day cards above.
function RoutesText({ days }: { days: Trip["days"] }) {
  const routes = dayRoutes(days);
  const shown = shownRoute(routes);
  const lines = routes.flatMap((route) => [
    ...(route.line
      ? [
          {
            key: `${route.day}-line`,
            text: `Day ${route.day}: stops ${listed.format(route.stops.map((stop) => String(stop.number)))} ${
              route === shown
                ? "are joined by a line on the map."
                : "are in this order. This day is not drawn on the map."
            }`,
          },
        ]
      : []),
    ...route.notOnMap.map((line, index) => ({
      key: `${route.day}-not-${index}`,
      text: `Day ${route.day}: ${line}`,
    })),
  ]);
  if (lines.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-display text-lg font-semibold">Day routes on the map</h3>
      <ul aria-label="Day routes on the map" className="flex flex-col gap-1 text-sm">
        {lines.map((line) => (
          <li key={line.key}>{line.text}</li>
        ))}
      </ul>
      <p className="text-text-secondary text-xs">{MAP_CAPTIONS.route}.</p>
    </div>
  );
}

// The working trip's panel sections, in journey order. `pinned` is the side answers added from the
// chat: they sit in the place section, after its own cards. Each section appears only when it has
// content. The Brief and Compare fold into strips (Page 2 review); the place section opens with
// its hero and ends with the map's places and the link to Explore.
export function TripSections({ trip, pinned = [] }: { trip: Trip; pinned?: PinnedCard[] }) {
  const parts = placeParts(trip);
  const places = parts.map?.state === "filled" ? placesOf(parts.map) : [];
  // The one-figure facts are rows; the rest of the place's widgets stay cards, after the rows.
  const rows = parts.cards.filter((widget) => ROW_KINDS.has(widget.kind));
  const cards = parts.cards.filter((widget) => !ROW_KINDS.has(widget.kind));
  const placeShown = Boolean(trip.chosen_place) && trip.place_widgets.length > 0;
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
      {/* Before the place section exists, the dashed comparison arcs are given in words here, beside
          Compare; once it does, the same text is in the place section (never both). */}
      {placeShown ? null : <ArcsText trip={trip} />}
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
          {pinned.length > 0 ? (
            <div className="flex flex-col gap-2">
              <h3 className="font-display text-lg font-semibold">Added from the chat</h3>
              <PinnedCards cards={pinned} />
            </div>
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
