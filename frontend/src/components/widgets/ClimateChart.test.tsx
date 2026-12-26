import { fireEvent, render, screen, within } from "@testing-library/react";

import { ClimateChart } from "./ClimateChart";
import { renderRow, sampleOf, sampleStates, TEST_NOW, errorBox } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/climate_chart (Lisbon, April to June, highlight month 5).
describe("ClimateChart", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("climate_chart")).sort()).toEqual([
      "error",
      "filled",
      "loading",
      "not_known",
    ]);
  });

  it("filled: the highlighted month in words, the legend, the table and the source", async () => {
    render(<ClimateChart widget={await sampleOf("climate_chart", "filled")} />);
    expect(
      screen.getByRole("heading", { name: "Weather in April, May and June" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("May: highs of 22°C, lows of 14°C and 5 rainy days, typically."),
    ).toBeInTheDocument();
    expect(screen.getByText("Typical high (line)")).toBeInTheDocument();
    expect(screen.getByText("Typical low (dashed line)")).toBeInTheDocument();
    expect(screen.getByText("Rainy days in the month (bars)")).toBeInTheDocument();
    const table = screen.getByRole("table", {
      name: "Typical weather, averages for 1991 to 2020",
    });
    const june = within(table).getByRole("row", { name: /June/ });
    expect(
      within(june)
        .getAllByRole("cell")
        .map((c) => c.textContent),
    ).toEqual(["25°C", "16°C", "2"]);
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Open-Meteo")).toBeInTheDocument();
  });

  it("the chart has a largest width, the same while loading", async () => {
    // Working: month names are 10 of the drawing's 300 units; at 480 px (30rem) they are
    // 10 x 480 / 300 = 16 px, the card's body text (1rem).
    const { unmount } = render(<ClimateChart widget={await sampleOf("climate_chart", "filled")} />);
    expect(screen.getByRole("img", { name: /^Chart of typical weather/ })).toHaveClass("max-w-120");
    unmount();
    const { container } = render(
      <ClimateChart widget={await sampleOf("climate_chart", "loading")} />,
    );
    expect(container.querySelector(".aspect-\\[300\\/140\\]")).toHaveClass("max-w-120");
  });

  it("the key draws rainy days as a bar and the temperatures as lines", async () => {
    render(<ClimateChart widget={await sampleOf("climate_chart", "filled")} />);
    const swatch = (name: string) => screen.getByText(name).querySelector("[aria-hidden]")!;
    const bar = swatch("Rainy days in the month (bars)");
    expect(bar.querySelector(".bg-chart-2")).not.toBeNull();
    expect(bar).not.toHaveClass("border-t-2");
    expect(swatch("Typical high (line)")).toHaveClass("border-t-2");
  });

  it("shows the averages period by the chart", async () => {
    render(<ClimateChart widget={await sampleOf("climate_chart", "filled")} />);
    // The table is closed, so this is the line under the chart, not the table caption.
    expect(screen.getByText("Averages for 1991–2020")).toBeVisible();
  });

  it("no period, no line", async () => {
    const widget = { ...(await sampleOf("climate_chart", "filled")), averages_period: null };
    render(<ClimateChart widget={widget} />);
    expect(screen.queryByText(/^Averages for/)).not.toBeInTheDocument();
  });

  it("a blank period shows no line", async () => {
    for (const averages_period of ["", "   "]) {
      const widget = { ...(await sampleOf("climate_chart", "filled")), averages_period };
      const { unmount } = render(<ClimateChart widget={widget} />);
      expect(screen.queryByText(/^Averages for/)).not.toBeInTheDocument();
      unmount();
    }
  });

  it("legend matches the dashed line", async () => {
    const { container } = render(
      <ClimateChart widget={await sampleOf("climate_chart", "filled")} />,
    );
    expect(screen.queryByText(/dotted/)).not.toBeInTheDocument();
    expect(screen.getByText("Typical low (dashed line)")).toBeInTheDocument();
    // The drawn line and the legend swatch are both dashed.
    expect(container.querySelector("polyline[stroke-dasharray]")).not.toBeNull();
    expect(container.querySelector("li span.border-dashed")).not.toBeNull();
  });

  it("says 1 rainy day, not 1 rainy days", async () => {
    const widget = await sampleOf("climate_chart", "filled");
    const months = widget.months?.map((m) => (m.month === 5 ? { ...m, rainy_days: 1 } : m));
    render(<ClimateChart widget={{ ...widget, months }} />);
    expect(
      screen.getByText("May: highs of 22°C, lows of 14°C and 1 rainy day, typically."),
    ).toBeInTheDocument();
  });

  it("gives no summary line when every reading for the month is missing", async () => {
    const widget = await sampleOf("climate_chart", "filled");
    const months = widget.months?.map((m) =>
      m.month === 5 ? { ...m, high_c: null, low_c: null, rainy_days: null } : m,
    );
    render(<ClimateChart widget={{ ...widget, months }} />);
    expect(screen.queryByText(/typically\./)).not.toBeInTheDocument();
    expect(screen.queryByText(/^May:/)).not.toBeInTheDocument();
  });

  it("not_known: temperatures show, the missing rainy days say Not known in their own cells", async () => {
    render(<ClimateChart widget={await sampleOf("climate_chart", "not_known")} />);
    expect(screen.getByText("May: highs of 22°C and lows of 14°C, typically.")).toBeInTheDocument();
    expect(screen.queryByText(/rainy days, typically/)).not.toBeInTheDocument();
    expect(screen.queryByText("Rainy days in the month (bars)")).not.toBeInTheDocument();
    expect(
      screen.getByText("rainy days: no source Layover uses has them for this place and period"),
    ).toBeInTheDocument();
    const may = within(screen.getByRole("table")).getByRole("row", { name: /May/ });
    const cells = within(may).getAllByRole("cell");
    expect(cells.map((c) => c.textContent)).toEqual(["22°C", "14°C", "Not known"]);
  });

  it("one series not known, the temperatures still show", async () => {
    // Source: schemas/samples/widgets/climate_chart/not_known.json (no rainy_days in any month).
    render(<ClimateChart widget={await sampleOf("climate_chart", "not_known")} />);
    expect(screen.getByText("The temperatures still show.")).toBeInTheDocument();
    expect(screen.queryByText("The rain still shows.")).not.toBeInTheDocument();
  });

  it("no temperatures, the rain still shows", async () => {
    const sample = await sampleOf("climate_chart", "not_known");
    const widget = {
      ...sample,
      missing: "temperatures: no source Layover uses has them for this place and period",
      months: (sample.months ?? []).map((m) => ({
        month: m.month,
        high_c: null,
        low_c: null,
        rainy_days: 5,
      })),
    };
    render(<ClimateChart widget={widget} />);
    expect(screen.getByText("The rain still shows.")).toBeInTheDocument();
    // No temperature line is drawn, so the legend does not list one.
    expect(screen.queryByText("Typical high (line)")).not.toBeInTheDocument();
    expect(screen.queryByText("Typical low (dashed line)")).not.toBeInTheDocument();
    expect(screen.getByText("Rainy days in the month (bars)")).toBeInTheDocument();
    expect(screen.queryByText("The temperatures still show.")).not.toBeInTheDocument();
  });

  it("a filled chart with every series says nothing about what still shows", async () => {
    render(<ClimateChart widget={await sampleOf("climate_chart", "filled")} />);
    expect(screen.queryByText(/still show/)).not.toBeInTheDocument();
  });

  it("loading: a busy status and no figure", async () => {
    const { container } = render(
      <ClimateChart widget={await sampleOf("climate_chart", "loading")} />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading");
    expect(container.textContent).not.toMatch(/°C/);
  });

  it("error: says what could not be checked, shows no figure", async () => {
    const { container } = render(
      <ClimateChart widget={await sampleOf("climate_chart", "error")} />,
    );
    expect(
      screen.getByText(
        "Layover could not check the typical weather just now. No temperatures or rainy days are shown.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(within(errorBox()).getByText("Unavailable")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/°C/);
  });

  it("filled with no months says nothing is known rather than drawing an empty chart", async () => {
    const widget = { ...(await sampleOf("climate_chart", "filled")), months: [] };
    render(<ClimateChart widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });
});

// Source: schemas/samples/widgets/climate_chart (Lisbon, April to June, highlight May: high 22°C).
describe("ClimateChart as a fact row", () => {
  it("row variant keeps the figure and its source label", async () => {
    renderRow(<ClimateChart variant="row" widget={await sampleOf("climate_chart", "filled")} />);
    expect(
      screen.getByRole("heading", { level: 3, name: "Weather in April, May and June" }),
    ).toBeInTheDocument();
    expect(screen.getByText("22°C")).toBeInTheDocument();
    expect(
      screen.getByText("May: highs of 22°C, lows of 14°C and 5 rainy days, typically."),
    ).toBeInTheDocument();
    expect(screen.getByText("Averages for 1991–2020")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Open-Meteo")).toBeInTheDocument();
  });

  it("opens the full card in place, with the chart and its table", async () => {
    renderRow(<ClimateChart variant="row" widget={await sampleOf("climate_chart", "filled")} />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Show details Weather in/ }));
    expect(screen.getByRole("img")).toBeInTheDocument();
    expect(screen.getByText("Show as table")).toBeInTheDocument();
  });

  it("a month with no high shows Not known for the figure, never 0°C", async () => {
    const base = await sampleOf("climate_chart", "filled");
    const widget = {
      ...base,
      months: base.months?.map((m) => (m.month === 5 ? { ...m, high_c: null } : m)),
    };
    const { container } = renderRow(<ClimateChart variant="row" widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/(?<![\d.])0°C/);
  });

  it("the error row says Unavailable", async () => {
    renderRow(<ClimateChart variant="row" widget={await sampleOf("climate_chart", "error")} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.queryByText(/°C/)).not.toBeInTheDocument();
  });

  // #416 (owner, 21 Dec 2026: "Keep space, Unavailable"). The reason is the backend's own
  // (sources/climate.py, NOT_ENOUGH_YEARS).
  it.each(["filled", "not_known"] as const)(
    "a %s row with no months says Unavailable and why, never a figure",
    async (state) => {
      const sample = await sampleOf("climate_chart", "filled");
      const missing = "Not enough years of weather data for this place";
      renderRow(<ClimateChart variant="row" widget={{ ...sample, state, months: [], missing }} />);
      expect(screen.getByText("Unavailable")).toBeInTheDocument();
      expect(screen.getByText(missing)).toBeInTheDocument();
      expect(screen.queryByText("Not known")).not.toBeInTheDocument();
      expect(document.body.textContent).not.toMatch(/\d°C/);
      expect(screen.queryByRole("button")).not.toBeInTheDocument();
    },
  );

  // Owner, 26 Dec 2026: 'Unavailable, no "Live"'. There is no figure to call Live or Cached, so the
  // row names where it asked, with the link, and no status word.
  it.each(["live", "cached"] as const)(
    "a row with no months names its source and link, without the word of a %s label",
    async (status) => {
      const sample = await sampleOf("climate_chart", "filled");
      const sources = [
        { status, source: "Open-Meteo", source_url: "https://open-meteo.com/" },
      ] as typeof sample.sources;
      renderRow(
        <ClimateChart
          variant="row"
          widget={{ ...sample, state: "not_known", months: [], sources }}
        />,
      );
      expect(screen.getByRole("link", { name: "Open-Meteo" })).toHaveAttribute(
        "href",
        "https://open-meteo.com/",
      );
      expect(screen.queryByText("Live")).not.toBeInTheDocument();
      expect(screen.queryByText("Cached")).not.toBeInTheDocument();
    },
  );

  it("the not_known row says Not known and why", async () => {
    renderRow(<ClimateChart variant="row" widget={await sampleOf("climate_chart", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText(/rainy days: no source Layover uses has them for this place and period/),
    ).toBeInTheDocument();
    expect(screen.getByText("The temperatures still show.")).toBeInTheDocument();
  });
});

describe("ClimateChart for an island", () => {
  it("says which town the weather is at, on the card and the row", async () => {
    const widget = {
      ...(await sampleOf("climate_chart", "filled")),
      measured_at: "Santa Cruz de Tenerife",
    };
    const { unmount } = render(<ClimateChart widget={widget} />);
    expect(screen.getByText("Weather at Santa Cruz de Tenerife")).toBeInTheDocument();
    unmount();
    renderRow(<ClimateChart widget={widget} variant="row" />);
    expect(screen.getByText("Weather at Santa Cruz de Tenerife")).toBeInTheDocument();
  });
});
