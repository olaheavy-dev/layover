import { fireEvent, render, screen, within } from "@testing-library/react";

import { FareCard } from "./FareCard";
import { renderRow, sampleOf, sampleStates, TEST_NOW, renderLive } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

describe("FareCard", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("fare_card")).sort()).toEqual([
      "error",
      "filled",
      "loading",
      "not_known",
      "older_fare",
    ]);
  });

  it("filled: the fare as given, its age, the caveat and the Aviasales link", async () => {
    render(<FareCard widget={await sampleOf("fare_card", "filled")} />);
    expect(screen.getByRole("heading", { name: "Flights" })).toBeInTheDocument();
    expect(screen.getByText("£96")).toBeInTheDocument();
    expect(screen.getByText("return, per person, from Manchester (MAN)")).toBeInTheDocument();
    expect(screen.getAllByText("Cached, 3 days old").length).toBeGreaterThan(0);
    expect(screen.getByText("A cached fare can have changed since.")).toBeInTheDocument();
    expect(screen.getByText("Travelpayouts")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Check the live price on Aviasales/ })).toHaveAttribute(
      "href",
      "https://www.aviasales.com/",
    );
  });

  it("older_fare: the older figure with its own age", async () => {
    render(<FareCard widget={await sampleOf("fare_card", "older_fare")} />);
    expect(screen.getByText("£121")).toBeInTheDocument();
    expect(screen.getAllByText("Cached, 6 days old").length).toBeGreaterThan(0);
  });

  it("loading: a busy status and no figure", async () => {
    render(<FareCard widget={await sampleOf("fare_card", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Flights");
    expect(screen.queryByText(/£/)).not.toBeInTheDocument();
  });

  it("error: Unavailable, no fare, a search link", async () => {
    const { container } = render(<FareCard widget={await sampleOf("fare_card", "error")} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.getByText(/No fare is shown/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Search flights on Aviasales/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(container.textContent).not.toMatch(/£/);
  });

  it("no Try again in a widget error", async () => {
    render(<FareCard widget={await sampleOf("fare_card", "error")} />);
    // The error state did render: "Unavailable" shows, and still there is no Try again.
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: /Try again/ })).toBeNull();
  });

  it("error: the alert wraps only the message, not the source label or link", async () => {
    const widget = await sampleOf("fare_card", "error");
    renderLive(<FareCard widget={widget} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/^UnavailableLayover could not check fares/);
    expect(within(alert).queryByRole("button")).toBeNull();
    expect(within(alert).queryByRole("link")).toBeNull();
    for (const label of widget.sources) {
      expect(within(alert).queryByText(label.source)).toBeNull();
    }
  });

  it("not_known: says Not known with the reason, never a price, and still links to Aviasales", async () => {
    const { container } = render(<FareCard widget={await sampleOf("fare_card", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText("there is no cached fare for Manchester (MAN) to Lisbon in May 2027"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Check the live price on Aviasales/ }),
    ).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/£/);
  });

  it("does not link when the contract gives no search_url", async () => {
    const widget = { ...(await sampleOf("fare_card", "filled")), search_url: null };
    render(<FareCard widget={widget} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("error body says Unavailable, as the board shows", async () => {
    renderLive(<FareCard widget={await sampleOf("fare_card", "error")} />);
    expect(within(screen.getByRole("alert")).getByText("Unavailable")).toBeInTheDocument();
  });

  it("drops a non-http search link", async () => {
    const widget = {
      ...(await sampleOf("fare_card", "filled")),
      search_url: "javascript:alert(1)",
    };
    render(<FareCard widget={widget} />);
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("error with no sources invents no label", async () => {
    const widget = { ...(await sampleOf("fare_card", "error")), sources: [] };
    const { container } = render(<FareCard widget={widget} />);
    expect(screen.queryByText("Travelpayouts")).toBeNull();
    const footer = within(container.querySelector("footer") as HTMLElement);
    expect(footer.getAllByText("Source: Not known")).toHaveLength(1);
  });
});

// Source: schemas/samples/widgets/fare_card (Manchester to Lisbon, 9600 pence, cached 15 Nov 2026).
// Working: 9600 minor units / 100 = £96 return, per person; 3 days old on 18 Nov 2026.
describe("FareCard as a fact row", () => {
  it("row variant keeps the figure and its source label", async () => {
    renderRow(<FareCard variant="row" widget={await sampleOf("fare_card", "filled")} />);
    expect(screen.getByRole("heading", { level: 3, name: "Flights" })).toBeInTheDocument();
    expect(screen.getByText("£96")).toBeInTheDocument();
    expect(screen.getByText("return, per person, from Manchester (MAN)")).toBeInTheDocument();
    expect(screen.getByText("Cached, 3 days old")).toBeInTheDocument();
    expect(screen.getAllByText("Travelpayouts").length).toBeGreaterThan(0);
  });

  it("an older fare row shows its own age", async () => {
    // Working: captured 12 Nov 2026, now 18 Nov 2026 09:00 = 6 days; 12100 / 100 = £121.
    renderRow(<FareCard variant="row" widget={await sampleOf("fare_card", "older_fare")} />);
    expect(screen.getByText("£121")).toBeInTheDocument();
    expect(screen.getByText("Cached, 6 days old")).toBeInTheDocument();
  });

  it("opens the full card in place, with the Aviasales link", async () => {
    renderRow(<FareCard variant="row" widget={await sampleOf("fare_card", "filled")} />);
    fireEvent.click(screen.getByRole("button", { name: "Show details Flights" }));
    expect(screen.getByText("A cached fare can have changed since.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Check the live price on Aviasales/ })).toHaveAttribute(
      "href",
      "https://www.aviasales.com/",
    );
  });

  it("the error row says Unavailable and keeps its link", async () => {
    renderRow(<FareCard variant="row" widget={await sampleOf("fare_card", "error")} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /Search flights on Aviasales/ })).toHaveAttribute(
      "href",
      "https://www.aviasales.com/",
    );
    expect(screen.queryByText(/£/)).not.toBeInTheDocument();
  });

  it("the not_known row says Not known and keeps its link", async () => {
    renderRow(<FareCard variant="row" widget={await sampleOf("fare_card", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText("there is no cached fare for Manchester (MAN) to Lisbon in May 2027"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Check the live price on Aviasales/ })).toBeVisible();
  });

  it("the loading row is busy and shows no figure", async () => {
    renderRow(<FareCard variant="row" widget={await sampleOf("fare_card", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Flights");
    expect(screen.queryByText(/£/)).not.toBeInTheDocument();
  });

  it("the default is still the card", async () => {
    render(<FareCard widget={await sampleOf("fare_card", "filled")} />);
    expect(
      screen.getByRole("heading", { level: 3, name: "Flights" }).closest("[data-widget]"),
    ).not.toBeNull();
  });
});
