import { fireEvent, render, screen, within } from "@testing-library/react";

import { SeaConditions } from "./SeaConditions";
import { renderRow, sampleOf, sampleStates, TEST_NOW, errorBox } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/sea_conditions (Lisbon, month 5, 17°C).
describe("SeaConditions", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("sea_conditions")).sort()).toEqual([
      "error",
      "filled",
      "loading",
      "not_known",
    ]);
  });

  it("filled: the temperature as given, the place and month, the source", async () => {
    render(<SeaConditions widget={await sampleOf("sea_conditions", "filled")} />);
    expect(screen.getByRole("heading", { name: "Sea temperature" })).toBeInTheDocument();
    expect(screen.getByText("17°C")).toBeInTheDocument();
    expect(screen.getByText("the sea off Lisbon in May")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Open-Meteo Marine")).toBeInTheDocument();
  });

  it("filled with no temperature says Not known, never 0°C", async () => {
    const widget = { ...(await sampleOf("sea_conditions", "filled")), sea_temp_c: null };
    const { container } = render(<SeaConditions widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/°C/);
  });

  it("a temperature of 0 is shown as 0°C, not as missing", async () => {
    const widget = { ...(await sampleOf("sea_conditions", "filled")), sea_temp_c: 0 };
    render(<SeaConditions widget={widget} />);
    expect(screen.getByText("0°C")).toBeInTheDocument();
  });

  it("not_known: the missing value in words and no figure", async () => {
    const { container } = render(
      <SeaConditions widget={await sampleOf("sea_conditions", "not_known")} />,
    );
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText("sea temperature for this coast")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/°C/);
  });

  it("loading: a busy status", async () => {
    render(<SeaConditions widget={await sampleOf("sea_conditions", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Sea temperature");
  });

  it("error: what could not be checked, no figure", async () => {
    const { container } = render(
      <SeaConditions widget={await sampleOf("sea_conditions", "error")} />,
    );
    expect(
      screen.getByText("Layover could not check the sea temperature just now. No figure is shown."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(within(errorBox()).getByText("Unavailable")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/°C/);
  });
});

// Source: schemas/samples/widgets/sea_conditions (Lisbon, May, 17°C, live Open-Meteo Marine).
describe("SeaConditions as a fact row", () => {
  it("row variant keeps the figure and its source label", async () => {
    renderRow(<SeaConditions variant="row" widget={await sampleOf("sea_conditions", "filled")} />);
    expect(screen.getByRole("heading", { level: 3, name: "Sea temperature" })).toBeInTheDocument();
    expect(screen.getByText("17°C")).toBeInTheDocument();
    expect(screen.getByText("the sea off Lisbon in May")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Open-Meteo Marine")).toBeInTheDocument();
  });

  it("a filled row with no temperature says Not known, never 0°C", async () => {
    const widget = { ...(await sampleOf("sea_conditions", "filled")), sea_temp_c: null };
    const { container } = renderRow(<SeaConditions variant="row" widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/0°C/);
  });

  it("the error row says Unavailable", async () => {
    renderRow(<SeaConditions variant="row" widget={await sampleOf("sea_conditions", "error")} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.queryByText(/°C/)).not.toBeInTheDocument();
  });

  it("the not_known row says Not known", async () => {
    renderRow(
      <SeaConditions variant="row" widget={await sampleOf("sea_conditions", "not_known")} />,
    );
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText("sea temperature for this coast")).toBeInTheDocument();
  });

  it("opens the full card in place", async () => {
    renderRow(<SeaConditions variant="row" widget={await sampleOf("sea_conditions", "filled")} />);
    fireEvent.click(screen.getByRole("button", { name: "Show details Sea temperature" }));
    expect(document.querySelector("[data-widget]")).not.toBeNull();
  });
});

// Owner's words, 22 Dec 2026 (register): over 15 km the card says how far; the backend decides,
// by sending `distance_km` or not. Source of the figure: a changed copy of the Lisbon sample.
describe("SeaConditions when the reading is far from the place", () => {
  async function far(extra: { measured_at?: string } = {}) {
    const sample = await sampleOf("sea_conditions", "filled");
    return { ...sample, place: "Rome", distance_km: 21, ...extra };
  }
  const WORDS = "the nearest sea to Rome, about 21 km away, in May";

  it("the card says so, and not 'the sea off'", async () => {
    const { container } = render(<SeaConditions widget={await far()} />);
    expect(screen.getByText(WORDS)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/the sea off/);
  });

  it("the row says so too", async () => {
    renderRow(<SeaConditions variant="row" widget={await far()} />);
    expect(screen.getByText(WORDS)).toBeInTheDocument();
  });

  it("names the town the distance is measured from, when it is not the place", async () => {
    render(<SeaConditions widget={await far({ measured_at: "Ostia" })} />);
    expect(
      screen.getByText("the nearest sea to Ostia, about 21 km away, in May"),
    ).toBeInTheDocument();
  });
});

// Step 3: the card carries the period its average covers (spec 6b). Source: the sample's own
// averages_period, "December 2022 to October 2026"; the February text is what the backend sends
// for the provider's gap in 2025 (test_february_leaves_out_2025_and_says_so).
describe("SeaConditions, step 3", () => {
  it("names the period of the average, on the card and the row", async () => {
    const widget = await sampleOf("sea_conditions", "filled");
    const { unmount } = render(<SeaConditions widget={widget} />);
    expect(screen.getByText("Averages for December 2022 to October 2026")).toBeInTheDocument();
    unmount();
    renderRow(<SeaConditions widget={widget} variant="row" />);
    expect(screen.getByText("Averages for December 2022 to October 2026")).toBeInTheDocument();
  });

  it("names a year left out of the average, on the card and the row", async () => {
    const period = "February 2023 to February 2026, without 2025";
    const sample = await sampleOf("sea_conditions", "filled");
    const widget = { ...sample, month: 2, averages_period: period };
    const { unmount } = render(<SeaConditions widget={widget} />);
    expect(screen.getByText(`Averages for ${period}`)).toBeInTheDocument();
    unmount();
    renderRow(<SeaConditions widget={widget} variant="row" />);
    expect(screen.getByText(`Averages for ${period}`)).toBeInTheDocument();
  });

  it("names the town an island's figure is for", async () => {
    const widget = {
      ...(await sampleOf("sea_conditions", "filled")),
      place: "Tenerife",
      measured_at: "Santa Cruz de Tenerife",
    };
    const { unmount } = render(<SeaConditions widget={widget} />);
    expect(screen.getByText("the sea off Santa Cruz de Tenerife in May")).toBeInTheDocument();
    unmount();
    renderRow(<SeaConditions widget={widget} variant="row" />);
    expect(screen.getByText("the sea off Santa Cruz de Tenerife in May")).toBeInTheDocument();
  });
});
