import type { components } from "@/lib/api/schema";

import { FactRow, RowSources, UnavailableFigure, type LoadingShape } from "./FactRow";
import { joinNames, monthName, plural } from "./format";
import { NotKnown, NotKnownValue } from "./NotKnown";
import { ErrorNote, frameState } from "./PlaceParts";
import { WidgetFrame } from "./WidgetFrame";
import { LoadingBody, SKELETON_FILL, TextBar } from "./WidgetParts";

type Climate = components["schemas"]["ClimateChart"];
type Month = components["schemas"]["ClimateMonth"];

const W = 300;
const H = 140;
const PAD = 16;
// The drawing's text grows with its width. At 30rem (480 px) the 10-unit month names are 1rem, the
// card's body text, so the chart is never wider. The loading box takes the same limit.
const CHART_WIDTH = "w-full max-w-120";

function scale(values: number[], top: number, bottom: number) {
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max === min ? 1 : max - min;
  return (value: number) => bottom - ((value - min) / span) * (bottom - top);
}

// A drawing of the contract's figures: a line for highs, a dashed line for lows and bars for
// rainy days. The scale only places the marks on the page; no figure is worked out here.
function Chart({ months, label }: { months: Month[]; label: string }) {
  const step = months.length > 1 ? (W - 2 * PAD) / (months.length - 1) : 0;
  const x = (index: number) => (months.length > 1 ? PAD + index * step : W / 2);
  const temps = months.flatMap((m) => [m.high_c, m.low_c]).filter((v): v is number => v != null);
  const rains = months.map((m) => m.rainy_days).filter((v): v is number => v != null);
  const y = temps.length > 0 ? scale(temps, PAD, H - PAD - 20) : null;
  const rainMax = rains.length > 0 ? Math.max(...rains, 1) : 1;
  const line = (pick: (m: Month) => number | null | undefined) =>
    months
      .map((m, i) => ({ i, v: pick(m) }))
      .filter((p): p is { i: number; v: number } => p.v != null && y !== null)
      .map((p) => `${x(p.i)},${y?.(p.v)}`)
      .join(" ");
  const barWidth = Math.min(24, step > 0 ? step * 0.5 : 24);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={CHART_WIDTH} role="img" aria-label={label}>
      {months.map((m, i) =>
        m.rainy_days != null ? (
          <rect
            key={`bar-${m.month}`}
            x={x(i) - barWidth / 2}
            y={H - 20 - (m.rainy_days / rainMax) * 30}
            width={barWidth}
            height={(m.rainy_days / rainMax) * 30}
            className="fill-chart-2 opacity-60"
          />
        ) : null,
      )}
      <polyline
        points={line((m) => m.high_c)}
        fill="none"
        strokeWidth="2"
        className="stroke-chart-1"
      />
      <polyline
        points={line((m) => m.low_c)}
        fill="none"
        strokeWidth="2"
        strokeDasharray="6 4"
        className="stroke-chart-1"
      />
      {months.map((m, i) => (
        <text
          key={`label-${m.month}`}
          x={x(i)}
          y={H - 4}
          textAnchor="middle"
          fontSize="10"
          className="fill-text-secondary"
        >
          {(monthName(m.month) ?? "").slice(0, 3)}
        </text>
      ))}
    </svg>
  );
}

// A line's key is a line (solid or dashed); the bars' key is a small bar, in the bars' colour.
function Legend({ items }: { items: { text: string; line?: string }[] }) {
  return (
    <ul className="text-text-secondary flex flex-col gap-1 text-xs">
      {items.map((item) => (
        <li key={item.text} className="flex items-center gap-2">
          {item.line ? (
            <span className={`inline-block h-0 w-5 border-t-2 ${item.line}`} aria-hidden="true" />
          ) : (
            <span className="flex w-5 justify-center" aria-hidden="true">
              <span className="bg-chart-2 h-3 w-2 opacity-60" />
            </span>
          )}
          {item.text}
        </li>
      ))}
    </ul>
  );
}

// Null when the month has no reading at all: a line with a name and nothing after it says nothing.
function summary(month: Month, name: string): string | null {
  const parts: string[] = [];
  if (month.high_c != null) parts.push(`highs of ${month.high_c}°C`);
  if (month.low_c != null) parts.push(`lows of ${month.low_c}°C`);
  if (month.rainy_days != null) parts.push(plural(month.rainy_days, "rainy day"));
  return parts.length > 0 ? `${name}: ${joinNames(parts)}, typically.` : null;
}

function Cell({ value, unit = "" }: { value: number | null | undefined; unit?: string }) {
  return <td className="py-1.5 pr-3">{value != null ? `${value}${unit}` : "Not known"}</td>;
}

// A loading weather card keeps the height of a typical filled one: the month's sentence, the
// chart (a box of the chart's own shape, 300 by 140), its three legend lines, the averages line and
// the 44 px "Show as table" line (#393). The words only give the bars their lengths.
function LoadingChart() {
  return (
    <LoadingBody announce="Loading Weather">
      <p>
        <TextBar>May: highs of 22°C, lows of 14°C and 5 rainy days, typically.</TextBar>
      </p>
      <div className={`${SKELETON_FILL} aspect-[300/140] rounded-md ${CHART_WIDTH}`} />
      <ul className="flex flex-col gap-1 text-xs">
        {["Typical high (line)", "Typical low (dashed line)", "Rainy days in the month (bars)"].map(
          (text) => (
            <li key={text} className="flex items-center gap-2">
              <span className="inline-block h-0 w-5" />
              <TextBar>{text}</TextBar>
            </li>
          ),
        )}
      </ul>
      <p className="text-xs">
        <TextBar>Averages for 1991–2020</TextBar>
      </p>
      <span className="inline-flex min-h-11 items-center text-sm">
        <TextBar>Show as table</TextBar>
      </span>
    </LoadingBody>
  );
}

export function ClimateChart({
  widget,
  variant = "card",
}: {
  widget: Climate;
  variant?: "card" | "row";
}) {
  if (variant === "row") return <ClimateRow widget={widget} />;
  const months = widget.months ?? [];
  const names = months.map((m) => monthName(m.month)).filter((n): n is string => n !== null);
  // A blank period is treated as missing, so no "Averages for" line or caption shows without one.
  const rawPeriod = widget.averages_period?.trim() || null;
  const period = rawPeriod?.replace("-", " to ") ?? null;
  // The line under the chart reads the period as a range ("1991–2020"); the table caption keeps "to".
  const periodRange = rawPeriod?.replace("-", "–") ?? null;
  const highlight = months.find((m) => m.month === widget.highlight_month);
  const highlightName = highlight ? monthName(highlight.month) : null;
  const highlightSummary = highlight && highlightName ? summary(highlight, highlightName) : null;
  const hasRain = months.some((m) => m.rainy_days != null);
  const hasTemps = months.some((m) => m.high_c != null || m.low_c != null);
  // When one whole series is missing, the page says the other still shows.
  const stillShows =
    hasTemps && !hasRain
      ? "The temperatures still show."
      : !hasTemps && hasRain
        ? "The rain still shows."
        : null;

  let body: React.ReactNode = null;
  if (widget.state === "error") {
    body = (
      <ErrorNote message="Layover could not check the typical weather just now. No temperatures or rainy days are shown." />
    );
  } else if (months.length === 0) {
    body = <NotKnown missing={widget.missing ?? "typical weather for this place and period"} />;
  } else if (widget.state === "filled" || widget.state === "not_known") {
    body = (
      <div className="flex flex-col gap-3">
        {widget.measured_at ? (
          <p className="text-text-secondary text-sm">Weather at {widget.measured_at}</p>
        ) : null}
        {highlightSummary ? <p>{highlightSummary}</p> : null}
        <Chart
          months={months}
          label={`Chart of typical weather for ${joinNames(names)}. The table has the same figures.`}
        />
        <Legend
          items={[
            ...(hasTemps
              ? [
                  { text: "Typical high (line)", line: "border-chart-1" },
                  { text: "Typical low (dashed line)", line: "border-chart-1 border-dashed" },
                ]
              : []),
            ...(hasRain ? [{ text: "Rainy days in the month (bars)" }] : []),
          ]}
        />
        {periodRange ? (
          <p className="text-text-secondary text-xs">Averages for {periodRange}</p>
        ) : null}
        {widget.state === "not_known" && widget.missing ? (
          <>
            <NotKnown missing={widget.missing} />
            {stillShows ? <p className="text-text-secondary text-sm">{stillShows}</p> : null}
          </>
        ) : null}
        <details>
          <summary className="text-text-link min-h-11 cursor-pointer text-sm underline">
            Show as table
          </summary>
          <table className="w-full text-left text-sm">
            <caption className="text-text-secondary pb-2 text-left text-xs">
              Typical weather{period ? `, averages for ${period}` : ""}
            </caption>
            <thead>
              <tr className="border-border-primary border-b">
                <th scope="col" className="py-1.5 pr-3 font-medium">
                  Month
                </th>
                <th scope="col" className="py-1.5 pr-3 font-medium">
                  High
                </th>
                <th scope="col" className="py-1.5 pr-3 font-medium">
                  Low
                </th>
                <th scope="col" className="py-1.5 pr-3 font-medium">
                  Rainy days
                </th>
              </tr>
            </thead>
            <tbody>
              {months.map((m) => (
                <tr key={m.month} className="border-border-primary border-b last:border-b-0">
                  <th scope="row" className="py-1.5 pr-3 font-medium">
                    {monthName(m.month) ?? "Not known"}
                  </th>
                  <Cell value={m.high_c} unit="°C" />
                  <Cell value={m.low_c} unit="°C" />
                  <Cell value={m.rainy_days} />
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </div>
    );
  }
  return (
    <WidgetFrame
      title={names.length > 0 ? `Weather in ${joinNames(names)}` : "Weather"}
      state={frameState(
        widget.state === "not_known" && months.length > 0 ? "filled" : widget.state,
      )}
      sources={widget.sources}
      missing={widget.missing}
      loadingBody={<LoadingChart />}
      loadingFooter={{ sources: [["Live", "Open-Meteo"]] }}
    >
      {body}
    </WidgetFrame>
  );
}

// The same weather as one row: the highlighted month's typical high as the figure and the month's
// sentence under the label. The chart and its table are in the full card behind "Show details".
function ClimateRow({ widget }: { widget: Climate }) {
  const months = widget.months ?? [];
  const names = months.map((m) => monthName(m.month)).filter((n): n is string => n !== null);
  const label = names.length > 0 ? `Weather in ${joinNames(names)}` : "Weather";
  // A source that answered with no months has no value to call Live or Cached: its name only.
  const source = (
    <RowSources
      labels={widget.sources}
      nameOnly={widget.state !== "error" && months.length === 0}
    />
  );
  const more = <ClimateChart widget={widget} />;
  // What the loading row holds room for, which a row with no months keeps (#416).
  const shape: LoadingShape = {
    // The filled row's label names its months, and takes a second line on a narrow phone.
    labelRest: names.length > 0 ? undefined : "in April, May and June",
    detail: [
      "May: highs of 22°C, lows of 14°C and 5 rainy days, typically.",
      { small: "Averages for 1991–2020" },
    ],
    figure: "22°C",
    sources: [["Live", "Open-Meteo"]],
  };
  if (widget.state === "loading") {
    return <FactRow label={label} loading figure={null} source={null} placeholder={shape} />;
  }
  if (widget.state === "error") {
    return (
      <FactRow
        label={label}
        detail="Layover could not check the typical weather just now. No temperatures or rainy days are shown."
        figure={<UnavailableFigure />}
        source={source}
        more={more}
      />
    );
  }
  const rawPeriod = widget.averages_period?.trim() || null;
  const periodRange = rawPeriod?.replace("-", "–") ?? null;
  const highlight = months.find((m) => m.month === widget.highlight_month);
  const highlightName = highlight ? monthName(highlight.month) : null;
  const sentence = highlight && highlightName ? summary(highlight, highlightName) : null;
  const high = highlight?.high_c != null ? `${highlight.high_c}°C` : null;
  const hasRain = months.some((m) => m.rainy_days != null);
  const hasTemps = months.some((m) => m.high_c != null || m.low_c != null);
  const stillShows =
    hasTemps && !hasRain
      ? "The temperatures still show."
      : !hasTemps && hasRain
        ? "The rain still shows."
        : null;
  const missing =
    months.length === 0
      ? (widget.missing ?? "typical weather for this place and period")
      : widget.state === "not_known"
        ? widget.missing
        : null;
  return (
    <FactRow
      label={label}
      detail={
        <span className="flex flex-col gap-0.5">
          {widget.measured_at && months.length > 0 ? (
            <span>Weather at {widget.measured_at}</span>
          ) : null}
          {sentence ? <span>{sentence}</span> : null}
          {periodRange && months.length > 0 ? (
            <span className="text-xs">Averages for {periodRange}</span>
          ) : null}
          {missing ? (
            <>
              {months.length > 0 ? <NotKnownValue /> : null}
              <span>{missing}</span>
            </>
          ) : null}
          {months.length > 0 && widget.state === "not_known" && widget.missing && stillShows ? (
            <span>{stillShows}</span>
          ) : null}
        </span>
      }
      // With no months there is nothing to show where they would be: "Unavailable", in the room the
      // loading row held (owner, 21 Dec 2026: "Keep space, Unavailable"; #416).
      figure={months.length > 0 ? high : <UnavailableFigure />}
      source={source}
      more={months.length > 0 ? more : undefined}
      holdShape={months.length === 0}
      placeholder={shape}
    />
  );
}
