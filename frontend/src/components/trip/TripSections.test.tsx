import { fireEvent, render, screen, within } from "@testing-library/react";

import { sampleOf } from "@/components/widgets/testing";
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

  it("shows the place's facts as rows in the information architecture's order", async () => {
    await renderSample();
    const place = document.getElementById("place")!;
    const facts = within(place).getByRole("list", { name: "Key facts" });
    const names = within(facts)
      .getAllByRole("heading", { level: 3 })
      .map((heading) => heading.textContent);
    // Source: schemas/samples/trip (Lisbon); order from PLACE_ORDER and the information
    // architecture: flights, cost, advice, weather, money, sea, daylight.
    expect(names).toEqual([
      "Flights",
      "Cost estimate",
      "Travel advice",
      "Weather in April, May and June",
      "Money",
      "Sea temperature",
      "Daylight",
    ]);
    // Each row is closed: its full card is not drawn until "Show details" opens it.
    expect(facts.querySelector("[data-widget]")).toBeNull();
    fireEvent.click(within(facts).getByRole("button", { name: "Show details Flights" }));
    expect(facts.querySelector("[data-widget]")).not.toBeNull();
  });

  it("keeps public holidays as a card after the rows", async () => {
    const trip = await getSampleTrip();
    const holidays = await sampleOf("public_holidays", "filled");
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections trip={{ ...trip, place_widgets: [...trip.place_widgets, holidays] }} />
      </TimeProvider>,
    );
    const place = document.getElementById("place")!;
    const facts = within(place).getByRole("list", { name: "Key facts" });
    // The card is outside the rows' list and after it; the rows draw no card until opened.
    const card = place.querySelector("[data-widget]")!;
    expect(facts.contains(card)).toBe(false);
    expect(facts.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("a trip without advice shows no FCDO row", async () => {
    const trip = await getSampleTrip();
    const ukTrip = {
      ...trip,
      place_widgets: trip.place_widgets.filter((widget) => widget.kind !== "advice_card"),
    };
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections trip={ukTrip} />
      </TimeProvider>,
    );
    expect(screen.queryByRole("heading", { name: "Travel advice" })).not.toBeInTheDocument();
    expect(screen.queryByText(/FCDO/)).not.toBeInTheDocument();
    // No empty row is left behind: every row has a figure or says Not known.
    const rows = document.querySelectorAll("[data-fact-row]");
    expect(rows.length).toBe(6);
  });

  it("a place with no row-kind facts draws no empty Key facts list", async () => {
    const trip = await getSampleTrip();
    const bare = {
      ...trip,
      place_widgets: trip.place_widgets.filter((widget) => widget.kind === "place_intro"),
    };
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections trip={bare} />
      </TimeProvider>,
    );
    expect(screen.queryByRole("list", { name: "Key facts" })).not.toBeInTheDocument();
  });
});

describe("TripSections, cards that stay cards", () => {
  it("time_difference stays a card after the rows", async () => {
    const trip = await getSampleTrip();
    const widget = await sampleOf("time_difference", "filled");
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections trip={{ ...trip, place_widgets: [...trip.place_widgets, widget] }} />
      </TimeProvider>,
    );
    const place = document.getElementById("place")!;
    const facts = within(place).getByRole("list", { name: "Key facts" });
    const card = [...place.querySelectorAll("[data-widget]")].find((el) => !facts.contains(el));
    expect(card).toBeDefined();
    expect(facts.querySelector("[data-fact-row]")).not.toBeNull();
    expect(within(facts).queryByRole("heading", { name: /time/i })).not.toBeInTheDocument();
  });

  // Source: schemas/samples/trip/sample-lisbon.json: the Manchester to Lisbon route, the two
  // comparison arcs and Day 1's stops (a walk with no single position).
  it("the arc and routes are in the panel as text", async () => {
    await renderSample();
    const arcs = screen.getByRole("list", { name: "Flights on the map" });
    expect(
      within(arcs)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual([
      "Lisbon (chosen): Manchester Airport (MAN) to Lisbon Humberto Delgado Airport (LIS)",
      expect.stringMatching(/^Valencia: Manchester Airport \(MAN\) to /),
      expect.stringMatching(/^Valletta: Manchester Airport \(MAN\) to /),
    ]);
    // The caption says the arc is a symbol, and the airports keep their source label.
    expect(screen.getAllByText("Arc is a symbol, not the flight path.").length).toBeGreaterThan(0);
    const place = document.getElementById("place")!;
    expect(within(place).getAllByText(/OurAirports/).length).toBeGreaterThan(0);

    const routes = screen.getByRole("list", { name: "Day routes on the map" });
    const lines = within(routes)
      .getAllByRole("listitem")
      .map((item) => item.textContent);
    expect(lines).toContain("Day 1: stops 1 and 2 are joined by a line on the map.");
    expect(lines).toContain(
      "Day 1: A walk through Alfama. Not on the map: this stop has no single position",
    );
    // The map draws Day 1 only (two days would share numbers), so Day 2 says it is not drawn.
    expect(lines).toContain(
      "Day 2: stops 1 and 2 are in this order. This day is not drawn on the map.",
    );
    expect(screen.getByText("Order of stops, not a walking route.")).toBeInTheDocument();
  });

  // Fix 1: the labels come from the widgets the arcs came from, not from the whole section.
  it("the flights block labels the arcs' airports from the comparison when the flight card failed", async () => {
    const trip = await getSampleTrip();
    const failed = trip.place_widgets.map((widget) =>
      widget.kind === "fare_card"
        ? { ...widget, state: "error" as const, route: null, fare: null, sources: [] }
        : widget,
    );
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections trip={{ ...trip, place_widgets: failed }} />
      </TimeProvider>,
    );
    const block = document.querySelector<HTMLElement>("[data-arcs-text]")!;
    // The arcs came from the comparison cards: its OurAirports label, once; no price source.
    expect(within(block).getAllByText(/OurAirports/)).toHaveLength(1);
    expect(within(block).queryByText(/Travelpayouts/)).not.toBeInTheDocument();
    expect(within(block).queryByText("Source: Not known")).not.toBeInTheDocument();
  });

  it("the flights block says Source: Not known when the widget has no airport source", async () => {
    const trip = await getSampleTrip();
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections
          trip={{
            ...trip,
            comparison: trip.comparison ? { ...trip.comparison, sources: [] } : null,
            place_widgets: trip.place_widgets.map((widget) =>
              widget.kind === "fare_card" ? { ...widget, sources: [] } : widget,
            ),
          }}
        />
      </TimeProvider>,
    );
    const block = document.querySelector<HTMLElement>("[data-arcs-text]")!;
    expect(within(block).getByText("Source: Not known")).toBeInTheDocument();
  });

  // Codex P1: before a place is chosen the map draws dashed comparison arcs, and the panel must
  // say so in words (the marks are hidden from assistive technology).
  it("with no place chosen, the comparison's flights are text beside Compare, with their labels", async () => {
    const trip = await getSampleTrip();
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections
          trip={{
            ...trip,
            chosen_place: null,
            comparison: trip.comparison ? { ...trip.comparison, chosen_place: null } : null,
            place_widgets: [],
          }}
        />
      </TimeProvider>,
    );
    const lists = screen.getAllByRole("list", { name: "Flights on the map" });
    expect(lists).toHaveLength(1);
    const items = within(lists[0]!)
      .getAllByRole("listitem")
      .map((item) => item.textContent);
    // Three compared places, none "(chosen)".
    expect(items).toHaveLength(3);
    expect(items.some((text) => text?.includes("(chosen)"))).toBe(false);
    const block = document.querySelector<HTMLElement>("[data-arcs-text]")!;
    expect(within(block).getAllByText(/OurAirports/)).toHaveLength(1);
    // It is outside the place section, which does not exist yet.
    expect(document.getElementById("place")).toBeNull();
  });

  it("after the pick, the flights text is in the place section, once", async () => {
    await renderSample();
    expect(screen.getAllByRole("list", { name: "Flights on the map" })).toHaveLength(1);
    const place = document.getElementById("place")!;
    expect(within(place).getByRole("list", { name: "Flights on the map" })).toBeInTheDocument();
  });

  it("a trip with no arcs and no positioned stops adds no map text", async () => {
    const trip = await getSampleTrip();
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections
          trip={{
            ...trip,
            comparison: null,
            place_widgets: trip.place_widgets.filter((widget) => widget.kind !== "fare_card"),
            days: [],
          }}
        />
      </TimeProvider>,
    );
    expect(screen.queryByRole("list", { name: "Flights on the map" })).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Day routes on the map" })).not.toBeInTheDocument();
  });
});

describe("TripSections pinned cards", () => {
  it("shows a pinned card in the place section with its label", async () => {
    const trip = await getSampleTrip();
    const widget = await sampleOf("daylight", "filled");
    render(
      <TimeProvider now={SAMPLE_TODAY}>
        <TripSections trip={trip} pinned={[{ message_seq: 2, widget_index: 0, widget }]} />
      </TimeProvider>,
    );
    const place = document.getElementById("place")!;
    const added = within(place).getByRole("heading", { name: "Added from the chat" });
    const block = added.parentElement!;
    // The pinned card keeps its own source label (sample: sunrise-sunset.org, Live).
    expect(within(block).getAllByText(/sunrise-sunset\.org/).length).toBeGreaterThan(0);
    expect(block.querySelectorAll("[data-widget]")).toHaveLength(1);
  });

  it("shows no Added from the chat heading when nothing is pinned", async () => {
    await renderSample();
    expect(screen.queryByRole("heading", { name: "Added from the chat" })).not.toBeInTheDocument();
  });
});
