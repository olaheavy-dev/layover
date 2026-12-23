import { placesOf, PlaceList } from "@/components/widgets/MapWidget";
import { NotKnown } from "@/components/widgets/NotKnown";
import { ErrorNote } from "@/components/widgets/PlaceParts";
import { plural } from "@/components/widgets/format";
import { SourceLabel, SourceNotKnown } from "@/components/widgets/SourceLabel";
import { ROW_KINDS, Widget } from "@/components/widgets/Widget";
import type { Trip } from "@/lib/samples";

import { placeParts, Section, SECTION_TITLES, stayShown } from "./sections";

type Stay = NonNullable<Trip["stay"]>;

const CARD = "bg-bg-secondary border-border-primary rounded-2xl border p-5";

// What the copy says about the hotel. "Skipped" only when the traveller skipped it; a chosen or
// changed hotel is named from the contract's `chosen_hotel`, with its area when a listed row matches.
export function stayText(stay: Stay): string {
  if (stay.selection === "skipped") {
    return `You skipped the hotel. Days start from the centre of ${stay.place}.`;
  }
  if (!stay.chosen_hotel) return "A hotel was chosen. Its name is not known.";
  const row = stay.hotels?.find((hotel) => hotel.name === stay.chosen_hotel);
  return `${stay.chosen_hotel}${row?.area ? `, ${row.area}` : ""}. The base for the days.`;
}

// The shared trip's dossier (Page 3 review): the section index lists the place, Stay, Days and
// Compare (owner's answer to S1). From 1024 px it has two columns: the place's key facts on the
// left; the stay, the days and the compared places on the right. Below that it is one column, and
// the fact rows stack. It has no Edit, Choose, Add or Swap action, so it never draws the widgets
// that carry them (the comparison and the hotel list): it shows their facts instead.
//
// The caller gives it the trip already without what the share leaves out (budget on the cost row)
// and the dates come from `TimeProvider`, so every label is "as of" the share date, and no date
// shows when the share has none.
export function SharedDossier({ trip }: { trip: Trip }) {
  const parts = placeParts(trip);
  const rows = parts.cards.filter((widget) => ROW_KINDS.has(widget.kind));
  const cards = parts.cards.filter((widget) => !ROW_KINDS.has(widget.kind));
  const intro = parts.intro;
  const filled = intro?.state === "filled";
  const paragraphs = filled ? (intro.paragraphs ?? []) : [];
  const places = parts.map?.state === "filled" ? placesOf(parts.map) : [];
  // A day with nothing to show offers an action ("Look in a wider area"), which a read-only copy
  // cannot have, so it is left out; a failed day is left out too, as it has nothing to show.
  const days = trip.days.filter((day) => day.state !== "empty" && day.state !== "error");
  const comparison = trip.comparison;
  const compared = comparison?.cards?.map((card) => card.place) ?? [];
  const stay = trip.stay && stayShown(trip) ? trip.stay : null;
  const placeShown = Boolean(trip.chosen_place) && trip.place_widgets.length > 0;

  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <div className="flex flex-col gap-4">
        {placeShown ? (
          <Section
            id="place"
            title={trip.chosen_place ?? ""}
            kicker="The place you chose"
            className={CARD}
          >
            {intro?.state === "error" ? (
              <ErrorNote message="Layover could not read the Wikivoyage guide just now. No introduction is shown." />
            ) : null}
            {intro?.state === "not_known" || (filled && paragraphs.length === 0) ? (
              <NotKnown missing={intro?.missing ?? `an introduction to ${trip.chosen_place}`} />
            ) : null}
            {paragraphs.length > 0 ? (
              <blockquote className="border-border-primary flex flex-col gap-2 border-l-2 pl-3 text-sm">
                {paragraphs.map((text, index) => (
                  <p key={index}>{text}</p>
                ))}
              </blockquote>
            ) : null}
            {filled && intro.intro_source === "wikipedia" && intro.guide_unmatched ? (
              <p className="text-text-secondary text-sm">
                Layover could not match a Wikivoyage guide to this place, so it used Wikipedia.
              </p>
            ) : null}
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
                  {parts.map.sources.length > 0 ? (
                    parts.map.sources.map((label, index) => (
                      <SourceLabel key={index} label={label} />
                    ))
                  ) : (
                    <SourceNotKnown />
                  )}
                </div>
              </div>
            ) : parts.map && parts.map.state !== "filled" ? (
              <Widget widget={parts.map} />
            ) : null}
          </Section>
        ) : null}
      </div>

      <div className="flex flex-col gap-4">
        {stay ? (
          <Section id="stay" title={SECTION_TITLES.stay} className={CARD}>
            <p className="text-sm">{stayText(stay)}</p>
            {stay.selection !== "skipped" && stay.chosen_hotel ? (
              <div className="text-text-secondary flex flex-col gap-1 text-xs">
                {(stay.sources ?? []).length > 0 ? (
                  stay.sources!.map((label, index) => <SourceLabel key={index} label={label} />)
                ) : (
                  <SourceNotKnown />
                )}
              </div>
            ) : null}
          </Section>
        ) : null}

        {days.length > 0 ? (
          <Section id="days" title={SECTION_TITLES.days} className={CARD}>
            <div className="flex flex-col gap-4">
              {days.map((day) => (
                <Widget key={day.day_number} widget={day} />
              ))}
            </div>
          </Section>
        ) : null}

        {comparison ? (
          <Section id="compare" title={SECTION_TITLES.compare} className={CARD}>
            <p className="text-sm">
              {comparison.chosen_place
                ? `Compared ${plural(compared.length, "place")}: you chose ${comparison.chosen_place}`
                : `Compared ${plural(compared.length, "place")}`}
            </p>
            <ul aria-label="The places compared" className="flex flex-wrap gap-2 text-sm">
              {compared.map((place) => {
                const chosen = place === comparison.chosen_place;
                return (
                  <li
                    key={place}
                    className={`inline-flex min-h-9 items-center gap-1 rounded-full border px-3 ${
                      chosen
                        ? "border-accent-primary border-2 font-semibold"
                        : "border-border-primary bg-bg-tertiary"
                    }`}
                  >
                    {place}
                    {chosen ? <span> · Chosen</span> : null}
                  </li>
                );
              })}
            </ul>
          </Section>
        ) : null}
      </div>
    </div>
  );
}
