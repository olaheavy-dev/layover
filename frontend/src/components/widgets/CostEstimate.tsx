import type { components } from "@/lib/api/schema";

import { FactRow, RowSources, UnavailableFigure } from "./FactRow";
import { capitalise, formatMoney, plural, shownMoney } from "./format";
import { listingSource, pageEdited, unavailableLabel, type CostLine, type Part } from "./costLines";
import { NotKnown } from "./NotKnown";
import { SourceLabel } from "./SourceLabel";
import { WidgetFrame } from "./WidgetFrame";
import { LoadingBody, SourceBars, TextBar } from "./WidgetParts";

type Cost = components["schemas"]["CostEstimate"];

const PARTS: Part[] = ["flights", "stay", "meals"];

function Value({ text, estimate }: { text: string; estimate: boolean }) {
  return (
    <span className="flex flex-col items-end text-right font-medium">
      <span>{text}</span>
      {estimate ? (
        <small className="text-text-secondary text-xs font-normal">estimate</small>
      ) : null}
    </span>
  );
}

function Row({
  name,
  value,
  meta,
  source,
}: {
  name: React.ReactNode;
  value: React.ReactNode | null;
  meta?: React.ReactNode;
  source?: React.ReactNode;
}) {
  return (
    <li className="border-border-primary flex flex-col gap-1 border-b pb-3 last:border-b-0">
      <div className="flex items-baseline justify-between gap-4">
        <span className="text-sm font-medium">{name}</span>
        {value}
      </div>
      <div className="text-text-secondary flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs">
        {meta}
        {source}
      </div>
    </li>
  );
}

// What each priced line says about how it was worked out, only from the contract's own fields.
function meta(part: Part, line: CostLine): string {
  const unit = line.unit ? formatMoney(line.unit) : null;
  if (!unit) return "";
  if (part === "flights") {
    return `${unit} each`;
  }
  const edited = pageEdited(line);
  const listings = [listingSource(line), edited ? `(page edited ${edited})` : ""]
    .filter(Boolean)
    .join(" ");
  if (part === "stay") return [`About ${unit} a night`, listings].filter(Boolean).join(", ");
  return [`About ${unit} a meal`, listings].filter(Boolean).join(", ");
}

function label(part: Part, cost: Cost): string {
  if (part === "flights") return "Flights";
  if (part === "stay")
    return cost.nights != null ? `Stay, ${plural(cost.nights, "night")}` : "Stay";
  return "Meals";
}

function lineRow(part: Part, cost: Cost) {
  const line = cost[part];
  const name = label(part, cost);
  const shown = line?.amount ? shownMoney(line.amount) : null;
  if (line?.amount && shown) {
    return (
      <Row
        key={part}
        name={name}
        value={<Value text={shown} estimate={line.amount.is_estimate} />}
        meta={<span>{meta(part, line)}</span>}
        source={line.source ? <SourceLabel label={line.source} /> : null}
      />
    );
  }
  const unavailable = unavailableLabel(part, cost.sources);
  if (unavailable) {
    return (
      <Row
        key={part}
        name={name}
        value={<span className="text-status-warning text-sm">Unavailable</span>}
        meta={line?.missing ? <span>{line.missing}</span> : undefined}
      />
    );
  }
  return <Row key={part} name={name} value={null} meta={<NotKnown missing={line?.missing} />} />;
}

// The local transport and activities lines say the same thing in every sample, so they share a
// row when both are missing for the same reason.
function otherRows(cost: Cost) {
  const transport = cost.local_transport;
  const activities = cost.activities;
  if (transport?.missing && activities?.missing && transport.missing === activities.missing) {
    return [
      <Row
        key="local"
        name="Local transport and activities"
        value={null}
        meta={<NotKnown missing={transport.missing} />}
      />,
    ];
  }
  const rows = [];
  for (const [key, name, line] of [
    ["local_transport", "Local transport", transport],
    ["activities", "Activities", activities],
  ] as const) {
    if (!line) continue;
    const shown = line.amount ? shownMoney(line.amount) : null;
    rows.push(
      line.amount && shown ? (
        <Row
          key={key}
          name={name}
          value={<Value text={shown} estimate={line.amount.is_estimate} />}
          source={line.source ? <SourceLabel label={line.source} /> : null}
        />
      ) : (
        <Row key={key} name={name} value={null} meta={<NotKnown missing={line.missing} />} />
      ),
    );
  }
  return rows;
}

// What is left out of the total, in words, for the line under the figure.
function gapsText(cost: Cost): string {
  const unavailable: string[] = [];
  const unknown: string[] = [];
  for (const part of PARTS) {
    if (cost[part]?.amount) continue;
    (unavailableLabel(part, cost.sources) ? unavailable : unknown).push(part);
  }
  if (cost.local_transport && !cost.local_transport.amount) unknown.push("local transport");
  if (cost.activities && !cost.activities.amount) unknown.push("activities");
  const clauses: string[] = [];
  if (unavailable.length > 0) clauses.push(`${join(unavailable)} could not be checked`);
  if (unknown.length > 0)
    clauses.push(`${join(unknown)} ${unknown.length > 1 ? "are" : "is"} not known`);
  const lead = unavailable.length > 0 ? "so far" : "estimate of the known costs";
  return clauses.length > 0 ? `${lead}, partial: ${clauses.join(", and ")}` : lead;
}

// "stay, local transport and activities"
function join(items: string[]): string {
  if (items.length < 2) return items.join("");
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

function Verdict({ cost }: { cost: Cost }) {
  if (!cost.budget) return null;
  const budget = formatMoney(cost.budget);
  if (!budget) {
    return (
      <p className="text-sm">
        <NotKnown missing="Your budget figure, so Layover cannot compare this total with it" />
      </p>
    );
  }
  const gap = cost.budget_gap ? shownMoney(cost.budget_gap) : null;
  if (gap && cost.budget_position) {
    const amount = capitalise(gap);
    const headline =
      cost.budget_position === "on"
        ? `On your ${budget} budget on the known costs.`
        : `${amount} ${cost.budget_position} your ${budget} budget on the known costs${
            cost.budget_position === "over" ? " alone" : ""
          }.`;
    // The cost estimate's own board (widgets-place) says "would add to it" after an over-budget
    // line. The compare card's board ends at "alone", so the two widgets differ by design.
    const rest = cost.is_partial
      ? cost.budget_position === "over"
        ? " The costs that are not known would add to it."
        : " The costs that are not known could take it over."
      : "";
    return (
      <p className="text-sm">
        <strong>{headline}</strong>
        {rest}
      </p>
    );
  }
  const unavailable = PARTS.some(
    (part) => !cost[part]?.amount && unavailableLabel(part, cost.sources),
  );
  if (unavailable) {
    return (
      <p className="text-sm">
        <strong>
          This total is not complete, so Layover is not comparing it with your {budget} budget.
        </strong>{" "}
        A missing cost could change the answer.
      </p>
    );
  }
  const missingPart = PARTS.find((part) => !cost[part]?.amount);
  if (missingPart) {
    return (
      <p className="text-sm">
        <strong>
          {capitalise(missingPart)} is not known, so Layover cannot compare this total with your{" "}
          {budget} budget.
        </strong>
      </p>
    );
  }
  return null;
}

// A loading estimate keeps the height of a typical filled one: the total with its line under it,
// the budget sentence, and four lines (flights, stay, meals, and local transport with activities
// sharing one line) (#393). The words only give the bars their lengths; no figure is in it.
function LoadingCost() {
  const line = (name: string, meta: string, source: string, value?: string, estimate = true) => (
    <Row
      key={name}
      name={<TextBar>{name}</TextBar>}
      value={
        value ? (
          <span className="flex flex-col items-end text-right font-medium">
            <span>
              <TextBar>{value}</TextBar>
            </span>
            {estimate ? (
              <small className="text-xs font-normal">
                <TextBar>estimate</TextBar>
              </small>
            ) : null}
          </span>
        ) : null
      }
      meta={
        // "Not known" and its reason, as two lines (the filled line has a box of the same shape).
        value ? (
          <span>
            <TextBar>{meta}</TextBar>
          </span>
        ) : (
          <div className="flex flex-col gap-1 text-sm">
            <p>
              <TextBar>Not known</TextBar>
            </p>
            <p>
              <TextBar>{meta}</TextBar>
            </p>
          </div>
        )
      }
      source={source ? <SourceBars status="Cached, 4 days old" name={source} /> : null}
    />
  );
  return (
    <LoadingBody announce="Loading Cost estimate">
      <p className="font-display flex flex-col text-3xl font-semibold">
        <span>
          <TextBar>£780</TextBar>
        </span>
        <span className="font-sans text-sm font-normal">
          <TextBar>
            estimate of the known costs, partial: local transport and activities are not known
          </TextBar>
        </span>
      </p>
      <p className="text-sm">
        <TextBar>
          About £20 under your £800 budget on the known costs. The costs that are not known could
          take it over.
        </TextBar>
      </p>
      <ul className="flex flex-col gap-3">
        {line("Flights", "£96 each", "Travelpayouts", "£192", false)}
        {line(
          "Stay, 5 nights",
          "About £70 a night, from 6 Wikivoyage listings (page edited March 2026)",
          "Wikivoyage, Lisbon",
          "£350",
        )}
        {line(
          "Meals",
          "About £12 a meal, from Wikivoyage (page edited March 2026)",
          "Wikivoyage, Lisbon",
          "£240",
        )}
        {line("Local transport and activities", "no source Layover uses has it", "")}
      </ul>
    </LoadingBody>
  );
}

export function CostEstimate({
  widget,
  variant = "card",
}: {
  widget: Cost;
  variant?: "card" | "row";
}) {
  if (variant === "row") return <CostRow widget={widget} />;
  const hasBody =
    widget.state === "filled" ||
    (widget.state === "not_known" && PARTS.some((part) => widget[part] != null));
  const total = widget.total?.amount ? shownMoney(widget.total.amount) : null;
  return (
    <WidgetFrame
      title="Cost estimate"
      state={hasBody ? "filled" : widget.state}
      sources={widget.sources}
      missing={widget.missing}
      loadingBody={<LoadingCost />}
      loadingFooter={{
        sources: [
          ["Cached, 3 days old", "Travelpayouts"],
          ["Cached, 4 days old", "Wikivoyage, Lisbon"],
        ],
      }}
    >
      <div className="flex flex-col gap-3">
        {total ? (
          <p className="font-display flex flex-col text-3xl font-semibold">
            <span>{total}</span>
            <span className="text-text-secondary font-sans text-sm font-normal">
              {widget.is_partial ? gapsText(widget) : "estimate"}
            </span>
          </p>
        ) : (
          <NotKnown missing="The total" />
        )}
        <Verdict cost={widget} />
        <ul className="flex flex-col gap-3" aria-label="Breakdown of the known costs">
          {PARTS.map((part) => lineRow(part, widget))}
          {otherRows(widget)}
        </ul>
      </div>
    </WidgetFrame>
  );
}

// The same estimate as one row: the shown total (never the exact one), what is left out of it in
// words, and the budget sentence under the row. The breakdown and its listing counts are in the
// full card behind "Show details".
function CostRow({ widget }: { widget: Cost }) {
  const hasBody =
    widget.state === "filled" ||
    (widget.state === "not_known" && PARTS.some((part) => widget[part] != null));
  const total = widget.total?.amount ? shownMoney(widget.total.amount) : null;
  const source = <RowSources labels={widget.sources} />;
  const more = <CostEstimate widget={widget} />;
  if (widget.state === "loading") {
    return (
      <FactRow
        label="Cost estimate"
        loading
        figure={null}
        source={null}
        placeholder={{
          detail: [
            "estimate of the known costs, partial: local transport and activities are not known",
          ],
          figure: "about £780",
          sources: [
            ["Cached, 3 days old", "Travelpayouts"],
            ["Cached, 4 days old", "Wikivoyage, Lisbon"],
          ],
          extra:
            "About £20 under your £800 budget on the known costs. The costs that are not known could take it over.",
        }}
      />
    );
  }
  if (widget.state === "error") {
    return (
      <FactRow
        label="Cost estimate"
        detail="This part of the trip couldn't load."
        figure={<UnavailableFigure />}
        source={source}
        more={more}
      />
    );
  }
  if (!hasBody) {
    return (
      <FactRow
        label="Cost estimate"
        detail={
          widget.state === "not_known" ? (widget.missing ?? "The total") : "Nothing to show yet"
        }
        figure={null}
        source={source}
      />
    );
  }
  return (
    <FactRow
      label="Cost estimate"
      detail={total ? (widget.is_partial ? gapsText(widget) : "estimate") : "The total"}
      figure={total}
      source={source}
      extra={<Verdict cost={widget} />}
      more={more}
    />
  );
}
