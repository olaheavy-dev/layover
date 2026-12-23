import { useId } from "react";

import { RetryButton } from "@/components/widgets/FactContext";
import { LoadingRegion } from "@/components/widgets/InChatLog";
import { placesOf, PlaceList } from "@/components/widgets/MapWidget";
import { NotKnown } from "@/components/widgets/NotKnown";
import { ErrorNote } from "@/components/widgets/PlaceParts";
import { SourceLabel } from "@/components/widgets/SourceLabel";
import { SourceBars, TextBar } from "@/components/widgets/WidgetParts";
import type { components } from "@/lib/api/schema";

// The map's places in the trip panel: the list and its source. Every state is drawn here, under one
// heading that stays, so focus stays on it while "Try again" loads the card. While loading it has
// the filled list's shape for one place, the one the traveller chose, so nothing below it jumps
// (#369).
export function MapPlaces({ widget }: { widget: components["schemas"]["Map"] }) {
  const titleId = useId();
  const places = placesOf(widget);
  let body: React.ReactNode;
  if (widget.state === "loading") {
    body = (
      <LoadingRegion className="flex flex-col gap-2">
        <span className="sr-only">Loading the places on the map</span>
        {/* Each string only gives a bar its width; none is shown or read. */}
        <div className="flex items-start gap-2 text-sm" aria-hidden="true">
          <span className="mt-0.5 size-4 shrink-0" />
          <span className="flex flex-col">
            <span>
              <TextBar>Lisbon (the place you chose)</TextBar>
            </span>
            <span className="inline-flex min-h-11 items-center">
              <TextBar>See it on a map</TextBar>
            </span>
          </span>
        </div>
        <div className="text-xs">
          <SourceBars status="Cached, downloaded 21 Dec 2026" name="Wikidata" />
        </div>
      </LoadingRegion>
    );
  } else if (widget.state === "error") {
    body = (
      <ErrorNote
        message={
          places.length > 0
            ? "The map could not load. The places are listed here instead, so nothing is missing."
            : "The map could not load. No places are shown."
        }
      >
        {places.length > 0 ? <PlaceList places={places} /> : null}
      </ErrorNote>
    );
  } else if (places.length > 0) {
    body = <PlaceList places={places} />;
  } else {
    body = <NotKnown missing={widget.missing ?? "the places to show on the map"} />;
  }
  return (
    <div data-map-places className="flex flex-col gap-2">
      {/* Focusable by script: "Try again" moves focus here (FactContext.tsx). */}
      <h3 id={titleId} tabIndex={-1} className="font-display scroll-mt-16 text-lg font-semibold">
        Places on the map
      </h3>
      {body}
      <RetryButton describedBy={titleId} />
      {widget.state !== "loading" && widget.sources.length > 0 ? (
        <div className="text-text-secondary flex flex-col gap-1 text-xs">
          {widget.sources.map((label, index) => (
            <SourceLabel key={index} label={label} />
          ))}
        </div>
      ) : null}
    </div>
  );
}
