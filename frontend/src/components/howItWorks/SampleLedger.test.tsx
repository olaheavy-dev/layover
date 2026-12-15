import { render, screen, within } from "@testing-library/react";

import { TimeProvider } from "@/components/widgets/TimeContext";
import { getSampleTrip, SAMPLE_TODAY, type Trip } from "@/lib/samples";
import { expectNoEmDash } from "@/test/copy";

import { SampleLedger } from "./SampleLedger";

function ledger(trip: Trip | null) {
  return render(
    <TimeProvider now={SAMPLE_TODAY}>
      <SampleLedger trip={trip} />
    </TimeProvider>,
  );
}

describe("SampleLedger", () => {
  it("rows come from the sample's fare and climate widgets", async () => {
    // Source: schemas/samples/trip/sample-lisbon.json. Fare: amount_minor 9600 GBP = £96 (9600 / 100),
    // captured 15 Nov 2026 09:00, sample today 18 Nov 2026 09:00: 3 whole days, so "Cached, 3 days old".
    // Weather: the climate chart carries April, May and June; its highlight month 5 (May) has high_c 22,
    // Open-Meteo, live.
    const { container } = ledger(await getSampleTrip());
    const rows = screen.getAllByRole("listitem") as [HTMLElement, HTMLElement];
    expect(rows).toHaveLength(2);
    const flights = within(rows[0]);
    expect(flights.getByRole("heading", { name: "Flights" })).toBeInTheDocument();
    expect(flights.getByText("£96")).toBeInTheDocument();
    expect(flights.getByText("Cached, 3 days old")).toBeInTheDocument();
    expect(flights.getByText("Travelpayouts")).toBeInTheDocument();
    const weather = within(rows[1]);
    expect(
      weather.getByRole("heading", { name: "Weather in April, May and June" }),
    ).toBeInTheDocument();
    expect(weather.getByText("22°C")).toBeInTheDocument();
    expect(weather.getByText("Live")).toBeInTheDocument();
    expect(weather.getByText("Open-Meteo")).toBeInTheDocument();
    expect(screen.getByText("Sample trip")).toBeInTheDocument();
    expectNoEmDash(container);
  });

  it("a missing widget shows Not known", async () => {
    const trip = await getSampleTrip();
    const without: Trip = {
      ...trip,
      place_widgets: trip.place_widgets.filter(
        (widget) => widget.kind !== "fare_card" && widget.kind !== "climate_chart",
      ),
    };
    ledger(without);
    expect(screen.getAllByText("Not known")).toHaveLength(2);
    expect(screen.queryByText(/£/)).not.toBeInTheDocument();
    expect(screen.queryByText(/°C/)).not.toBeInTheDocument();
  });

  it("an unreadable sample shows Not known rows and no figure", () => {
    ledger(null);
    expect(screen.getAllByText("Not known")).toHaveLength(2);
    expect(screen.queryByText(/£|°C/)).not.toBeInTheDocument();
  });
});
