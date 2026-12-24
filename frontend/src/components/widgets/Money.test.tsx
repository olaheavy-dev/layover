import { readFileSync } from "node:fs";
import path from "node:path";

import { fireEvent, render, screen, within } from "@testing-library/react";

import { Money } from "./Money";
import { renderRow, sampleOf, sampleStates, TEST_NOW, errorBox, cachedAges } from "./testing";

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
      "pounds_only",
    ]);
  });

  it("filled: the rate as given, its date and the source", async () => {
    const { container } = render(<Money widget={await sampleOf("money", "filled")} />);
    expect(screen.getByRole("heading", { name: "Money" })).toBeInTheDocument();
    expect(screen.getByText("£1 = €1.15")).toBeInTheDocument();
    expect(
      screen.getByText("Worked out from European Central Bank rates for 18 Nov 2026"),
    ).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Frankfurter")).toBeInTheDocument();
    // The sample has no conversion, so none is shown.
    expect(container.textContent).not.toMatch(/about €/);
  });

  it("shows Portugal uses the euro with its source", async () => {
    // Source: schemas/samples/widgets/money/filled.json, from backend/src/app/data/country_currencies.json
    // (Wikidata, CC0, downloaded 2026-12-13).
    render(<Money widget={await sampleOf("money", "filled")} />);
    expect(screen.getByText("Portugal uses the euro")).toBeInTheDocument();
    // The label says it is cached data from the file's download date, and names its source.
    expect(cachedAges(screen)).toContain("downloaded 13 Dec 2026");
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
    expect(
      screen.getByText("Worked out from European Central Bank rates for 18 Nov 2026"),
    ).toBeInTheDocument();
  });

  it("no publisher, plain rate date", async () => {
    const widget = { ...(await sampleOf("money", "filled")), rate_publisher: null };
    render(<Money widget={widget} />);
    expect(screen.getByText("Rate for 18 Nov 2026")).toBeInTheDocument();
    expect(screen.queryByText(/European Central Bank/)).not.toBeInTheDocument();
  });

  it("a rate not from the Bank says Frankfurter worked it out, on card and row", async () => {
    // Step 3 design, 6b; register, 22 Dec 2026: only an official rate is "worked out from" the
    // European Central Bank's.
    const widget = {
      ...(await sampleOf("money", "filled")),
      rate_kind: "average" as const,
      rate_publisher: null,
    };
    const line = "Worked out by Frankfurter, not an official rate";
    const { unmount } = render(<Money widget={widget} />);
    expect(screen.getByText("Rate for 18 Nov 2026")).toBeInTheDocument();
    expect(screen.getByText(line)).toBeInTheDocument();
    expect(screen.queryByText(/European Central Bank|[Aa]verage|several/)).not.toBeInTheDocument();
    unmount();
    renderRow(<Money variant="row" widget={widget} />);
    expect(screen.getByText("Rate for 18 Nov 2026")).toBeInTheDocument();
    expect(screen.getByText(line)).toBeInTheDocument();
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
    expect(screen.getByText("an exchange rate for the Moroccan dirham")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/=/);
  });

  it("the row's loading placeholder holds the official line's words", async () => {
    // The placeholder stands for the filled row, so it is as long (#393). Its bars draw each digit
    // as a figure space.
    const { container } = renderRow(
      <Money variant="row" widget={await sampleOf("money", "loading")} />,
    );
    expect(container.textContent).toContain(
      "Worked out from European Central Bank rates for \u2007\u2007 Nov \u2007\u2007\u2007\u2007",
    );
  });

  it("loading: a busy status", async () => {
    render(<Money widget={await sampleOf("money", "loading")} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Money");
  });

  it("error: what could not be checked, no rate", async () => {
    const { container } = render(<Money widget={await sampleOf("money", "error")} />);
    expect(
      screen.getByText("Layover could not check the exchange rate just now. No rate is shown."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(within(errorBox()).getByText("Unavailable")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/=/);
  });

  // Source: backend/src/app/data/country_currencies.json (Wikidata, CC0), entry Q1028. The values
  // are read from the file, not typed here.
  function recorded(qid: string) {
    const file = path.join(process.cwd(), "../backend/src/app/data/country_currencies.json");
    const data = JSON.parse(readFileSync(file, "utf8")) as {
      countries: { wikidata: string; name: string; currencies: { name: string }[] }[];
    };
    const entry = data.countries.find((c) => c.wikidata === qid);
    if (!entry || !entry.currencies[0]) throw new Error(`No currency for ${qid}`);
    return { country: entry.name, currency: entry.currencies[0].name };
  }

  it("not_known still shows the currency line", async () => {
    const { country, currency } = recorded("Q1028");
    const base = await sampleOf("money", "not_known");
    const source = (await sampleOf("money", "filled")).currency_source;
    render(
      <Money widget={{ ...base, country, currency_name: currency, currency_source: source }} />,
    );
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText(`${country} uses the ${currency}`)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Wikidata" })).toBeInTheDocument();
    expect(screen.getByText("an exchange rate for the Moroccan dirham")).toBeInTheDocument();
  });

  it("filled with no rate still shows the currency line", async () => {
    const widget = { ...(await sampleOf("money", "filled")), rate: null };
    render(<Money widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText("Portugal uses the euro")).toBeInTheDocument();
  });

  it("not_known with no currency source shows no currency line", async () => {
    const { container } = render(<Money widget={await sampleOf("money", "not_known")} />);
    expect(container.textContent).not.toMatch(/uses the/);
  });
  // Source: backend/src/app/data/country_currencies.json (Wikidata, CC0), entry Q145, read from the
  // file. The line is the approved board's: docs/design/boards/screens/edge-gbp.html.
  const POUNDS_LINE = "This place uses pounds sterling, so there is no exchange rate to show.";

  it("pounds-only shows no rate", async () => {
    const { country, currency } = recorded("Q145");
    const { container } = render(<Money widget={await sampleOf("money", "pounds_only")} />);
    expect(screen.getByRole("heading", { name: "Money" })).toBeInTheDocument();
    expect(screen.getByText(POUNDS_LINE)).toBeInTheDocument();
    // The owner chose one line with its source (11 Dec 2026): the fact is said once, by the
    // board's line, with the Wikidata label in the footer; "{country} uses the {currency}" is not
    // repeated on this card.
    expect(screen.queryByText(`${country} uses the ${currency}`)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Wikidata" })).toBeInTheDocument();
    expect(cachedAges(screen)).toContain("downloaded 13 Dec 2026");
    expect(screen.queryByText("Not known")).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/=/);
  });

  it("pounds-only never shows a rate of 1", async () => {
    // A stored old trip may still carry a rate of 1 for a pounds place: it is never shown.
    const widget = {
      ...(await sampleOf("money", "pounds_only")),
      rate: "1",
      rate_date: "2026-11-18",
    };
    const { container } = render(<Money widget={widget} />);
    expect(screen.getByText(POUNDS_LINE)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/£1/);
    expect(container.textContent).not.toMatch(/=/);
    expect(container.textContent).not.toMatch(/Rate for|rate for/);
  });

  it("a rate-less card for another currency is still Not known, not the pounds line", async () => {
    const widget = { ...(await sampleOf("money", "filled")), rate: null };
    render(<Money widget={widget} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.queryByText(POUNDS_LINE)).not.toBeInTheDocument();
  });
});

// Source: schemas/samples/widgets/money (GBP to EUR, rate "1.15" dated 2026-11-18; conversion of
// 50000 pence to 57500 cents). Working: 50000 / 100 = £500; 57500 / 100 = €575.
describe("Money as a fact row", () => {
  it("row variant keeps the figure and its source label", async () => {
    renderRow(<Money variant="row" widget={await sampleOf("money", "filled")} />);
    expect(screen.getByRole("heading", { level: 3, name: "Money" })).toBeInTheDocument();
    expect(screen.getByText("£1 = €1.15")).toBeInTheDocument();
    expect(
      screen.getByText("Worked out from European Central Bank rates for 18 Nov 2026"),
    ).toBeInTheDocument();
    expect(screen.getByText("Portugal uses the euro")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Frankfurter")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Wikidata" });
    expect(link).toHaveAttribute("href", "https://www.wikidata.org/wiki/Property:P38");
    // A source link in a row is a 44 px target (#365).
    expect(link.className).toMatch(/min-h-11/);
  });

  it("a conversion row says what the amount is about, from the contract's figures", async () => {
    renderRow(<Money variant="row" widget={await sampleOf("money", "conversion")} />);
    expect(screen.getByText("£500 is about €575")).toBeInTheDocument();
    expect(screen.getByText("Worked out by Layover's code, not by the model.")).toBeInTheDocument();
  });

  it("a pounds_only row says there is no exchange rate", async () => {
    const { container } = renderRow(
      <Money variant="row" widget={await sampleOf("money", "pounds_only")} />,
    );
    expect(
      screen.getByText("This place uses pounds sterling, so there is no exchange rate to show."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Not known")).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/£1 =/);
  });

  it("the error row says Unavailable", async () => {
    renderRow(<Money variant="row" widget={await sampleOf("money", "error")} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
  });

  it("the not_known row says Not known", async () => {
    renderRow(<Money variant="row" widget={await sampleOf("money", "not_known")} />);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.getByText("an exchange rate for the Moroccan dirham")).toBeInTheDocument();
  });

  it("opens the full card in place", async () => {
    renderRow(<Money variant="row" widget={await sampleOf("money", "filled")} />);
    fireEvent.click(screen.getByRole("button", { name: "Show details Money" }));
    expect(document.querySelector("[data-widget]")).not.toBeNull();
  });
});

// Step 3: an average rate says it is not official; an ECB rate names the bank (spec 6b).
describe("Money rate kinds", () => {
  const LINE = "Worked out by Frankfurter, not an official rate";

  it("says Frankfurter's own rate is not an official one, on the card and the row", async () => {
    const widget = {
      ...(await sampleOf("money", "filled")),
      rate_kind: "average" as const,
      rate_publisher: null,
    };
    const { unmount } = render(<Money widget={widget} />);
    expect(screen.getByText(LINE)).toBeInTheDocument();
    expect(screen.getByText(/^Rate for /)).toBeInTheDocument();
    unmount();
    renderRow(<Money widget={widget} variant="row" />);
    expect(screen.getByText(LINE)).toBeInTheDocument();
  });

  it("says nothing of the kind for an official rate", async () => {
    render(<Money widget={await sampleOf("money", "filled")} />);
    expect(screen.queryByText(LINE)).not.toBeInTheDocument();
    expect(
      screen.getByText(/^Worked out from European Central Bank rates for /),
    ).toBeInTheDocument();
  });
});
