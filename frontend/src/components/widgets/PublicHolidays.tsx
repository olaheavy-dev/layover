import type { components } from "@/lib/api/schema";

import { monthName, shortWeekdayDate } from "./format";
import { NotKnown } from "./NotKnown";
import { ErrorNote } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";
import { LoadingBody, TextBar } from "./WidgetParts";

type PublicHolidaysWidget = components["schemas"]["PublicHolidays"];

// "May 2027", or both ends when the dates touch a later month: "May to June 2027",
// "December 2026 to January 2027".
function periodOf(widget: PublicHolidaysWidget, month: string | null): string | null {
  if (!month || widget.year == null) return null;
  const last = widget.end_month != null ? monthName(widget.end_month) : null;
  if (!last || widget.end_year == null) return `${month} ${widget.year}`;
  const first = widget.end_year === widget.year ? month : `${month} ${widget.year}`;
  return `${first} to ${last} ${widget.end_year}`;
}

// The national holidays that fall in the trip month, with the weekday worked out from the date.
// The contract is national only, so the note about local holidays is always there.
export function PublicHolidays({ widget }: { widget: PublicHolidaysWidget }) {
  const where = widget.country ?? widget.place;
  const month = widget.month != null ? monthName(widget.month) : null;
  const period = periodOf(widget, month);
  const days = widget.holidays ?? [];
  const national = `Layover looked at the national list${widget.country ? ` for ${widget.country}` : ""}. Local holidays in one town or region may be missing from it.`;
  const head = (
    <p className="text-text-secondary text-sm">{period ? `${where}, ${period}` : where}</p>
  );

  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = (
      <div className="flex flex-col gap-2">
        {head}
        <ErrorNote
          message={`Layover could not work out the public holidays for ${where} just now. No holidays are shown. That does not mean there are none.`}
        />
      </div>
    );
  } else if (widget.state === "empty" && period) {
    body = (
      <div className="flex flex-col gap-2">
        {head}
        <p className="text-sm">
          {widget.has_regions
            ? `No national public holidays in ${period}. Regional holidays may still apply.`
            : `No public holidays in ${period}.`}
        </p>
        <p className="text-text-secondary text-sm">{national}</p>
      </div>
    );
  } else if (widget.state === "filled" && days.length > 0) {
    body = (
      <div className="flex flex-col gap-3">
        {head}
        <ul className="flex flex-col">
          {days.map((holiday, index) => (
            <li
              key={`${holiday.day}-${index}`}
              className="border-border-primary flex flex-wrap items-baseline justify-between gap-x-4 border-t py-2 text-sm first:border-t-0"
            >
              <span className="font-medium">{shortWeekdayDate(holiday.day) ?? holiday.day}</span>
              <span>{holiday.name}</span>
            </li>
          ))}
        </ul>
        <p className="text-text-secondary text-sm">
          Some places may close or run fewer services on a public holiday. Check opening times
          before you go.
        </p>
        <p className="text-text-secondary text-sm">{national}</p>
      </div>
    );
  } else if (widget.state !== "loading") {
    body = (
      <div className="flex flex-col gap-2">
        {head}
        <NotKnown
          missing={
            widget.missing ?? `the public holidays for ${where}${period ? ` in ${period}` : ""}`
          }
        />
      </div>
    );
  }
  return (
    <WidgetFrame
      title="Public holidays"
      state={widget.state === "loading" ? "loading" : "filled"}
      sources={widget.sources}
      loadingBody={
        // The filled card with one holiday, in its own boxes.
        <LoadingBody announce="Loading Public holidays" className="flex flex-col gap-3">
          <p className="text-sm">
            <TextBar>Portugal, May 2027</TextBar>
          </p>
          <div className="flex flex-wrap justify-between gap-x-4 py-2 text-sm">
            <span className="font-medium">
              <TextBar>Mon 17 May 2027</TextBar>
            </span>
            <span>
              <TextBar>Sample holiday</TextBar>
            </span>
          </div>
          <p className="text-sm">
            <TextBar>
              Some places may close or run fewer services on a public holiday. Check opening times
              before you go.
            </TextBar>
          </p>
          <p className="text-sm">
            <TextBar>
              Layover looked at the national list for Portugal. Local holidays in one town or region
              may be missing from it.
            </TextBar>
          </p>
        </LoadingBody>
      }
      loadingFooter={{ sources: [["Cached", "Python holidays library"]] }}
    >
      {body}
    </WidgetFrame>
  );
}
