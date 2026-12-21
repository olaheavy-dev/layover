import { fireEvent, render, screen, within } from "@testing-library/react";

import { ComparisonTable } from "./ComparisonTable";
import { InChatLog } from "./InChatLog";
import { sampleOf, sampleStates, TEST_NOW } from "./testing";

beforeAll(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(TEST_NOW);
});
afterAll(() => vi.useRealTimers());

function card(place: string): HTMLElement {
  return screen.getByRole("heading", { level: 4, name: place }).closest("li") as HTMLElement;
}

describe("ComparisonTable", () => {
  it("is tested against every sample state", async () => {
    expect((await sampleStates("comparison_table")).sort()).toEqual([
      "chosen",
      "empty",
      "error",
      "filled",
      "loading",
      "not_known",
      "swapped",
    ]);
  });

  it("filled: three cards with the same rows, the shown figures and Choose and Swap actions", async () => {
    const { container } = render(
      <ComparisonTable widget={await sampleOf("comparison_table", "filled")} />,
    );
    expect(screen.getByRole("heading", { level: 3, name: "Compare places" })).toBeInTheDocument();

    const lisbon = within(card("Lisbon"));
    expect(lisbon.getByText("£192")).toBeInTheDocument();
    expect(lisbon.getByText("£96 each")).toBeInTheDocument();
    expect(lisbon.getByText("about £350")).toBeInTheDocument();
    expect(
      lisbon.getByText(
        "£70 a night, an estimate from 6 Wikivoyage listings, page edited March 2026",
      ),
    ).toBeInTheDocument();
    expect(lisbon.getByText("about £240")).toBeInTheDocument();
    expect(lisbon.getByText("about £780")).toBeInTheDocument();
    expect(lisbon.getByText("Partial: some costs are not known")).toBeInTheDocument();
    expect(lisbon.getByText("About £20 under")).toBeInTheDocument();
    expect(lisbon.getByText(/The costs that are not known could take it over/)).toBeInTheDocument();
    expect(
      lisbon.getByText(/22°C high, 14°C low, 5 rainy days, averages 1991 to 2020/),
    ).toBeInTheDocument();
    expect(lisbon.getByText("Cached, 3 days old")).toBeInTheDocument();
    expect(lisbon.getByText("Live")).toBeInTheDocument();
    expect(lisbon.getByRole("button", { name: "Choose Lisbon" })).toBeInTheDocument();
    expect(lisbon.getByRole("button", { name: "Swap place (Lisbon)" })).toBeInTheDocument();

    const valletta = within(card("Valletta"));
    expect(valletta.getByText("£242")).toBeInTheDocument();
    expect(valletta.getByText("about £900")).toBeInTheDocument();
    expect(valletta.getByText("About £100 over")).toBeInTheDocument();
    expect(valletta.getByText(/on the known costs alone/)).toBeInTheDocument();
    expect(container.textContent).not.toContain("782");
    expect(container.textContent).not.toContain("902");

    const footer = within(container.querySelector("footer")!);
    expect(footer.getByText("Travelpayouts")).toBeInTheDocument();
    expect(footer.getByText("Wikivoyage")).toBeInTheDocument();
    expect(footer.getByText("Open-Meteo")).toBeInTheDocument();
  });

  it("not_known: Valencia's stay and its comparison with the budget say Not known", async () => {
    render(<ComparisonTable widget={await sampleOf("comparison_table", "not_known")} />);
    const valencia = within(card("Valencia"));
    expect(valencia.getByText("£168")).toBeInTheDocument();
    expect(valencia.getByText("too few priced listings")).toBeInTheDocument();
    expect(valencia.getByText("about £390")).toBeInTheDocument();
    expect(valencia.getByText("Partial: some costs are not known")).toBeInTheDocument();
    expect(valencia.getByText("the stay figure is missing")).toBeInTheDocument();
    expect(valencia.getAllByText("Not known").length).toBeGreaterThanOrEqual(2);
    expect(valencia.queryByText(/local transport|activities/i)).not.toBeInTheDocument();
    expect(valencia.queryByText(/about £\d+ (under|over)/i)).not.toBeInTheDocument();
    expect(valencia.queryByText("£0")).not.toBeInTheDocument();
  });

  it("loading: finished cards keep their figures, the others show shapes and keep their names", async () => {
    render(<ComparisonTable widget={await sampleOf("comparison_table", "loading")} />);
    expect(within(card("Lisbon")).getByText("£192")).toBeInTheDocument();
    for (const place of ["Valencia", "Valletta"]) {
      const c = within(card(place));
      const line = c.getByText("Checking fares, costs and weather");
      expect(line).toBeInTheDocument();
      // Visible, not screen-reader-only text: no sr-only on the line or on any parent.
      expect(line.closest(".sr-only")).toBeNull();
      expect(line.closest(".invisible")).toBeNull();
      expect(c.getByRole("status")).toHaveTextContent(`Checking ${place}`);
      expect(c.queryByText(/£/)).not.toBeInTheDocument();
    }
  });

  it("loading and swapped cards are not their own live regions inside the chat log", async () => {
    for (const state of ["loading", "swapped"] as const) {
      const { unmount } = render(
        <InChatLog.Provider value>
          <ComparisonTable widget={await sampleOf("comparison_table", state)} />
        </InChatLog.Provider>,
      );
      expect(screen.queryByRole("status")).not.toBeInTheDocument();
      unmount();
    }
    // The words stay, so the log still reads them once.
    render(
      <InChatLog.Provider value>
        <ComparisonTable widget={await sampleOf("comparison_table", "loading")} />
      </InChatLog.Provider>,
    );
    expect(screen.getByText("Checking Valencia")).toBeInTheDocument();
  });

  it("loading: a table with every place still loading can be focused to scroll it sideways", async () => {
    const widget = await sampleOf("comparison_table", "loading");
    const cards = (widget.cards ?? []).map((c) => ({ ...c, card_state: "loading" as const }));
    render(<ComparisonTable widget={{ ...widget, cards }} />);
    expect(
      screen.getByRole("list", { name: "The places, scroll sideways on a phone" }),
    ).toHaveAttribute("tabindex", "0");
  });

  it("empty: says what rules places out and offers Edit brief", async () => {
    render(<ComparisonTable widget={await sampleOf("comparison_table", "empty")} />);
    expect(screen.getByRole("heading", { name: "No place fits yet" })).toBeInTheDocument();
    expect(screen.getByText("£800 in total")).toBeInTheDocument();
    expect(screen.getByText("rules places out")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit brief" })).toBeInTheDocument();
  });

  it("a cost with no value and no reason says Not known, never the old wording, a zero or blank", async () => {
    const widget = structuredClone(await sampleOf("comparison_table", "filled"));
    const lisbon = widget.cards?.find((c) => c.place === "Lisbon");
    if (!lisbon) throw new Error("No Lisbon card");
    lisbon.meals = {};
    render(<ComparisonTable widget={widget} />);
    const lisbonCard = within(card("Lisbon"));
    const meals = lisbonCard.getByText("Meals").closest("li") as HTMLElement;
    expect(within(meals).getAllByText("Not known")).toHaveLength(1);
    expect(lisbonCard.queryByText(/no figure for this yet/)).toBeNull();
  });

  it("no Try again in a widget error", async () => {
    render(<ComparisonTable widget={await sampleOf("comparison_table", "error")} />);
    // The error state did render: "Unavailable" shows, and still there is no Try again.
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: /Try again/ })).toBeNull();
  });

  it("error: the failed card says Unavailable and no figure; the others stay", async () => {
    render(<ComparisonTable widget={await sampleOf("comparison_table", "error")} />);
    const valletta = within(card("Valletta"));
    expect(valletta.getByText("Unavailable")).toBeInTheDocument();
    expect(
      valletta.getByText(/Layover could not check fares, costs or weather for Valletta just now/),
    ).toBeInTheDocument();
    expect(valletta.queryByRole("button", { name: /Try again/ })).toBeNull();
    expect(valletta.queryByText(/£/)).not.toBeInTheDocument();
    expect(within(card("Lisbon")).getByText("£192")).toBeInTheDocument();
    expect(within(card("Valencia")).getByText("£168")).toBeInTheDocument();
  });

  it("swapped: the traveller's own place is researching, with no figures", async () => {
    render(<ComparisonTable widget={await sampleOf("comparison_table", "swapped")} />);
    const porto = within(card("Porto"));
    expect(porto.getByText("Your place")).toBeInTheDocument();
    expect(porto.getByText("Researching your place")).toBeInTheDocument();
    expect(porto.getByText("Checking fares, costs and weather for Porto.")).toBeInTheDocument();
    expect(porto.getByRole("status")).toHaveTextContent("Researching Porto");
    expect(porto.getByRole("button", { name: "Swap back" })).toBeInTheDocument();
    expect(porto.queryByText(/£/)).not.toBeInTheDocument();
  });

  it("chosen: folds to one row, and Show again brings the cards back", async () => {
    render(<ComparisonTable widget={await sampleOf("comparison_table", "chosen")} />);
    expect(screen.getByText("Compared 3 places: you chose Lisbon")).toBeInTheDocument();
    expect(screen.getByText("You chose this")).toBeInTheDocument();
    expect(screen.getAllByText("Also compared")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Choose Lisbon" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show again" }));
    expect(screen.getByRole("button", { name: "Choose Lisbon" })).toBeInTheDocument();
    expect(screen.queryByText("Compared 3 places: you chose Lisbon")).not.toBeInTheDocument();
  });

  it("chosen with one card: Compared 1 place, not 1 places", async () => {
    const sample = await sampleOf("comparison_table", "chosen");
    const only = sample.cards?.[0];
    render(
      <ComparisonTable
        widget={{ ...sample, cards: only ? [only] : [], chosen_place: only?.place }}
      />,
    );
    expect(screen.getByText(`Compared 1 place: you chose ${only?.place}`)).toBeInTheDocument();
    expect(screen.queryByText(/1 places/)).toBeNull();
    expect(screen.getByRole("list", { name: "The 1 place compared" })).toBeInTheDocument();
  });

  it("unavailable is decided per line", async () => {
    // Lisbon's flights line says its own source was unavailable. Valencia's flights line has no
    // answer and no label, so it is Not known even though the widget's sources hold an
    // unavailable Travelpayouts label (error sample).
    const widget = structuredClone(await sampleOf("comparison_table", "error"));
    const lisbon = widget.cards?.find((c) => c.place === "Lisbon");
    const valencia = widget.cards?.find((c) => c.place === "Valencia");
    if (!lisbon || !valencia) throw new Error("No Lisbon or Valencia card");
    lisbon.flights = {
      missing: "Travelpayouts did not answer",
      source: { status: "unavailable", source: "Travelpayouts", date_kind: "released" as const },
    };
    valencia.flights = { missing: "no cached fare" };
    render(<ComparisonTable widget={widget} />);
    const lisbonFlights = within(card("Lisbon")).getByText("Flights").closest("div") as HTMLElement;
    const valenciaFlights = within(card("Valencia"))
      .getByText("Flights")
      .closest("div") as HTMLElement;
    expect(within(lisbonFlights).getByText("Unavailable")).toBeInTheDocument();
    expect(within(valenciaFlights).queryByText("Unavailable")).toBeNull();
    expect(within(valenciaFlights).getByText("Not known")).toBeInTheDocument();
  });

  it("not_known: no summary above the cards, as the board has none", async () => {
    const widget = await sampleOf("comparison_table", "not_known");
    render(<ComparisonTable widget={widget} />);
    expect(screen.queryByText(widget.missing as string)).toBeNull();
  });

  it("over budget ends at alone, as the compare board says", async () => {
    // The compare boards (compare-filled) end the over-budget line with "on the known costs
    // alone." The cost estimate has its own board wording, so the two differ by design.
    const { container } = render(
      <ComparisonTable widget={await sampleOf("comparison_table", "filled")} />,
    );
    const valletta = within(card("Valletta"));
    expect(card("Valletta").textContent).toContain(
      "About £100 over your budget on the known costs alone.",
    );
    expect(valletta.queryByText(/would add to it/)).toBeNull();
    expect(container.textContent).not.toMatch(/would add to it/);
  });

  it("empty: no source footer, as the board has none", async () => {
    const { container } = render(
      <ComparisonTable
        widget={{ ...(await sampleOf("comparison_table", "empty")), sources: [] }}
      />,
    );
    expect(container.querySelector("footer")).toBeNull();
  });
});
