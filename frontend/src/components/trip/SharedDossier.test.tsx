import { render, screen, within } from "@testing-library/react";

import { TimeProvider } from "@/components/widgets/TimeContext";
import { getSampleTrip, SAMPLE_TODAY, type Trip } from "@/lib/samples";

import { SharedDossier } from "./SharedDossier";

async function open(change: (trip: Trip) => Trip = (trip) => trip) {
  const trip = change(await getSampleTrip());
  return render(
    <TimeProvider now={SAMPLE_TODAY} asOf>
      <SharedDossier trip={trip} />
    </TimeProvider>,
  );
}

// Source: schemas/samples/trip/sample-lisbon.json (18 Nov 2026 is the sample's own "today").
describe("SharedDossier", () => {
  it("key facts are rows with their as-of labels", async () => {
    await open();
    const facts = screen.getByRole("list", { name: "Key facts" });
    const rows = within(facts).getAllByRole("listitem");
    expect(rows.length).toBeGreaterThanOrEqual(5);
    expect(within(facts).getByText("Updated 12 Nov 2026")).toBeInTheDocument();
    // A label shows its word; the "as of" date is in its tooltip, which is its description.
    const words = within(facts).getAllByText(/^(Live|Cached)$/);
    expect(words.length).toBeGreaterThan(0);
    for (const label of words) {
      expect(label).toHaveAccessibleDescription(/as of 18 Nov 2026/);
    }
  });

  it.each([true, false])(
    "says why Wikipedia is quoted only when no guide matched (%s)",
    async (unmatched) => {
      const { container } = await open((trip) => ({
        ...trip,
        place_widgets: trip.place_widgets.map((widget) =>
          widget.kind === "place_intro"
            ? { ...widget, intro_source: "wikipedia" as const, guide_unmatched: unmatched }
            : widget,
        ),
      }));
      expect(/could not match a Wikivoyage guide/.test(container.textContent ?? "")).toBe(
        unmatched,
      );
      expect(container.textContent).not.toMatch(/has no guide/);
    },
  );

  it("a trip without advice shows no FCDO row", async () => {
    // A UK trip has no FCDO advice (decision 0022): the row is left out, not shown empty.
    await open((trip) => ({
      ...trip,
      place_widgets: trip.place_widgets.filter((widget) => widget.kind !== "advice_card"),
    }));
    expect(screen.queryByText(/FCDO/)).not.toBeInTheDocument();
  });

  it("leaves out empty and failed days", async () => {
    await open((trip) => ({
      ...trip,
      days: trip.days.map((day, index) =>
        index === 0 ? day : { ...day, state: index === 1 ? "error" : "empty" },
      ) as Trip["days"],
    }));
    expect(screen.getByText("Castelo de São Jorge")).toBeInTheDocument();
    expect(screen.queryByText(/Look in a wider area/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /try again/i })).not.toBeInTheDocument();
    expect(screen.getAllByText(/^Day \d/)).toHaveLength(1);
  });

  it("marks the chosen place with the word Chosen", async () => {
    await open();
    const places = screen.getByRole("list", { name: "The places compared" });
    const items = within(places).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    const chosen = items.filter((item) => /Chosen/.test(item.textContent ?? ""));
    expect(chosen).toHaveLength(1);
    expect(chosen[0]).toHaveTextContent("Lisbon");
    expect(chosen[0]).toHaveClass("border-accent-primary");
  });

  it("the places on the map with no source labels say Source: Not known", async () => {
    await open((trip) => ({
      ...trip,
      place_widgets: trip.place_widgets.map((widget) =>
        widget.kind === "map" ? { ...widget, sources: [] } : widget,
      ),
    }));
    expect(screen.getByRole("list", { name: "Places on the map" })).toBeInTheDocument();
    expect(screen.getByText("Source: Not known")).toBeInTheDocument();
  });

  it("a stay with no source labels says Source: Not known", async () => {
    await open((trip) => ({ ...trip, stay: { ...trip.stay!, sources: [] } }));
    expect(screen.getByText("Source: Not known")).toBeInTheDocument();
  });

  it("orders the sections place, Stay, Days, Compare", async () => {
    const { container } = await open();
    const ids = [...container.querySelectorAll("section[id]")].map((node) => node.id);
    expect(ids).toEqual(["place", "stay", "days", "compare"]);
  });

  it("shows no Add to trip", async () => {
    await open();
    expect(screen.queryByRole("button", { name: /add to trip/i })).not.toBeInTheDocument();
  });
});
