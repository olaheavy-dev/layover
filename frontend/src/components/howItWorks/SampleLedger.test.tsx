import { render, screen, within } from "@testing-library/react";

import { TimeProvider } from "@/components/widgets/TimeContext";
import { getSampleTrip, SAMPLE_TODAY, type Trip } from "@/lib/samples";
import { expectNoEmDash } from "@/test/copy";

import { SampleLedger } from "./SampleLedger";
import { cachedAges } from "@/components/widgets/testing";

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
    // Weather: the climate chart's highlight month 5 (May) has high_c 22 (the row is titled by that month),
    // Open-Meteo, saved as Live with captured_at 18 Nov 2026 09:00: the sample is read back, so it
    // reads Cached (decision 0025), and 09:00 to 09:00 on the same day is 0 days, "less than a day old".
    const { container } = ledger(await getSampleTrip());
    const rows = screen.getAllByRole("listitem") as [HTMLElement, HTMLElement];
    expect(rows).toHaveLength(2);
    const flights = within(rows[0]);
    expect(flights.getByRole("heading", { name: "Flights" })).toBeInTheDocument();
    expect(flights.getByText("£96")).toBeInTheDocument();
    expect(cachedAges(flights)).toContain("3 days old");
    expect(flights.getByText("Travelpayouts")).toBeInTheDocument();
    // The fare widget carries a second label (the airport list); both stay on the row.
    expect(cachedAges(flights)).toContain("downloaded 11 Dec 2026");
    expect(flights.getByText("OurAirports")).toBeInTheDocument();
    const weather = within(rows[1]);
    expect(weather.getByRole("heading", { name: "Weather in May" })).toBeInTheDocument();
    expect(weather.getByText("22°C")).toBeInTheDocument();
    expect(weather.queryByText("Live")).not.toBeInTheDocument();
    expect(cachedAges(weather)).toEqual(["less than a day old"]);
    expect(weather.getByText("Open-Meteo")).toBeInTheDocument();
    expectNoEmDash(container);
  });

  it("is compact: no subtitle lines and no Show details", async () => {
    ledger(await getSampleTrip());
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.queryByText(/return, per person/)).not.toBeInTheDocument();
    expect(screen.queryByText(/typically/)).not.toBeInTheDocument();
  });

  it("has a hidden h2 above its h3 rows", async () => {
    ledger(await getSampleTrip());
    expect(
      screen.getByRole("heading", { level: 2, name: "A sample fare and weather" }),
    ).toHaveClass("sr-only");
    expect(screen.getAllByRole("heading", { level: 3 })).toHaveLength(2);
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
