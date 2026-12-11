import { render, screen, within } from "@testing-library/react";

import { Money } from "./Money";
import { sampleOf, sampleStates, TEST_NOW } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

// Source: schemas/samples/widgets/money (GBP to EUR, rate "1.15" dated 2026-11-18; conversion of
// 50000 pence to 57500 cents). The frontend does no conversion: every figure is the contract's.
// Working: 50000 minor units / 100 = £500; 57500 / 100 = €575.
describe("Money", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("money")).sort()).toEqual([
      "conversion",
      "error",
      "filled",
      "loading",
      "not_known",
    ]);
  });

  it("filled: the rate as given, its date and the source", async () => {
    const { container } = render(<Money widget={await sampleOf("money", "filled")} />);
    expect(screen.getByRole("heading", { name: "Money" })).toBeInTheDocument();
    expect(screen.getByText("£1 = €1.15")).toBeInTheDocument();
    expect(screen.getByText("European Central Bank rate for 18 Nov 2026")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Frankfurter")).toBeInTheDocument();
    // The sample has no conversion, so none is shown.
    expect(container.textContent).not.toMatch(/about €/);
  });

  it("shows Portugal uses the euro with its source", async () => {
    // Source: schemas/samples/widgets/money/filled.json, from backend/src/app/data/country_currencies.json
    // (Wikidata, CC0, downloaded 2026-12-09). Working: the label's age is not computed here; the
    // test clock is TEST_NOW, so "Cached" carries a date, not an invented age.
    render(<Money widget={await sampleOf("money", "filled")} />);
    expect(screen.getByText("Portugal uses the euro")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Wikidata" });
    expect(link).toHaveAttribute("href", "https://www.wikidata.org/wiki/Property:P38");
  });

  it("no currency line without a source", async () => {
    const widget = {
      ...(await sampleOf("money", "filled")),
      currency_name: null,
      currency_source: null,
    };
    const { container } = render(<Money widget={widget} />);
    expect(container.textContent).not.toMatch(/uses the/);
    expect(screen.queryByRole("link", { name: "Wikidata" })).not.toBeInTheDocument();
  });

  it("no currency line without a country", async () => {
    const widget = { ...(await sampleOf("money", "filled")), country: null };
    const { container } = render(<Money widget={widget} />);
    expect(container.textContent).not.toMatch(/uses the/);
  });

  it("names the rate's publisher", async () => {
    render(<Money widget={await sampleOf("money", "conversion")} />);
    expect(screen.getByText("European Central Bank rate for 18 Nov 2026")).toBeInTheDocument();
  });

  it("no publisher, plain rate date", async () => {
    const widget = { ...(await sampleOf("money", "filled")), rate_publisher: null };
    render(<Money widget={widget} />);
    expect(screen.getByText("Rate for 18 Nov 2026")).toBeInTheDocument();
    expect(screen.queryByText(/European Central Bank/)).not.toBeInTheDocument();
  });

  it("another place reads from its own data", async () => {
    // The wording pattern is "{country} uses the {currency name}"; the values are the contract's.
    const widget = {
      ...(await sampleOf("money", "filled")),
      country: "Morocco",
      currency_name: "Moroccan dirham",
    };
    render(<Money widget={widget} />);
    expect(screen.getByText("Morocco uses the Moroccan dirham")).toBeInTheDocument();
  });

  it("conversion: the amount and the converted figure as the contract gives them", async () => {
    render(<Money widget={await sampleOf("money", "conversion")} />);
    expect(screen.getByText("£500")).toBeInTheDocument();
    expect(screen.getByText("is about €575 at £1 = €1.15")).toBeInTheDocument();
    expect(screen.getByText("Worked out by Layover's code, not by the model.")).toBeInTheDocument();
  });

  it("filled with no rate says Not known, never a rate of 0", async () => {
    const widget = { ...(await sampleOf("money", "filled")), rate: null };
    const { container } = render(<Money widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/= /);
  });

  it("not_known: the reason and no rate", async () => {
    const { container } = render(<Money widget={await sampleOf("money", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(
      screen.getByText("the local currency is not in the European Central Bank's reference rates"),
    ).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/=/);
  });

  it("loading: a busy status", async () => {
    render(<Money widget={await sampleOf("money", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Money");
  });

  it("error: what could not be checked, no rate, Try again", async () => {
    const { container } = render(<Money widget={await sampleOf("money", "error")} />);
    expect(
      screen.getByText("Layover could not check the exchange rate just now. No rate is shown."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(within(screen.getByRole("alert")).getByText("Unavailable")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/=/);
  });
});
