import { fireEvent, render, screen, within } from "@testing-library/react";

import { getSampleTrip, SAMPLE_TODAY, type Trip } from "@/lib/samples";

import { cachedAges } from "@/components/widgets/testing";

import { SharedTrip } from "./SharedTrip";

// Opens every key fact's full card, so an assertion on the page's text covers the details too.
function openAllDetails() {
  for (const button of screen.queryAllByRole("button", { name: /^Show details/ })) {
    fireEvent.click(button);
  }
}

// A trip that is not the sample, with no date on its share settings.
async function ownTrip(): Promise<Trip> {
  const trip = await getSampleTrip();
  return { ...trip, is_sample: false, share: { include_budget_and_travellers: false } };
}

describe("SharedTrip", () => {
  it("adds the budget and traveller chips only when the trip was shared with them", async () => {
    const trip = await getSampleTrip();
    const shared = { ...trip, share: { ...trip.share, include_budget_and_travellers: true } };
    render(<SharedTrip trip={shared} asOf={SAMPLE_TODAY} />);
    expect(screen.getByText("2 adults")).toBeInTheDocument();
    expect(screen.getByText("£800 in total")).toBeInTheDocument();
  });

  it("leaves them out by default", async () => {
    render(<SharedTrip trip={await getSampleTrip()} asOf={SAMPLE_TODAY} />);
    expect(screen.queryByText("2 adults")).not.toBeInTheDocument();
    expect(screen.queryByText("£800 in total")).not.toBeInTheDocument();
  });

  it("shows the date it is given in the header and on the labels", async () => {
    render(<SharedTrip trip={await getSampleTrip()} asOf={SAMPLE_TODAY} />);
    expect(screen.getByText("Shared trip, as of 18 Nov 2026")).toBeInTheDocument();
    const words = screen.getAllByText(/^(Live|Cached)$/);
    expect(words.length).toBeGreaterThan(1);
    for (const word of words) expect(word).toHaveAccessibleDescription(/as of 18 Nov 2026/);
  });

  it("reads every saved Live value as Cached, with its age, never Live", async () => {
    const live = { status: "live" as const, source: "Frankfurter", date_kind: "released" as const };
    const trip = await ownTrip();
    // Two labels saved as Live, one with a capture time from before the share date.
    const widgets = trip.place_widgets.map((widget) =>
      widget.kind === "fare_card"
        ? {
            ...widget,
            sources: [{ ...live, captured_at: "2026-11-15T09:00:00Z" }],
          }
        : widget,
    );
    render(<SharedTrip trip={{ ...trip, place_widgets: widgets }} asOf={SAMPLE_TODAY} />);
    expect(screen.queryByText("Live")).not.toBeInTheDocument();
    expect(cachedAges(screen)).toContain("3 days old, as of 18 Nov 2026");
  });

  it.each([
    ["no date", undefined],
    ["a null date", null],
    ["a date that cannot be read", "not a date"],
    ["an empty date", ""],
  ])("with %s, says Shared trip with no date and invents none", async (_name, asOf) => {
    const { container } = render(<SharedTrip trip={await ownTrip()} asOf={asOf} />);
    expect(screen.getByText("Shared trip")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/as of|frozen on/);
    expect(
      screen.getByText(
        "This is a copy of a trip. Fares and advice can change, so check each source before you plan around it.",
      ),
    ).toBeInTheDocument();
  });

  it("reads a date given as text from the share settings", async () => {
    render(<SharedTrip trip={await ownTrip()} asOf="2026-12-01T10:00:00Z" />);
    expect(screen.getByText("Shared trip, as of 1 Dec 2026")).toBeInTheDocument();
  });

  it("names a chosen hotel even when no listed hotel matches it, and never says skipped", async () => {
    const trip = await ownTrip();
    const stay = { ...trip.stay!, selection: "chosen" as const, chosen_hotel: "Hotel Nowhere" };
    render(<SharedTrip trip={{ ...trip, stay }} asOf={SAMPLE_TODAY} />);
    expect(screen.getByText(/Hotel Nowhere/)).toBeInTheDocument();
    expect(screen.queryByText(/skipped/)).not.toBeInTheDocument();
  });

  it("names a changed hotel with its area when a row matches", async () => {
    const trip = await ownTrip();
    const stay = {
      ...trip.stay!,
      selection: "changed" as const,
      chosen_hotel: "Sample Guesthouse Baixa",
    };
    render(<SharedTrip trip={{ ...trip, stay }} asOf={SAMPLE_TODAY} />);
    expect(screen.getByText(/Sample Guesthouse Baixa, Baixa\./)).toBeInTheDocument();
  });

  it("with a chosen hotel and no name, says its name is not known, not that it was skipped", async () => {
    const trip = await ownTrip();
    const stay = { ...trip.stay!, selection: "chosen" as const, chosen_hotel: null };
    render(<SharedTrip trip={{ ...trip, stay }} asOf={SAMPLE_TODAY} />);
    expect(screen.queryByText(/skipped/)).not.toBeInTheDocument();
    expect(screen.getByText("A hotel was chosen. Its name is not known.")).toBeInTheDocument();
  });

  it("says skipped only when the hotel was skipped", async () => {
    const trip = await ownTrip();
    const stay = { ...trip.stay!, selection: "skipped" as const, chosen_hotel: null };
    render(<SharedTrip trip={{ ...trip, stay }} asOf={SAMPLE_TODAY} />);
    expect(
      screen.getByText("You skipped the hotel. Days start from the centre of Lisbon."),
    ).toBeInTheDocument();
  });

  it("says Compared 1 place, not 1 places", async () => {
    const trip = await ownTrip();
    const cards = trip.comparison!.cards!.slice(0, 1);
    const comparison = { ...trip.comparison!, cards, chosen_place: null };
    render(<SharedTrip trip={{ ...trip, comparison }} asOf={SAMPLE_TODAY} />);
    expect(screen.getByText("Compared 1 place")).toBeInTheDocument();
  });

  it("shows no date anywhere when asOf is missing", async () => {
    // The strip, the masthead's labels, the key facts, the stay and the days add no share date. (A
    // source's own date, such as "Updated 12 Nov 2026" on the FCDO row, is that source's, not ours.)
    const { container } = render(<SharedTrip trip={await getSampleTrip()} asOf={null} />);
    openAllDetails();
    expect(container.textContent).not.toMatch(/as of|frozen on/i);
  });

  it("leaves budget and travellers out of every part of the dossier", async () => {
    // Without the opt-in: the strip, the key facts rows (and their details), the stay and the days.
    const { container } = render(<SharedTrip trip={await getSampleTrip()} asOf={SAMPLE_TODAY} />);
    expect(screen.getAllByRole("button", { name: /^Show details/ }).length).toBeGreaterThan(0);
    openAllDetails();
    expect(screen.queryAllByRole("button", { name: /^Show details/ })).toHaveLength(0);
    // The text and every attribute a screen reader or a tooltip reads (alt, aria-label, title).
    expect(container.textContent).not.toMatch(/budget|adults?\b|travellers|£800|2 people/i);
    for (const element of container.querySelectorAll("[alt], [aria-label], [title]")) {
      for (const name of ["alt", "aria-label", "title"]) {
        expect(element.getAttribute(name) ?? "").not.toMatch(/budget|adults?\b|travellers|£800/i);
      }
    }
  });

  it("puts the brief in the frozen strip, not in the index", async () => {
    render(<SharedTrip trip={await getSampleTrip()} asOf={SAMPLE_TODAY} />);
    expect(screen.getByRole("list", { name: "Your confirmed brief" })).toHaveTextContent(
      "From Manchester (MAN)",
    );
    const index = screen.getByRole("navigation", { name: "Sections of the trip" });
    expect(within(index).queryByRole("link", { name: "Brief" })).not.toBeInTheDocument();
    expect(
      within(index)
        .getAllByRole("link")
        .map((link) => link.textContent),
    ).toEqual(["Lisbon", "Stay", "Days", "Compare"]);
  });

  it("shows no Add to trip", async () => {
    render(<SharedTrip trip={await getSampleTrip()} asOf={SAMPLE_TODAY} />);
    expect(screen.queryByRole("button", { name: /add to trip/i })).not.toBeInTheDocument();
    expect(screen.queryByText("Already in your trip")).not.toBeInTheDocument();
  });
});
