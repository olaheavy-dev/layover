import type { components } from "@/lib/api/schema";

import { FactRow, RowSources, UnavailableFigure } from "./FactRow";
import { clockTime, dayMonth, hoursMinutes } from "./format";
import { NotKnown, NotKnownValue } from "./NotKnown";
import { ErrorNote, frameState } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";
import { ActionLink, httpUrl } from "./WidgetParts";

type Light = components["schemas"]["Daylight"];

// Far north and south the sun does not rise or set on some days: the card says so, with no times
// (spec 6b). `figure` is the row's short form.
const NO_TIMES = {
  always_up: { line: "The sun does not set on this day.", figure: "No sunset" },
  always_down: { line: "The sun does not rise on this day.", figure: "No sunrise" },
} as const;

const noTimesOf = (widget: Light) =>
  widget.sun && widget.sun !== "rises" ? NO_TIMES[widget.sun] : null;

// On some days only one of the two happens (far north and south). The other one gets words, so it is
// never read as a time Layover does not know. `only` names the one that happens.
function wordsFor({ only }: Light, which: "sunrise" | "sunset"): string | null {
  if (which === "sunrise") return only === "sunset" ? "Already up" : null;
  return only === "sunrise" ? "No sunset after that" : null;
}

// A sunset that is not after the sunrise on the clock is after midnight (far north in summer), so
// it says which day. With no sunrise there is nothing to compare, and equal times with no minutes
// between them are one short day.
function sunsetTime({ sunrise, sunset, day_length_minutes }: Light): string | null {
  const rises = sunrise ? clockTime(sunrise) : null;
  const sets = sunset ? clockTime(sunset) : null;
  const short = sets === rises && day_length_minutes === 0;
  return rises && sets && sets <= rises && !short ? `${sets} the next day` : sets;
}

function Row({ term, value }: { term: string; value: string | null }) {
  return (
    <div className="border-border-primary flex items-baseline justify-between gap-4 border-b pb-2 last:border-b-0">
      <dt className="text-text-secondary text-sm">{term}</dt>
      <dd className="font-medium">{value ?? <NotKnown missing={term.toLowerCase()} />}</dd>
    </div>
  );
}

// Sunrise, sunset and day length for one day, each as the contract gives it.
export function Daylight({
  widget,
  variant = "card",
}: {
  widget: Light;
  variant?: "card" | "row";
}) {
  if (variant === "row") return <DaylightRow widget={widget} />;
  const day = widget.day ? dayMonth(widget.day) : null;
  const credit = widget.sources[0]?.source;
  // A source whose terms ask for a visible link carries it on its label.
  const creditUrl = widget.sources[0]?.source_url;
  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = (
      <ErrorNote message="Layover could not check sunrise and sunset just now. No times are shown." />
    );
  } else if (widget.state === "filled") {
    const noTimes = noTimesOf(widget);
    body = (
      <div className="flex flex-col gap-3">
        {day ? (
          <p className="text-text-secondary text-sm">
            {day}
            {widget.dates_set ? "" : ", the middle of the month: your dates are not set yet"}
          </p>
        ) : null}
        {widget.measured_at ? (
          <p className="text-text-secondary text-sm">Daylight at {widget.measured_at}</p>
        ) : null}
        {noTimes ? (
          <p>{noTimes.line}</p>
        ) : (
          <dl className="flex flex-col gap-2">
            <Row
              term="Sunrise"
              value={widget.sunrise ? clockTime(widget.sunrise) : wordsFor(widget, "sunrise")}
            />
            <Row term="Sunset" value={sunsetTime(widget) ?? wordsFor(widget, "sunset")} />
            <Row
              term="Day length"
              value={
                widget.day_length_minutes != null ? hoursMinutes(widget.day_length_minutes) : null
              }
            />
          </dl>
        )}
        {credit ? (
          httpUrl(creditUrl) ? (
            <ActionLink href={creditUrl} paragraph>
              Times from {credit}
            </ActionLink>
          ) : (
            <p className="text-text-secondary text-sm">Times from {credit}</p>
          )
        ) : null}
      </div>
    );
  }
  return (
    <WidgetFrame
      title="Daylight"
      state={frameState(widget.state)}
      sources={widget.sources}
      missing={widget.missing}
    >
      {body}
    </WidgetFrame>
  );
}

const ERROR_MESSAGE = "Layover could not check sunrise and sunset just now. No times are shown.";

// The same daylight as one row: the day length as the figure, sunrise and sunset under the label,
// and the full card (with the credit link) behind "Show details".
function DaylightRow({ widget }: { widget: Light }) {
  const source = <RowSources labels={widget.sources} />;
  const more = <Daylight widget={widget} />;
  if (widget.state === "loading") {
    return (
      <FactRow
        label="Daylight"
        loading
        figure={null}
        source={null}
        placeholder={{
          detail: [
            { row: ["Sunrise 06:20", "Sunset 20:40"] },
            { small: "15 May, the middle of the month: your dates are not set yet" },
          ],
          figure: "14 h 20 min",
          sources: [["Cached", "astral (Python library)", "link"]],
        }}
      />
    );
  }
  if (widget.state === "error") {
    return (
      <FactRow
        label="Daylight"
        detail={ERROR_MESSAGE}
        figure={<UnavailableFigure />}
        source={source}
        more={more}
      />
    );
  }
  if (widget.state !== "filled") {
    return (
      <FactRow
        label="Daylight"
        detail={
          widget.state === "not_known"
            ? (widget.missing ?? "sunrise and sunset")
            : "Nothing to show yet"
        }
        figure={null}
        source={source}
        more={more}
      />
    );
  }
  const day = widget.day ? dayMonth(widget.day) : null;
  const sunrise = widget.sunrise ? clockTime(widget.sunrise) : null;
  const sunset = sunsetTime(widget);
  const length = widget.day_length_minutes != null ? hoursMinutes(widget.day_length_minutes) : null;
  const noTimes = noTimesOf(widget);
  // "No sunset after that" says what it is; "Already up" needs its label.
  const rowTime = (label: "Sunrise" | "Sunset", time: string | null) => {
    if (time) return <span>{`${label} ${time}`}</span>;
    if (label === "Sunset") {
      const words = wordsFor(widget, "sunset");
      return words ? <span>{words}</span> : <NotKnownValue label={label} />;
    }
    const words = wordsFor(widget, "sunrise");
    return words ? <span>{`${label}: ${words}`}</span> : <NotKnownValue label={label} />;
  };
  return (
    <FactRow
      label="Daylight"
      detail={
        <span className="flex flex-col gap-0.5">
          {widget.measured_at ? <span>Daylight at {widget.measured_at}</span> : null}
          {noTimes ? (
            <span>{noTimes.line}</span>
          ) : (
            <span className="flex flex-wrap gap-x-3">
              {rowTime("Sunrise", sunrise)}
              {rowTime("Sunset", sunset)}
            </span>
          )}
          {day ? (
            <span className="text-xs">
              {day}
              {widget.dates_set ? "" : ", the middle of the month: your dates are not set yet"}
            </span>
          ) : null}
        </span>
      }
      figure={
        noTimes ? <span className="font-sans text-sm font-medium">{noTimes.figure}</span> : length
      }
      source={source}
      more={more}
    />
  );
}
