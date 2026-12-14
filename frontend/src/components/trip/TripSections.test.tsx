import { fireEvent, render, screen, within } from "@testing-library/react";

import { TimeProvider } from "@/components/widgets/TimeContext";
import { getSampleTrip, SAMPLE_TODAY } from "@/lib/samples";

import { TripSections } from "./TripSections";

async function renderSample() {
  const trip = await getSampleTrip();
  render(
    <TimeProvider now={SAMPLE_TODAY}>
      <TripSections trip={trip} />
    </TimeProvider>,
  );
  return trip;
}

describe("TripSections", () => {
  it("folds the Brief and Compare into strips that open the full widgets", async () => {
    await renderSample();
    const brief = screen.getByRole("button", { name: /^Brief/ });
    expect(brief).toHaveAttribute("aria-expanded", "false");
    // Source: sample brief, "Manchester" and "4 nights" (schemas/samples/widgets/brief_summary).
    expect(brief).toHaveAccessibleDescription(/From Manchester/);
    expect(screen.queryByRole("button", { name: "Confirm brief" })).not.toBeInTheDocument();
    fireEvent.click(brief);
    expect(brief).toHaveAttribute("aria-expanded", "true");
    const compare = screen.getByRole("button", { name: /^Compare/ });
    expect(compare).toHaveAccessibleDescription("Compared 3 places: you chose Lisbon");
    fireEvent.click(compare);
    expect(screen.getAllByRole("button", { name: /^Choose/ }).length).toBeGreaterThan(0);
  });

  it("the place section opens with the hero and the photo's credit", async () => {
    await renderSample();
    const place = document.getElementById("place");
    expect(place).not.toBeNull();
    expect(within(place!).getByRole("heading", { level: 2, name: "Lisbon" })).toBeInTheDocument();
    expect(within(place!).getByText(/^Photo:/)).toBeInTheDocument();
  });

  it("the place section lists the map's places and draws no map card", async () => {
    const trip = await renderSample();
    expect(screen.queryByRole("heading", { name: "Map" })).not.toBeInTheDocument();
    const list = screen.getByRole("list", { name: "Places on the map" });
    const map = trip.place_widgets.find((widget) => widget.kind === "map");
    const names = map?.kind === "map" ? [map.centre?.name, map.hotel?.name] : [];
    for (const name of names) expect(within(list).getByText(name!)).toBeInTheDocument();
    // The list is the last part of the place section's facts, before the Explore card.
    const place = document.getElementById("place")!;
    expect(place.contains(list)).toBe(true);
  });

  it("has no About card, but keeps the Wikivoyage paragraphs under the hero", async () => {
    await renderSample();
    expect(screen.queryByRole("heading", { name: "About Lisbon" })).not.toBeInTheDocument();
    expect(
      screen.getByText("Lisbon is the capital of Portugal, on the river Tagus."),
    ).toBeInTheDocument();
  });

  it("ends the place section with the Dining & events link to Explore", async () => {
    await renderSample();
    const place = document.getElementById("place")!;
    const links = within(place).getAllByRole("link", { name: /Explore Lisbon/ });
    expect(links.at(-1)).toHaveTextContent("Dining & events");
    expect(links.at(-1)).toHaveAttribute("href", "/explore");
  });

  it("keeps Stay, Days and Booking as cards, unfolded", async () => {
    await renderSample();
    expect(document.getElementById("stay")).not.toBeNull();
    expect(document.getElementById("days")).not.toBeNull();
    expect(document.getElementById("booking")).not.toBeNull();
    expect(screen.queryByRole("button", { name: /^Stay/ })).not.toBeInTheDocument();
  });
});
