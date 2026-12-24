import { render, screen } from "@testing-library/react";

import { BookingApproval } from "./BookingApproval";
import { Choices } from "./Choices";
import { ClimateChart } from "./ClimateChart";
import { CostEstimate } from "./CostEstimate";
import { FareList } from "./FareList";
import { HotelList } from "./HotelList";
import { ItineraryDay } from "./ItineraryDay";
import { sampleOf, TEST_NOW } from "./testing";
import { TimeDifference } from "./TimeDifference";
import { TransportRoute } from "./TransportRoute";
import { WebResults } from "./WebResults";
import { WidgetFrame } from "./WidgetFrame";
import { TextBar } from "./WidgetParts";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Loading cards of the nine widgets that load as a whole card (#393, decision 0011 rule 4). The
// placeholder only reserves the filled card's shape: it announces itself once, shows no figure
// and no source label, and keeps the card busy. The heights are measured in the browser
// (`e2e/loading.spec.ts`).
//
// What a loading card may show as real text: its title, and (the fare list) the line saying which
// airport and month the traveller asked about, which come from their own brief and are not a result.
const CASES = [
  ["cost_estimate", CostEstimate, "Loading Cost estimate", []],
  [
    "fare_list",
    FareList,
    "Loading Lowest cached fares from Bristol",
    ["From Bristol (BRS), leaving in March 2027"],
  ],
  ["climate_chart", ClimateChart, "Loading Weather", []],
  ["hotel_list", HotelList, "Loading Where you’re staying", []],
  ["transport_route", TransportRoute, "Loading To Heathrow Terminals 2 and 3", []],
  ["itinerary_day", ItineraryDay, "Loading Day 1", []],
  ["web_results", WebResults, "Loading Web results", []],
  ["choices", Choices, "Layover is looking up the choices", []],
  ["booking_approval", BookingApproval, "Loading Try booking", []],
] as const;

describe.each(CASES)("%s loading card", (kind, Component, announcement, asked) => {
  async function renderLoading() {
    const widget = await sampleOf(kind, "loading");
    const View = Component as React.ComponentType<{ widget: typeof widget }>;
    return render(<View widget={widget} />);
  }

  it("announces itself once and is busy", async () => {
    const { container } = await renderLoading();
    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(screen.getByRole("status")).toHaveTextContent(announcement);
    expect(container.querySelector("section")).toHaveAttribute("aria-busy", "true");
  });

  it("shows no figure or zero, and hides its bars from screen readers", async () => {
    const { container } = await renderLoading();
    // Everything a screen reader cannot read is a placeholder bar: its text is masked ("o" for a
    // digit, pound or degree sign), so no price, time, count or temperature is in the page.
    let visible = container.textContent ?? "";
    const section = container.querySelector("section");
    visible = (section?.textContent ?? "").replace(
      section?.querySelector("h3")?.textContent ?? "",
      "",
    );
    visible = visible.replace(announcement, "");
    for (const text of asked) visible = visible.replace(text, "");
    expect(visible).not.toMatch(/[\d£°]/);
    // The footer is bars of masked text, hidden from screen readers and with no link, so the
    // placeholder never presents a Live or Cached claim about a value.
    const footer = container.querySelector("footer");
    if (footer) {
      expect(footer.querySelectorAll('[aria-hidden="true"]').length).toBeGreaterThan(0);
      expect(footer.querySelector("a")).toBeNull();
    }
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });
});

describe("loading lines that carry real text or may be missing", () => {
  it("the fare list's line about the airport and month is readable by screen readers", async () => {
    render(<FareList widget={await sampleOf("fare_list", "loading")} />);
    const line = screen.getByText("From Bristol (BRS), leaving in March 2027");
    expect(line.closest('[aria-hidden="true"]')).toBeNull();
  });

  it("a loading route with no date still reserves the plan line", async () => {
    const dated = await sampleOf("transport_route", "loading");
    const undated = { ...dated, planned_for: null, leaves_at: null };
    const lines = (widget: typeof dated) => {
      const { container, unmount } = render(<TransportRoute widget={widget} />);
      const count = container.querySelectorAll('[role="status"] > div > p.text-sm').length;
      unmount();
      return count;
    };
    expect(lines(dated)).toBe(1);
    expect(lines(undated)).toBe(1);
  });
});

describe("WidgetFrame loading footer", () => {
  it("is hidden from screen readers and shown only while loading", () => {
    const { container, rerender } = render(
      <WidgetFrame
        title="Money"
        state="loading"
        sources={[]}
        loadingFooter={{ sources: [["Cached, 3 days old", "Travelpayouts"]] }}
      />,
    );
    const footer = container.querySelector("footer");
    expect(footer).not.toBeNull();
    expect(footer?.querySelectorAll('[aria-hidden="true"]').length).toBeGreaterThan(0);
    rerender(
      <WidgetFrame
        title="Money"
        state="filled"
        sources={[]}
        skipSourceCheck
        loadingFooter={{ sources: [["Cached, 3 days old", "Travelpayouts"]] }}
      />,
    );
    expect(container.querySelector("footer")).toBeNull();
  });
});

// A placeholder wraps where its text will only if it is as wide: "o" is wider than a digit, which
// put the daylight row's sunrise and sunset on two lines in Linux's fonts.
describe("TextBar", () => {
  it("swaps each digit and pound sign for a space as wide as a figure, and leaves the words", () => {
    const { container } = render(<TextBar>Sunrise 06:25, £5 at 17°C</TextBar>);
    expect(container.textContent).toBe(
      "Sunrise \u2007\u2007:\u2007\u2007, \u2007\u2007 at \u2007\u2007ºC",
    );
  });
});

describe("the time card's placeholder", () => {
  it("is as long as the card of its own place, whatever its name", async () => {
    const sample = await sampleOf("time_difference", "loading");
    const { container } = render(
      <TimeDifference widget={{ ...sample, place: "Santa Cruz de Tenerife" }} />,
    );
    expect(container.textContent).toContain("Santa Cruz de Tenerife is ahead of the UK on");
  });
});
