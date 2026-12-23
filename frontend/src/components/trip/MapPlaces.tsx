import { placesOf, PlaceList } from "@/components/widgets/MapWidget";
import { LoadingRegion } from "@/components/widgets/InChatLog";
import { SourceLabel } from "@/components/widgets/SourceLabel";
import { SourceBars, TextBar } from "@/components/widgets/WidgetParts";
import type { components } from "@/lib/api/schema";

// The map's places in the trip panel: the list and its source. While loading it has the filled
// list's shape for one place, the one the traveller chose, so nothing below it jumps (#369).
export function MapPlaces({ widget }: { widget: components["schemas"]["Map"] }) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-display text-lg font-semibold">Places on the map</h3>
      {widget.state === "loading" ? (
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
      ) : (
        <>
          <PlaceList places={placesOf(widget)} />
          <div className="text-text-secondary flex flex-col gap-1 text-xs">
            {widget.sources.map((label, index) => (
              <SourceLabel key={index} label={label} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
