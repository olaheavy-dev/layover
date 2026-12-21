import { render, screen, within } from "@testing-library/react";

import { TimeProvider } from "@/components/widgets/TimeContext";
import { getSampleTrip, SAMPLE_TODAY, type Trip } from "@/lib/samples";
import { expectNoEmDash } from "@/test/copy";

import { ComparisonStrip } from "./ComparisonStrip";
import { cachedAges } from "@/components/widgets/testing";

function strip(trip: Trip | null) {
  return render(
    <TimeProvider now={SAMPLE_TODAY}>
      <ComparisonStrip trip={trip} />
    </TimeProvider>,
  );
}

describe("ComparisonStrip", () => {
  it("one pill per compared place with its label", async () => {
    // Source: schemas/samples/trip/sample-lisbon.json, comparison.cards[].known_costs, as of 18 Nov 2026 09:00.
    // Lisbon: shown 78000 minor GBP = £780, an estimate, captured 14 Nov = 4 days. Valencia: 39000 = £390,
    // 16 Nov = 2 days, its stay has no amount. Valletta: 90000 = £900, 9 Nov = 9 days.
    const { container } = strip(await getSampleTrip());
    const pills = screen.getAllByRole("listitem") as [HTMLElement, HTMLElement, HTMLElement];
    expect(pills.map((pill) => within(pill).getByRole("heading").textContent)).toEqual([
      "Lisbon",
      "Valencia",
      "Valletta",
    ]);
    expect(within(pills[0]).getByText("about £780")).toBeInTheDocument();
    expect(cachedAges(within(pills[0]))).toContain("4 days old");
    expect(within(pills[1]).getByText("about £390")).toBeInTheDocument();
    expect(cachedAges(within(pills[1]))).toContain("2 days old");
    expect(within(pills[2]).getByText("about £900")).toBeInTheDocument();
    expect(cachedAges(within(pills[2]))).toContain("9 days old");
    // Three columns at every width, so a phone still shows the photo above the strip.
    expect(screen.getByRole("list")).toHaveClass("grid-cols-3");
    expectNoEmDash(container);
  });

  it("has a hidden h2 above its h3 places", async () => {
    strip(await getSampleTrip());
    expect(
      screen.getByRole("heading", { level: 2, name: "A sample comparison of places" }),
    ).toHaveClass("sr-only");
    expect(
      screen.getByRole("region", { name: "A sample comparison of places" }),
    ).toBeInTheDocument();
  });

  it("a place with no stay figure says Stay Not known", async () => {
    strip(await getSampleTrip());
    const pills = screen.getAllByRole("listitem") as [HTMLElement, HTMLElement, HTMLElement];
    expect(within(pills[1]).getByText("Stay")).toBeInTheDocument();
    expect(within(pills[1]).getByText("Not known")).toBeInTheDocument();
    expect(within(pills[0]).queryByText("Not known")).not.toBeInTheDocument();
    expect(within(pills[2]).queryByText("Not known")).not.toBeInTheDocument();
  });

  it("a place with no known costs shows Not known, never a figure", async () => {
    const trip = await getSampleTrip();
    const cards = (trip.comparison?.cards ?? []).map((card) => ({ ...card, known_costs: null }));
    strip({ ...trip, comparison: { ...trip.comparison!, cards } });
    expect(screen.queryByText(/£/)).not.toBeInTheDocument();
    expect(screen.getAllByText("Not known").length).toBeGreaterThanOrEqual(3);
  });

  it("an unreadable sample shows one Not known line and no figure", () => {
    strip(null);
    expect(screen.getByText("Not known")).toBeInTheDocument();
    expect(screen.queryByText(/£/)).not.toBeInTheDocument();
  });
});
