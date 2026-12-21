import { Canvas } from "@/components/layout/Canvas";
import type { SectionId } from "@/components/layout/SectionIndex";
import { chipsOf } from "@/components/widgets/briefChips";
import { shortDate } from "@/components/widgets/format";
import { readBackAll } from "@/lib/readBack";
import { TimeProvider } from "@/components/widgets/TimeContext";
import { CHIP, Chips } from "@/components/widgets/WidgetParts";
import type { Trip } from "@/lib/samples";

import { CONTAINER } from "@/components/layout/SectionIndex";

import { SharedDossier } from "./SharedDossier";
import { SharedHeader } from "./SharedHeader";
import { SharedMasthead } from "./SharedMasthead";
import { sectionsOf } from "./sections";

// The shared page's index: the place, Stay, Days and Compare, with no Brief entry because the
// brief's chips are in the frozen strip at the top (owner's answer to Question S1).
const SHARED_ORDER: SectionId[] = ["place", "stay", "days", "compare"];

function readDate(value: Date | string | null | undefined): Date | null {
  if (!value) return null;
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

// The frozen, read-only copy of a trip (information architecture, "Shared trip"; Page 3 review):
// the header with its one "Plan your own trip", the photo-and-map masthead, the frozen notice with
// the brief's chips, the sticky index and the two-column dossier. It has no chat, no input and no
// Edit, Choose or Add actions, so it never renders the widgets that carry them. Booking is a
// sandbox order for the traveller, so it is not part of the copy. Without the tick box
// "Include my budget and who's travelling", the copy leaves out the budget and traveller chips,
// the budget on the cost row and every under or over budget line.
//
// `asOf` is the date the copy was frozen. The page passes the sample's own day for the sample trip
// and the share settings' `as_of` for any other trip. With no date, or one that cannot be read,
// the copy says "Shared trip" and shows no date: Layover never invents one.
export function SharedTrip({
  trip: saved,
  asOf: given,
}: {
  trip: Trip;
  asOf?: Date | string | null;
}) {
  // A frozen copy is a stored copy: every value saved as Live reads Cached (decision 0025).
  const trip = readBackAll(saved);
  const includeBudget = trip.share.include_budget_and_travellers;
  const asOf = readDate(given);
  const asOfText = asOf ? shortDate(asOf.toISOString().slice(0, 10)) : null;
  const brief = trip.brief;
  const chips = brief
    ? chipsOf(brief).filter(
        (chip) => includeBudget || (chip.key !== "adults" && chip.key !== "budget"),
      )
    : [];
  // Privacy first: the cost row's budget lines are removed before anything is drawn.
  const shared: Trip = {
    ...trip,
    place_widgets: includeBudget
      ? trip.place_widgets
      : trip.place_widgets.map((widget) =>
          widget.kind === "cost_estimate"
            ? { ...widget, budget: null, budget_gap: null, budget_position: null }
            : widget,
        ),
  };
  const days = trip.days.filter((day) => day.state !== "empty" && day.state !== "error");
  const sections = sectionsOf({ ...shared, days, brief: null }, { shared: true });

  return (
    <TimeProvider now={asOf} asOf={asOf !== null}>
      <SharedHeader asOf={asOfText} sample={trip.is_sample} />
      <main className="flex min-h-0 flex-1 flex-col">
        <Canvas
          sections={sections}
          order={SHARED_ORDER}
          leading="place"
          place={trip.chosen_place ?? undefined}
          contained
          top={
            <div className={`mx-auto flex w-full flex-col gap-4 ${CONTAINER}`}>
              <SharedMasthead trip={shared} />
              <section
                aria-label="About this copy"
                className="bg-bg-secondary border-border-primary flex flex-col gap-3 rounded-2xl border p-5 lg:flex-row lg:items-center lg:justify-between"
              >
                <p className="text-sm lg:max-w-[48ch]">
                  {asOfText
                    ? `This is a copy of a trip, frozen on ${asOfText}. Fares and advice can change after that date, so check each source before you plan around it.`
                    : "This is a copy of a trip. Fares and advice can change, so check each source before you plan around it."}
                </p>
                {chips.length > 0 ? (
                  <Chips label="Your confirmed brief">
                    {chips.map((chip) => (
                      <li key={chip.key} className={CHIP}>
                        {chip.text}
                      </li>
                    ))}
                  </Chips>
                ) : null}
              </section>
            </div>
          }
        >
          <SharedDossier trip={{ ...shared, days }} />
        </Canvas>
      </main>
    </TimeProvider>
  );
}
