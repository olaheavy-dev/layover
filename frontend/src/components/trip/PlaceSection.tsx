import { placesOf } from "@/components/widgets/MapWidget";
import { ROW_KINDS, Widget, type Variant } from "@/components/widgets/Widget";

import { ExploreBridge } from "./ExploreBridge";
import { MapPlaces } from "./MapPlaces";
import { PlaceHero } from "./PlaceHero";
import type { placeParts } from "./sections";

type Parts = ReturnType<typeof placeParts>;
type Card = Parts["cards"][number];

const asItIs = (_widget: Card, _variant: Variant, node: React.ReactNode) => node;

/**
 * The place's part of the trip panel: the hero with the introduction, the one-figure facts as rows,
 * the other cards, the map's places and the link to Explore. The sample trip and a working trip
 * draw it the same way. A working trip passes `wrap`, which puts "Try again" and an anchor round
 * each card (`widgets/FactContext.tsx`).
 */
export function PlaceSection({
  name,
  parts,
  sample,
  notes,
  wrap = asItIs,
  flights,
  added,
}: {
  name: string;
  parts: Parts;
  sample: boolean;
  // What the panel says about the facts, under the hero (no month yet, not on the map).
  notes?: React.ReactNode;
  wrap?: (widget: Card, variant: Variant, node: React.ReactNode) => React.ReactNode;
  // The flight arcs in words.
  flights?: React.ReactNode;
  // The cards added from the chat, at the section's end.
  added?: React.ReactNode;
}) {
  const places = parts.map?.state === "filled" ? placesOf(parts.map) : [];
  // The one-figure facts are rows; the rest of the place's widgets stay cards, after the rows.
  const rows = parts.cards.filter((widget) => ROW_KINDS.has(widget.kind));
  const cards = parts.cards.filter((widget) => !ROW_KINDS.has(widget.kind));
  const hero = <PlaceHero intro={parts.intro} place={name} sample={sample} />;
  return (
    <section id="place" aria-labelledby="place-title" className="flex scroll-mt-16 flex-col gap-4">
      {parts.intro ? wrap(parts.intro, "card", hero) : hero}
      {notes}
      {rows.length > 0 ? (
        <ul aria-label="Key facts" className="flex flex-col">
          {rows.map((widget) =>
            wrap(widget, "row", <Widget key={widget.kind} widget={widget} variant="row" />),
          )}
        </ul>
      ) : null}
      {cards.length > 0 ? (
        <div className="flex flex-col gap-4">
          {cards.map((widget) =>
            wrap(widget, "card", <Widget key={widget.kind} widget={widget} />),
          )}
        </div>
      ) : null}
      {parts.map && (places.length > 0 || parts.map.state === "loading")
        ? wrap(parts.map, "card", <MapPlaces widget={parts.map} />)
        : parts.map
          ? // Error or not known: the card says so, as it always did.
            wrap(parts.map, "card", <Widget widget={parts.map} />)
          : null}
      {flights}
      <ExploreBridge place={name} />
      {added}
    </section>
  );
}
